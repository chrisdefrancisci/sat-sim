import ttkbootstrap as ttk

from SatSim.view.plot import Plot
from SatSim.view.view_3d import View3D
from SatSim.view.view_2d import View2D, ViewRpy, ViewN
from SatSim.view.view_orbit import OrbitView


class LrPlotsView(ttk.Frame):
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

        main_pane = ttk.Panedwindow(self.body, orient="horizontal")
        main_pane.pack(fill="both", expand=True, padx=5, pady=5)

        left_pane = ttk.Panedwindow(main_pane, orient="vertical")
        main_pane.add(left_pane, weight=1)

        right_pane = ttk.Panedwindow(main_pane, orient="vertical")
        main_pane.add(right_pane, weight=1)

        self.plot_left = View2D(left_pane)
        self.plot_right = View2D(right_pane)

        left_pane.add(self.plot_left, weight=1)
        right_pane.add(self.plot_right, weight=1)

    def update_times(self, t_min: float, t_max: float) -> None:
        for plot in [self.plot_left, self.plot_right]:
            plot.update_times(t_min, t_max)
            
    def clear(self) -> None:
        for plot in [self.plot_left, self.plot_right]:
            plot.clear()


class QuadPlotsView(ttk.Frame):
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

        main_pane = ttk.Panedwindow(self.body, orient="horizontal")
        main_pane.pack(fill="both", expand=True, padx=5, pady=5)

        left_pane = ttk.Panedwindow(main_pane, orient="vertical")
        main_pane.add(left_pane, weight=1)

        right_pane = ttk.Panedwindow(main_pane, orient="vertical")
        main_pane.add(right_pane, weight=1)

        self.plot_ne = View2D(right_pane)
        self.plot_nw = ViewRpy(left_pane)
        self.plot_se = View2D(right_pane)
        self.plot_sw = ViewRpy(left_pane)

        left_pane.add(self.plot_nw, weight=1)
        left_pane.add(self.plot_sw, weight=1)
        right_pane.add(self.plot_ne, weight=1)
        right_pane.add(self.plot_se, weight=1)

    def update_times(self, t_min: float, t_max: float) -> None:
        for plot in [self.plot_ne, self.plot_nw, self.plot_sw, self.plot_se]:
            plot.update_times(t_min, t_max)

    def clear(self) -> None:
        for plot in [self.plot_ne, self.plot_nw, self.plot_sw, self.plot_se]:
            plot.clear()


class ResultsView(ttk.Frame):
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)

        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)

        # Orbit view
        self.orbit_view = OrbitView(self.notebook)
        self.notebook.add(self.orbit_view, text="Orbit View")
        # Expose plots for convenience
        self.view3d = self.orbit_view.pos_3d
        self.pos_lvlh = self.orbit_view.pos_lvlh
        self.vel_lvlh = self.orbit_view.vel_lvlh

        # 2-D error plots view
        self.viewError = QuadPlotsView(self.notebook)
        self.notebook.add(self.viewError, text="Error Plots")

        # Angle plots view
        self.view_rpy = self.viewError.plot_nw
        self.view_ang_err = self.viewError.plot_sw

        # Fuel consumption view
        self.viewBudget = LrPlotsView(self.notebook)
        self.notebook.add(self.viewBudget, text="Budget Plots")
        self.delta_v = self.viewBudget.plot_right
        self.delta_v.ax.set_title('Delta-v plot')
        self.delta_v.ax.set_xlabel('Time (min)')
        self.delta_v.ax.set_ylabel('Delta v (km/s)')

    def update_times(self, t_min: float, t_max: float) -> None:
        self.orbit_view.update_times(t_min, t_max)
        self.viewError.update_times(t_min, t_max)
        self.viewBudget.update_times(t_min, t_max)

    def clear(self) -> None:
        self.orbit_view.clear()
        self.viewError.clear()
        self.viewBudget.clear()
