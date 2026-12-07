from collections.abc import Callable
from dataclasses import dataclass
import numpy as np
from typing import Sequence

from SatSim.common.attitude_matrix import attitude_matrix
from SatSim.common.quaternion import cross_prod_matrix, omega_matrix, Quaternion


@dataclass(frozen=True, slots=True)
class AttitudeObservationVec:
    """
    Holds the two vectors and variance used to form an attitude observation.
    """

    body: np.ndarray
    r"""Body frame vector, :math:`\vector{b}`"""

    reference: np.ndarray
    r"""Reference frame vector, :math:`\vector{r}`"""

    variance: float
    r"""Measurment variance, :math:`\sigma^2`"""

    def __post_init__(self):
        # frozen=True means we must use object.__setattr__ to normalize
        object.__setattr__(self, "body", np.asarray(self.body, dtype=float).reshape((3, 1)))
        object.__setattr__(self, "reference", np.asarray(self.reference, dtype=float).reshape((3, 1)))
        if not self.variance >= 0:
            raise ValueError(f"variance must be positive, got {self.variance}")


@dataclass(frozen=True, slots=True)
class AttitudeObservationQuat:
    """ TODO: See Markley & Crassidis Eq 6.21, 6.22 for how this changes the MEKF. """

    def __init__(self):
        raise NotImplementedError()


class GyroCalibrationMekf:
    r"""
    :see also: Markley & Crassidis, page 250, Table 6.1
    """

    def __init__(self):
        raise NotImplementedError()


class MissionModeMekf:
    r"""
    The Multiplicative Extended Kalman Filter (MEKF) estimates attitude and gyro biases.

    :see also: Markley & Crassidis, page 257, Table 6.3
    :param dt: The evaluation period (s) of the filter, :math:`\Delta t`
    :param var_ang_vel: The variance / spectral density of of the angular momentum noise.

        The angular momentum is given by:

        .. math::
            \vector{\omega} = \vector{\omega}^{true} + \vector{\beta}^{true} + \vector{\eta}_v

        and the spectral density of :math:`\vector{\eta}_v` is :math:`\sigma_v^2 I_3`.
    :param var_bias_walk: The variance / spectral density of the change in bias over time.

        The bias is given by:

        .. math::
            \dot{\vector{\beta}}^{true} = \vector{\eta}_u

        and the spectral density of :math:`\vector{\eta}_u` is :math:`\sigma_u^2 I_3`.

    Example usage:

    .. code-block:: python

        estimator = MissionModeMekf(dt, var_ang_vel, var_bias_walk)
        estimator.initialize(attitude, gyro_bias, P0)
        while (True):
            # Code to simulate attitude dynamics
            # ...
            # Turn true system into measurements
            meas_gyro = get_gyro_ang_vel()
            meas_star = get_star_tracker_meas_list()
            # Run the estimator
            estimator.run(meas_gyro, meas_star)
            # Use estimator results
            attitude = estimator.attitude_est
            bias = estimator.gyro_bias_est
            cov = estimator.covariance

    """

    def __init__(self, dt: np.floating, var_ang_vel: np.floating, var_bias_walk: np.floating):
        self.dt = dt
        r"""Filter evaluation period, :math:`\Delta t`"""

        self.process_noise = MissionModeMekf._process_noise_approx(dt, var_ang_vel, var_bias_walk)
        r"""Discretized process noise of the gyro noise and bias fluctuations."""

        self.attitude_est = Quaternion.eye()
        """Global attitude estimation"""

        self.gyro_bias_est = np.zeros((3, 1))
        """Global bias estimation"""

        self.covariance = np.eye(6)
        """EKF Covariance, :math:`P`"""

        self.state = np.zeros((6, 1))
        r"""
        This state vector of the filter, containing attitude error, :math:`\delta \vector{\vartheta}`,
        and bias error, :math:`\Delta \vector{\beta}`.

        .. math::
            \Delta\vector{x} =
                \begin{bmatrix}
                    \delta \vector{\vartheta} \\
                    \Delta \vector{\beta}
                \end{bmatrix}
        """

    def _compute_sensitivity_matrix(self, reference: np.ndarray) -> np.ndarray:
        r"""
        Calculates the measurement sensitivity matrix, :math:`H_k(\hat{\vector{x}}_k^-)`.

        For the :math:`i^{th}` measurement at time :math:`t_k`, the sensitivity matrix is given by

        .. math::
            H_k = \begin{bmatrix}
                [ \hat{\vector{b}}^-_i \times ] & 0_{3 \times 3}
            \end{bmatrix}\bigr|_{t_k}

        where the estimate of the :math:`i^{th}` measurement vector in the body frame at time step :math:`k` is given by

        .. math::
            \hat{\vector{b}}^-_i = A(\hat{\vector{q}}^-_k) \vector{r}_i

        :see also: Markley & Crassidis, Eq. 6.51b, 6.53, and Fig 6.2; pgs.249, 261.
        :param reference: The measurement vector in the reference frame, :math:`\vector{r}_i`.
        :return: Sensitivity matrix, :math:`H_k(\hat{\vector{x}}_k^-)`.
        """
        a_mat = attitude_matrix(self.attitude_est)
        body_est = a_mat @ reference
        return np.hstack((cross_prod_matrix(body_est), np.zeros((3, 3))))

    def _compute_kalman_gain(self, reference: np.ndarray, variance: float) -> np.ndarray:
        r"""
        Calculates the Kalman gain for the :math:`i^{th}` measurement at time :math:`t_k`.

        The Kalman gain is given by the expression:

        .. math::
            K_k = P_k^- H_k^T \left[ H_k P_k^- H_k^T + \sigma_i^2 I_3 \right]^{-1}
        
        :param reference: Reference attitude for the current measurement, :math:`\vector{r}_i|_{t_k}`
        :param variance: Variance of the current measurement, :math:`\sigma^2_i|_{t_k}`
        :return: Gain, :math:`K_k`
        """
        P = self.covariance  # prior
        H = self._compute_sensitivity_matrix(reference)
        # Innovation/residual covariance
        S = H @ P @ H.T + variance * np.eye(3)
        K = P @ H.T @ np.linalg.inv(S)
        return K

    def _update_single(self, measurement: AttitudeObservationVec):
        r"""
        Computes the standard Kalman Filter update step for the :math:`i^{th}` measurement.

        .. math::
            \begin{aligned}
                P_k^+ &= [I - K_k H_k] P_k^- \\
                \vector{\varepsilon}_k &= \bigl( \vector{b}_i - A(\vector{\hat{q}}^-) \vector{r}_i \bigr) |_{t_k} \\
                \Delta \vector{\hat{x}}_k^+ &= \Delta \vector{\hat{x}}_k^- + K_k \bigl[ \vector{\varepsilon}_k  -
                H_k \Delta \vector{\hat{x}}_k^- \bigr] \\
            \end{aligned}

        :see also: Markley & Crassidis, Fig 6.2, pg 261 describes this approach as "Murrell's Version"        
        :param measurement: Measurment in the body frame
        :param reference: Measurement in the reference (inertial) frame
        :param variance: Measurement variance
        """
        b = measurement.body
        r = measurement.reference
        var = measurement.variance

        K = self._compute_kalman_gain(r, var)
        H = self._compute_sensitivity_matrix(r)
        # Calculate new covariance matrix
        P = self.covariance  # prior
        I = np.eye(6)
        self.covariance = (I - K @ H) @ P  # post
        # Calculate new state
        eps = b - attitude_matrix(self.attitude_est) @ r  # residual
        dx_prior = self.state
        dx_post = dx_prior + K @ (eps - H @ dx_prior)
        self.state = dx_post

    def _update(self, observations: Sequence[AttitudeObservationVec] | AttitudeObservationVec):
        """
        Entry point to the Kalman Filter's update step. Iterates over multiple observations.
        
        :param observations: Attitude Observation
        """
        if isinstance(observations, AttitudeObservationVec):
            observations = [observations]
        for obs in observations:
            self._update_single(obs)

    def _reset(self):
        r"""
        Executes the reset step of the MEKF.

        .. math::
            \begin{aligned}
                \vector{q}^* &= \begin{bmatrix}
                        \vector{\delta \hat{\vartheta}}^+/2 \\
                        1
                    \end{bmatrix}
                    \otimes \vector{\hat{q}}^- \\
                \vector{\hat{q}}^+ &= \frac{\vector{q}^*}{\| \vector{q}^* \|}
            \end{aligned}

        Sets the KF rotation state, :math:`\delta \vector{\vartheta}`, to 0.
        :see also: Markley & Crassidis, Eqs.6.27 and 6.28, pg. 243
        """
        q_prior = self.attitude_est
        theta = Quaternion.eye()
        theta.vector = self.state[0:3, :] / 2  # attitude error
        theta.scalar = 1.0

        q_unnorm = Quaternion.cross(theta, q_prior)
        self.attitude_est = Quaternion.normalize(q_unnorm)  # q_post
        self.gyro_bias_est += self.state[3:, :]

        self.state[:] = 0

    def _propagate_attitude(self, om):
        r"""
        Propagates attitude using closed form solution.
        
        Markley & Crassidis leaves the closed-form discrete time attitude propagation as an exercise left to the reader.
        From equation 3.18 (pg 71), the quaternion attitude kinematics are given by:
        
        .. math::
            \dot{\vector{q}}(t) = \tfrac{1}{2} \vector{\omega}(t) \otimes \vector{q}(t) = \tfrac{1}{2} \Omega \bigl( \vector{\omega}(t) \bigr) \vector{q}(t)
        
        We will show that the propagation step is given by:

        .. math::
            \vector{\hat{q}}_{k+1}^- = \biggl( cos \bigl(\frac{\| \vector{\omega} \| \Delta t}{2} \bigr) I_4 
                + \frac{1}{ \| \vector{\omega}\|} sin \bigl(\frac{\| \vector{\omega} \| \Delta t}{2} \bigr) \Omega (\vector{\omega})
                \biggr) \vector{\hat{q}}_{k}^+

        We will assume the angular velocity is constant over time. :math:`\Omega \bigl( \vector{\omega} \bigr)` is given by:

        .. math::
            \Omega \bigl( \vector{\omega} \bigr) = \begin{bmatrix}
                -[\vector{\omega}] & \vector{\omega} \\
                -\vector{\omega}^T & 0 \\
            \end{bmatrix}

        A constant angular velocity assumption allows us to use a zero order hold solution for the Ordinary Differential Equation:
         
        .. math::
            \dot{x}(t) = ax(t) + bu(t) \rightarrow x(t) = x(0) e^{at} + \frac{b}{a}(e^{at} - 1)u(t)

        *Ignoring the control input for now...*

        .. math::
            \vector{\hat{q}}_{k+1} = e^{\tfrac{1}{2} \Omega (\vector{\omega}) \Delta t} \ \vector{\hat{q}}_k

        The exponential is defined as: :math:`e^{A} = I + A +\frac{A^2}{2!} + \frac{A^3}{3!} + \cdots`

        We will use :math:`A = \tfrac{1}{2} \Omega (\vector{\omega}) \Delta t`. Then, :math:`A^2 = -\frac{1}{4} \| \vector{\omega }\| \Delta t^2 I_4 = -\theta^2 I_4`
        where we define :math:`\theta = \tfrac{1}{2} \| \vector{\omega }\| \Delta t`.

        Substituting this in to the definition of the matrix exponential, we have

        .. math::
            \begin{aligned}
                A^2 = && -\theta^2 I_4 && A^3 = && -\theta^2 A \\
                A^4 = &&  \theta^4 I_4 && A^5 = &&  \theta^4 A \\
                A^6 = && -\theta^6 I_4 && A^7 = && -\theta^6 A \\
                \cdots && && \cdots
            \end{aligned}

        This splits into even terms (multiples of :math:`I_4`) and odd terms (multiples of :math:`A`):

        .. math::
            \begin{aligned}
                I_4 \bigl( 1 - \frac{\theta^2}{2!} + \frac{\theta^4}{4!} - \frac{\theta^6}{6!} + \cdots \bigr) & = I_4 cos(\theta) \\
                & = I_4 cos \bigl( \tfrac{1}{2} \| \vector{\omega }\| \Delta t \bigr) \\
                A \bigl( 1 - \frac{\theta^2}{3!} + \frac{\theta^4}{5!} - \frac{\theta^6}{7!} + \cdots \bigr) & = A \frac{sin( \theta)}{\theta} \\
                & = \frac{\Omega(\vector{\omega}) }{\| \vector{\omega} \|}  sin \bigl( \tfrac{1}{2} \| \vector{\omega }\| \Delta t \bigr) \\
            \end{aligned}

        The exponential in the closed form solution is then given by :

        .. math::
            e^{\tfrac{1}{2} \Omega (\vector{\omega}) \Delta t} = I_4 cos \bigl( \tfrac{1}{2} \| \vector{\omega }\| \Delta t \bigr) + 
                \frac{\Omega(\vector{\omega}) }{\| \vector{\omega} \|}  sin \bigl( \tfrac{1}{2} \| \vector{\omega }\| \Delta t \bigr)

        We can substitude the result given below to determine the closed form solution for the quaternion propagation.

        :todo: revisit with control input
        :param om: Angular velocity (assumed constant over time window)
        """
        w = float(np.linalg.norm(om))
        dt = self.dt
        # calcluate discretized state transition matrix e^{A dt} = Phi
        if w > 1e-10:
            discrete_phi = (np.cos(0.5 * w * dt) * np.eye(4)
                    + np.sin(0.5 * w * dt) / w * omega_matrix(om))
        else:
            discrete_phi = np.eye(4) + 0.5 * dt * omega_matrix(om)
        # TODO: `@`` calls __array__ and not __rmatmul__, so the returned object is an array
        #   Look into `__array_ufunc__`. See https://numpy.org/doc/1.22/user/basics.dispatch.html
        self.attitude_est = Quaternion.normalize(Quaternion(discrete_phi @ self.attitude_est))

    def _propagate(self, ang_vel: np.ndarray):
        r"""
        Computes the propagation step of the Kalman filter.
        
        .. math::
            \begin{aligned}
                \hat{\vector{x}}_{k+1}^- &= \Phi_k \hat{\vector{x}}_k^+ + \Gamma_k \vector{u}_k \\
            \end{aligned}

        Where :math:`\Phi` is given by the following equation:
                            
        .. math::
            \begin{aligned}
                \Phi &= \begin{bmatrix} 
                        \Phi_{11} & \Phi_{12} \\ 
                        \Phi_{21} & \Phi_{22} \\
                    \end{bmatrix} \\
                % No whitespace with sphinx 
                %
                \Phi_{11} &= I_3 - [\hat{\vector{\omega}} \times] 
                    \frac{sin(\| \hat{\vector{\omega}} \| \Delta t )}{\| \hat{\vector{\omega}} \|}
                    + [\hat{\vector{\omega}} \times]^2 \frac{1 - cos(\| \hat{\vector{\omega}} \| \Delta t)}{\|
                     \hat{\vector{\omega}} \|^2} \\
                %
                \Phi_{12} &= [\hat{\vector{\omega}} \times] 
                    \frac{1 - cos(\| \hat{\vector{\omega}} \| \Delta t )}{\| \hat{\vector{\omega}} \|^2}
                    - I_3 \Delta t
                    - [\hat{\vector{\omega}} \times]^2 \frac{\| \hat{\vector{\omega}} \| \Delta t - sin(\|
                    \hat{\vector{\omega}} \| \Delta t)}{\| \hat{\vector{\omega}} \|^3} \\
                %
                \Phi_{21} &= 0_{3 \times 3} \\
                %
                \Phi_{22} &= I_3 \\
            \end{aligned}
        
        :see also: Markley & Cassidis, Eq 6.83, pg 258; Eq. E.128, pg 465
        :param ang_vel: Angular velocity measurement :math:`\omega`, assuming a highly accurate IMU.
        """
        est_ang_vel = ang_vel.reshape((3, 1)) - self.gyro_bias_est
        om = est_ang_vel  # hat omega
        om_norm = np.linalg.norm(om)
        om_cross = cross_prod_matrix(om)
        i3 = np.eye(3)

        dt = self.dt

        sin_ = np.sin(om_norm * dt)
        cos_ = np.cos(om_norm * dt)

        phi = np.zeros((6, 6))
        p11 = phi[0:3, 0:3]
        p12 = phi[0:3, 3:6]
        p21 = phi[3:6, 0:3]
        p22 = phi[3:6, 3:6]

        if om_norm > 1e-10:
            p11[:, :] = i3 - om_cross * sin_ / om_norm + om_cross @ om_cross * (1 - cos_) / om_norm ** 2
            p12[:, :] = om_cross * (1 - cos_) / om_norm ** 2 - i3 * dt - om_cross @ om_cross * (om_norm * dt - sin_) / om_norm ** 3
            p21[:, :] = np.zeros((3, 3))
            p22[:, :] = i3
        else:
            p11[:, :] = i3
            p12[:, :] = -i3 * dt
            p21[:, :] = np.zeros((3, 3))
            p22[:, :] = i3

        self._propagate_attitude(om)
        self.state = phi @ self.state
        self.covariance = phi @ self.covariance @ phi.T + self.process_noise

    @staticmethod
    def _process_noise_approx(dt: np.floating, var_ang_vel: np.floating, var_bias_walk: np.floating) -> np.ndarray:
        r"""
        Docstring for process_noise_approx
        
        The process noise can be approximated as

        .. math::
            Q_k \approx \begin{bmatrix}
                    \bigl( \sigma_v^2 \Delta t + \frac{1}{3}\sigma_u^2 \Delta t^3 \bigr) I_3 &
                    -\bigl( \tfrac{1}{2} \sigma_u^2 \Delta t^2 \bigr) I_3 \\
                    -\bigl( \tfrac{1}{2} \sigma_u^2 \Delta t^2 \bigr) I_3 &
                    \bigl( \sigma_u^2 \Delta t \bigr) I_3 \\
                \end{bmatrix}

        :see also: Markley & Crassidis, Eq 6.93, pg 260
        :param dt: Description
        :param var_ang_vel: Variance of the angular velocity noise, :math:`\sigma_v^2`
        :param var_bias_walk: Variance of the angular velocity bias noise, or the bias walk variance. :math:`\sigma_u^2`
        :return: Description
        """
        var_v = var_ang_vel
        var_u = var_bias_walk
        Q = np.zeros((6, 6))
        Q[0:3, 0:3] = (var_v * dt + var_u * dt ** 3 / 3) * np.eye(3)
        Q[0:3, 3:6] = -(var_u * dt ** 2 / 2) * np.eye(3)
        Q[3:6, 0:3] = -(var_u * dt ** 2 / 2) * np.eye(3)
        Q[3:6, 3:6] = (var_u * dt) * np.eye(3)
        return Q

    def initialize(self, attitude: Quaternion, gyro_bias: np.ndarray, covariance: np.ndarray) -> None:
        r"""
        Initialize the filter.

        .. math::
            \begin{aligned}
                \hat{\vector{q}}(t_0) &= \hat{\vector{q}}_0 \\
                \hat{\vector{\beta}}(t_0) &= \hat{\vector{\beta}}_0 \\
                P(t_0) &= P_0 \\
                \Delta \hat{\vector{x}}_k^- &= \vector{0}
            \end{aligned}

        :param attitude:
        :param gyro_bias:
        :param covariance:
        """
        self.attitude_est = Quaternion.normalize(attitude)
        self.gyro_bias_est = gyro_bias.reshape((3,1)).copy()
        self.covariance = covariance
        self.state = np.zeros((6, 1))

    def run(self, ang_vel: np.ndarray, observations: Sequence[AttitudeObservationVec] | AttitudeObservationVec):
        r"""
        Entry point for evaluating the Kalman Filter.

        Propagates across :math:`\Delta t`, updates from all observations, and "resets" - moving information from the
        filter state to the global attitude state.
        
        :param ang_vel: The measured angular velocity, :math:`\vector{\omega}`. Used directly (with estimate of bias)
            in propagation step.
        :param observations: Attitude observations, used in the update step.
        """
        self._propagate(ang_vel)
        self._update(observations)
        self._reset()
