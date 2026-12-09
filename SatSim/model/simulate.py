from collections import deque
import itertools
import numpy as np
import queue
from scipy.integrate import solve_ivp

from SatSim.algorithms.multiplicative_ekf import AttitudeObservationVec, MissionModeMekf
from SatSim.common.quaternion import Quaternion
from SatSim.common.attitude_matrix import attitude_matrix, quaternion_to_rpy
from SatSim.model.attitude_dynamics import AttitudeDynamics, MoiTensorCube
from SatSim.model.orbit_dynamics import OrbitDynamics
from SatSim.model.orbit_model import ImpulseModel, OrbitModel
from SatSim.model.results import Results, ResultView
from SatSim.model.settings_model import SettingsModel
from SatSim.model.star_tracker import StarTracker


class Simulate:
    RTOL = 1e-9
    TARGET, CHASER = 0, 1  # indices into self.orbits

    def __init__(self, settings: SettingsModel):
        self.settings = settings
        self.maneuvers: deque[ImpulseModel] = deque()
        self.orbits: list[OrbitDynamics] = []
        self.attitudes: list[AttitudeDynamics] = []

        self.dv_current: float = 0.0 # Helper to get delta-v out of solver

        self.update_q: queue.Queue | None = None
        self.t_final = 0.0
        self.pct_complete = 0.0

    @property
    def attitude_start(self):
        return len(self.orbits) * OrbitDynamics.STATE_LEN

    @property
    def attitude_end(self):
        return self.attitude_start + AttitudeDynamics.STATE_LENGTH

    def _restart(self):
        self.maneuvers = deque()
        self.orbits = []
        self.pct_complete = 0.0

    def _orbit_slice(self, idx: int) -> slice:
        start = idx * OrbitDynamics.STATE_LEN
        return slice(start, start + OrbitDynamics.STATE_LEN)

    def _attitude_slice(self, idx: int) -> slice:
        start = self.attitude_start + idx * AttitudeDynamics.STATE_LENGTH
        return slice(start, start + AttitudeDynamics.STATE_LENGTH)

    def _update_progress(self, t: float):
        """
        Adds a payload to the queue with the percent complete.

        Adding to the queue is a very slow operation so we only do it every few percent.

        :param t: Current simulation time
        """
        if t == 0.0 or self.update_q is None:
            return
        pct = 100 * t / self.t_final
        if pct - self.pct_complete > 3.0:
            self.pct_complete = pct
            self.update_q.put(("progress", pct))

    def _apply_maneuvers(self, y_chaser: np.ndarray) -> np.ndarray:
        r"""
        Apply all maneuvers scheduled at the time of the first pending one.

        :param y_chaser: Chaser orbit state [r, v]
        :return: Updated chaser state with :math:`\Delta v` applied.
        """
        if not self.maneuvers:
            return y_chaser

        burn_time = self.maneuvers[0].time
        while self.maneuvers and self.maneuvers[0].time == burn_time:
            man = self.maneuvers.popleft()
            v = y_chaser[3:6]
            y_chaser[3:6] = v + v / np.linalg.norm(v) * man.delta_v
            self.dv_current += man.delta_v
        return y_chaser

    def _advance_ivp(self, fun, t_span, y, args=()) -> np.ndarray:
        """Integrate one independent subsystem across t_span."""
        sol = solve_ivp(fun, t_span, y, args=args, rtol=self.RTOL)
        return sol.y[:, -1].copy()

    def _advance_chaser(self, t_span, y: np.ndarray) -> np.ndarray:
        """
        Integrate the chaser orbit across t_span, restarting the solver whenever it is
        interrupted by a maneuver event.

        Note that if :code:`rtol` is not sufficiently small, this will not work.
        """
        def impulse_event(t, y):
            return t - self.maneuvers[0].time if self.maneuvers else 1.0
        impulse_event.terminal = True
        impulse_event.direction = 1

        t = t_span[0]
        while t < t_span[1]:
            sol = solve_ivp(
                OrbitDynamics.dynamics, (t, t_span[1]), y,
                rtol=self.RTOL, events=impulse_event,
            )
            t, y = sol.t[-1], sol.y[:, -1].copy()
            if sol.status == 1:  # terminated by an event
                y = self._apply_maneuvers(y)
        return y

    def _advance_simulation(self, t_span: tuple[float, float], y: np.ndarray) -> np.ndarray:
        """
        Advance each independent state (individual orbits and attitude) across t_span
        with its own solve_ivp call.

        :param t_span: Time span, (start, end) tuple.
        :param y: The full state vector at t_span[0]
        :return: The full state vector at t_span[1]
        """
        y_next = np.empty_like(y)

        for idx in range(len(self.orbits)):
            s = self._orbit_slice(idx)
            if idx == self.CHASER:
                y_next[s] = self._advance_chaser(t_span, y[s])
            else:
                y_next[s] = self._advance_ivp(OrbitDynamics.dynamics, t_span, y[s])

        for idx, attitude in enumerate(self.attitudes):
            s = self._attitude_slice(idx)
            y_next[s] = self._advance_ivp(
                AttitudeDynamics.dynamics, t_span, y[s], args=(attitude.moi_tensor,)
            )

        return y_next

    def run_simulation(self, update_q: queue.Queue):
        r"""

        :return:
        """
        self._restart()
        self.update_q = update_q
        config = self.settings.to_model()
        dt = config.estimator["constructor"]["dt"]
        self.orbits = [OrbitDynamics(config.target_orbit), OrbitDynamics(config.chaser_orbit)]
        self.attitudes = [AttitudeDynamics(Quaternion.eye(),
                                           np.array([[0.01, 0.01, 0.01]]).T,
                                           #    np.array([[0.001, 0.005, 0.01]]).T,
                                           MoiTensorCube(1, 0.001))]  # TODO: make configurable
        self.maneuvers = deque(sorted(config.maneuvers, key=lambda x: x.time))

        t0 = 0.0
        self.t_final = config.sim_time
        n_steps = round(self.t_final / dt)
        results = Results(n_steps + 1)
        results.time = np.arange(0, len(results)) * dt

        sensor = StarTracker((1, 11), 36)

        estimator = MissionModeMekf(**config.estimator["constructor"])
        estimator.initialize(**config.estimator["init"])

        result = results[0]
        result.target_orbit = self.orbits[0].initial_state()
        result.chaser_orbit = self.orbits[1].initial_state()
        result.chaser_attitude = self.attitudes[0].initial_state()
        result.gyro_bias= config.estimator["init"]["gyro_bias"].flatten()

        y = np.concatenate([result.target_orbit, 
                            result.chaser_orbit, 
                            result.chaser_attitude])
        
        # Apply any maneuvers scheduled at t = 0
        if self.maneuvers and self.maneuvers[0].time <= t0:
            s = self._orbit_slice(self.CHASER)
            y[s] = self._apply_maneuvers(y[s])

        for i in range(1, n_steps + 1):
            result = results[i]
            self._update_progress(results.time[i])
            # Solve the orbital and attitude dynamics for the 6DOF simulation at the current timestep
            y = self._advance_simulation((results.time[i - 1], results.time[i]), y)
            result.target_orbit = y[0 * 6:0 * 6 + 6]
            result.chaser_orbit = y[1 * 6:1 * 6 + 6]
            result.chaser_attitude = y[self.attitude_start:self.attitude_start + 7]
            result.delta_v = self.dv_current
            self.dv_current = 0

            # Construct measurements
            q = Quaternion(y[self.attitude_start:self.attitude_start + 4])
            meas_star = sensor.run(q)
            result.star_count = len(meas_star)

            # TODO:clean up all of this star tracker stuff
            body = meas_star[0].body
            body_hat = attitude_matrix(q) @ meas_star[0].reference
            bhat_x_b = np.cross(body_hat.flat, body.flat) # Approximate angular error for small angles
            result.star_error = bhat_x_b.flatten()
            
            # TODO: add gyro noise, bias using noise model
            meas_gyro = y[self.attitude_start + 4:self.attitude_start + 7] # + bias
            
            # Evaluate estimator
            estimator.run(meas_gyro, meas_star)
            est_att = np.asarray(estimator.attitude_est).copy()
            result.est_attitude_err = Quaternion.error(Quaternion(est_att), q).vector.flatten()
            result.est_attitude_bounds = np.sqrt(np.diag(estimator.covariance[0:3, 0:3])).flatten()
            est_bias = estimator.gyro_bias_est.copy()

            # Evaluate controller

        update_q.put(("done", results))

    @staticmethod
    def get_pos_lvlh(results: Results) -> np.ndarray:
        """
        """
        r_target = results.target_orbit[0:3, :]
        v_target = results.target_orbit[3:, :]
        r_chaser = results.chaser_orbit[0:3, :]

        err_eci = r_target - r_chaser
        # Create unit vectors in radial, cross track, and in-track direction
        radial = r_target / np.linalg.norm(r_target, axis=0, keepdims=True)
        angular_momentum = np.cross(r_target, v_target, axis=0)
        cross_track = angular_momentum / np.linalg.norm(angular_momentum, axis=0, keepdims=True)
        # In track only aligns with velocity for circular orbits
        in_track = np.cross(cross_track, radial, axis=0)

        rotation = np.stack((radial, in_track, cross_track), axis=0)  # Should have (3,3,N) shape
        # Back to (3, N) shape
        err_lvlh = np.einsum('ijn,jn->in', rotation, err_eci)
        return err_lvlh

    @staticmethod
    def get_vel_lvlh(results: Results) -> np.ndarray:
        """
        """
        r_target = results.target_orbit[0:3, :]
        v_target = results.target_orbit[3:, :]
        r_chaser = results.chaser_orbit[0:3, :]
        v_chaser = results.chaser_orbit[3:, :]

        r_diff_eci = r_target - r_chaser
        err_eci = v_chaser - v_target
        # Can this be done for 3 by N
        radial = r_target / np.linalg.norm(r_target, axis=0, keepdims=True)
        angular_momentum = np.cross(r_target, v_target, axis=0)
        cross_track = angular_momentum / np.linalg.norm(angular_momentum, axis=0, keepdims=True)
        # In track only aligns with velocity for circular orbits
        in_track = np.cross(cross_track, radial, axis=0)

        rotation = np.stack((radial, in_track, cross_track), axis=0)  # Should have (3,3,N) shape

        r_diff_lvlh = np.einsum('ijn,jn->in', rotation, r_diff_eci)
        # Compute angular velocity
        omega_eci = np.cross(r_target, v_target, axis=0) / np.sum(r_target ** 2, axis=0)
        omega_lvlh = np.einsum('ijn,jn->in', rotation, omega_eci)

        v_lvlh = np.einsum('ijn,jn->in', rotation, err_eci) - np.cross(omega_lvlh, r_diff_lvlh, axis=0)
        return v_lvlh

    @staticmethod
    def get_delta_v(results: Results) -> np.ndarray:
        # Interpolate delta-v
        dv_t = list([0.0])
        dv_t.extend([impulse.time for impulse in self.impulse_results])
        dv_dv = list([0.0])
        dv_dv.extend(list(itertools.accumulate([abs(impulse.magnitude) for impulse in self.impulse_results])))
        dv_idx = np.searchsorted(dv_t, np.asarray(results.time), side="right") - 1
        dv_idx = np.clip(dv_idx, 0, None)
        dv = np.asarray(dv_dv)[dv_idx]
        return dv
