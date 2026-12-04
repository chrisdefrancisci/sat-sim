from matplotlib.ticker import FuncFormatter
import ttkbootstrap as ttk

from SatSim.view.view_2d import View2D, ViewRpy

class SensorView(ttk.Frame):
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
        left_frame = ttk.Frame(main_pane)
        left_pane = ttk.Panedwindow(left_frame, orient="vertical")
        left_pane.pack(fill="both", expand=True, padx=(0,5), pady=0)
        right_frame = ttk.Frame(main_pane)
        right_pane = ttk.Panedwindow(right_frame, orient="vertical")
        right_pane.pack(fill="both", expand=True, padx=(5,0), pady=0)
        main_pane.add(left_frame, weight=1)
        main_pane.add(right_frame, weight=1)

        self.star_count = View2D(left_pane)
        self.star_err = ViewRpy(left_pane)
        self.gyro_err = ViewRpy(right_pane)
        self.gyro_bias = ViewRpy(right_pane)

        left_pane.add(self.star_count, weight=1)
        left_pane.add(self.star_err, weight=1)
        right_pane.add(self.gyro_err, weight=1)
        right_pane.add(self.gyro_bias, weight=1)

        self.star_count.ax.set_title('Star Tracker Count')
        self.star_count.ax.set_ylabel('Count')
        self.star_err.plot.axs[0, 0].set_title('Star Tracker Error')
        self.gyro_err.plot.axs[0, 0].set_title('Gyro Error')
        self.gyro_bias.plot.axs[0, 0].set_title('Gyro Bias')

    def update_times(self, t_min: float, t_max: float) -> None:
        self.star_count.update_times(t_min, t_max, to_min=True)
        self.star_err.update_times(t_min, t_max, to_min=True)
        self.gyro_err.update_times(t_min, t_max, to_min=True)
        self.gyro_bias.update_times(t_min, t_max, to_min=True)

    def clear(self) -> None:
        self.star_count.clear()
        self.star_err.clear()
        self.gyro_err.clear()
        self.gyro_bias.clear()