import ttkbootstrap as ttk

from SatSim.view.view_3d import View3D
from SatSim.view.view_2d import View2D

class OrbitView(ttk.Frame):
    """
    Creates a frame to hold 3D orbit visualization and 
    local-vertical local-horizontal position, and velocity errors.
    """
    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

        # Construct window panes, left, right top, right bottom
        main_pane = ttk.Panedwindow(self.body, orient="horizontal")
        main_pane.pack(fill="both", expand=True, padx=5, pady=5)
        right_frame = ttk.Frame(main_pane)
        right_pane = ttk.Panedwindow(right_frame, orient="vertical")
        right_pane.pack(fill="both", expand=True, padx=(5,0), pady=0)

        self.pos_3d = View3D(main_pane)
        self.pos_lvlh = View2D(right_pane)
        self.vel_lvlh = View2D(right_pane)

        main_pane.add(self.pos_3d, weight=2)
        main_pane.add(right_frame, weight=1)
        right_pane.add(self.pos_lvlh, weight=1)
        right_pane.add(self.vel_lvlh, weight=1)

        self.pos_lvlh.ax.set_title('Chaser Pos in Target Local Vertical, Local Horizontal')
        self.pos_lvlh.ax.set_xlabel('Radial (km)')
        self.pos_lvlh.ax.set_ylabel('In-track (km)')
        self.vel_lvlh.ax.set_title('Chaser Vel in Target Local Vertical, Local Horizontal')
        self.vel_lvlh.ax.set_xlabel('Radial (km/s)')
        self.vel_lvlh.ax.set_ylabel('In-track (km/s)')

    def update_times(self, t_min: float, t_max: float) -> None:
        self.pos_3d.update_times(t_min, t_max)
        self.pos_lvlh.update_times(t_min, t_max)
        self.vel_lvlh.update_times(t_min, t_max)

    def clear(self) -> None:
        self.pos_3d.clear()
        self.pos_lvlh.clear()
        self.vel_lvlh.clear()