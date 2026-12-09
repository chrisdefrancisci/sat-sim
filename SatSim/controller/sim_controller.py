import numpy as np
import queue
import threading
import tkinter as tk
import ttkbootstrap as ttk

from SatSim.controller.time_slider import TimeSlider
from SatSim.model.results import Results
from SatSim.model.simulate import Simulate
from SatSim.view.view_results import ResultsView


class SimController(ttk.Frame):
    """
    Runs the simulation and distributes the results to different plots.
    """

    def __init__(self, parent, model: Simulate, view: ResultsView, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.model = model
        self.view = view

        self.total_duration = ttk.DoubleVar(value=0)

        # Both start_var and end_var will be in min
        self.start_var = tk.DoubleVar(value=0.0)
        self.end_var = tk.DoubleVar(value=0.0)

        self._build_widgets()
        self._refresh_view()  # initial draw

    def _build_widgets(self):
        body = ttk.Frame(self)
        body.pack(fill=tk.BOTH, expand=True)
        body.columnconfigure(0, weight=1)

        self.info = ttk.Label(
            body,
            text=f"Total simulated span ≈ {self.total_duration.get() / 60:.1f} min",
            font=("TkDefaultFont", 10, "italic"),
        )
        self.info.grid(row=0, column=0, sticky="w", pady=(0, 10))

        sim = ttk.Frame(body)
        sim.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        sim.columnconfigure(0, weight=1)

        self.time_slider = TimeSlider(sim, self.total_duration, self.start_var, self.end_var,
                                      lambda _=None: self._refresh_view())
        self.time_slider.grid(row=0, column=0, sticky="nsew")
        self.total_duration.trace_add('write', lambda *args: self.time_slider.refresh())
        self.start_var.trace_add('write', lambda *args: self.time_slider.refresh())
        self.end_var.trace_add('write', lambda *args: self.time_slider.refresh())

        self.prog_frame = ttk.Frame(sim)
        self.progress = ttk.Progressbar(self.prog_frame, maximum=100, bootstyle="success-striped")
        self.progress.pack(fill=tk.BOTH, expand=True, padx=20)
        self.prog_label = ttk.Label(self.prog_frame, bootstyle="info")
        self.prog_label.pack(fill=tk.X, expand=True)
        self.prog_frame.grid(row=0, column=0, sticky="nsew", pady=10)
        self.prog_frame.lift()
        self.time_slider.grid_remove()

        button_row = ttk.Frame(body)
        button_row.grid(row=2, column=0, pady=(10, 0), sticky="w")
        self.run_button = ttk.Button(button_row, text="Run Simulation",
                                     command=lambda: self._run())
        self.run_button.pack(side="left", padx=4)

        self.progress_q = queue.Queue()

    def _run(self):
        self.view.clear()

        # Disable UI elements
        self.run_button.config(state="disabled")
        self.progress["value"] = 0
        self.time_slider.grid_remove()
        self.prog_frame.grid()
        self.prog_frame.lift()

        # Run model
        threading.Thread(
            target=self.model.run_simulation,
            args=(self.progress_q,),
            daemon=True).start()

        self._poll_queue()

    def _display_result(self, results: Results):
        # Re-enable UI elements
        self.run_button.config(state="enabled")
        self.progress["value"] = 100
        self.prog_label.config(text="0%")
        self.prog_frame.grid_remove()
        self.time_slider.grid()
        self.time_slider.lift()

        t = results.time
        # Update view - 3D
        palette = [ttk.Style().colors.get(c) for c in ttk.Style().colors]
        self.view.view3d.add_orbit(t, results.target_orbit[0:3, :], color=palette[0], label="Target")
        self.view.view3d.add_orbit(t, results.chaser_orbit[0:3, :], color=palette[1], label="Chaser")

        for idx in np.nonzero(results.delta_v)[0]:
            result = results[idx]
            self.view.view3d.add_impulse(result.time, result.chaser_orbit[0:3], edgecolors=palette[1])

        # Update view - pos error
        pos_lvlh = self.model.get_pos_lvlh(results)
        self.view.pos_lvlh.add_positions(t, pos_lvlh, color=palette[1], label="Chaser")
        vel_lvlh = self.model.get_vel_lvlh(results)
        self.view.vel_lvlh.add_positions(t, vel_lvlh, color=palette[1], label="Chaser")

        # Update view - sensor plots
        self.view.sensor_view.star_count.add_positions(t, np.vstack([t, results.star_count]), color=palette[2], label="Star Count")
        self.view.sensor_view.star_err.add_rpy(t, np.rad2deg(results.star_error), color=palette[2], label="Star Error")

        # Update view - estimator plots
        self.view.view_ang_err.add_rpy(t, np.rad2deg(results.est_attitude_err), color=palette[1], label="Estimated Attitude Error")
        self.view.view_ang_err.add_rpy_bounds(t, np.rad2deg(results.est_attitude_bounds), color=palette[1], label="Estimated Attitude Error")

        # Update view - budget
        self.view.delta_v.add_positions(t, np.vstack([t, np.cumsum(np.abs(results.delta_v))]), color=palette[1])

        # Update controller
        self.total_duration.set(results.time[-1] - results.time[0])
        self._set_range(0.0, self.total_duration.get())
        self.info.config(text=f"Total simulated span ≈ {self.total_duration.get() / 60:.1f} min")

    def _poll_queue(self):
        try:
            kind, payload = self.progress_q.get_nowait()
            if kind == "progress":
                self.progress["value"] = payload
                self.prog_label.config(text=f"{payload:.0f}%")
            elif kind == "done":
                self.progress["value"] = 100
                self.prog_label.config(text="Done")
                self.run_button.config(state="normal")
                self.time_slider.lift()
                self.update_idletasks()
                self._display_result(payload)
                return
            elif kind == "error":
                self.prog_label.config(text=f"Error: {payload}")
                self.run_button.config(state="normal")
                return
        except queue.Empty:
            pass
        self.after(50, self._poll_queue)

    def _set_range(self, start, end):
        self.start_var.set(start)
        self.end_var.set(end)
        self._refresh_view()

    def _refresh_view(self):
        """

        """
        t_min = self.start_var.get()
        t_max = self.end_var.get()

        self.view.update_times(t_min, t_max)
