import ttkbootstrap as ttk

from SatSim.view.view_2d import View2D, ViewRpy

class EstimatorView(ttk.Frame):
    """
    Creates a frame to hold data from the star tracker and gyro.
    """
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

        # Construct window panes
        main_pane = ttk.Panedwindow(self.body, orient="horizontal")
        main_pane.pack(fill="both", expand=True, padx=5, pady=5)

        self.attitude_est = ViewRpy(main_pane)
        self.bias_est = ViewRpy(main_pane)

        main_pane.add(self.attitude_est, weight=1)
        main_pane.add(self.bias_est, weight=1)

        # self.attitude_est.plot.axs[0, 0].set_title('Attitude Estimate')
        # self.bias_est.plot.axs[0, 0].set_title('Bias Estimate')

    def update_times(self, t_min: float, t_max: float) -> None:
        self.attitude_est.update_times(t_min, t_max, to_min=True)
        self.bias_est.update_times(t_min, t_max, to_min=True)

    def clear(self) -> None:
        self.attitude_est.clear()
        self.bias_est.clear()
