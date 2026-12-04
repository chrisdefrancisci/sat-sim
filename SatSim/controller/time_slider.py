import ttkbootstrap as ttk
from functools import wraps

def disable_while_running(func):
    @wraps(func)
    def wrapper(event, *args, **kwargs):
        widget = event.widget
        
        # Ignore if already disabled (prevents queued clicks)
        if str(widget.cget("state")) == "disabled":
            return
            
        widget.configure(state="disabled")
        widget.update_idletasks()  # Force UI to visually gray out immediately
        
        try:
            return func(event, *args, **kwargs)
        finally:
            widget.configure(state="normal")
            
    return wrapper

class TimeSlider(ttk.Frame):
    def __init__(self, parent, duration: ttk.DoubleVar, start: ttk.DoubleVar, end: ttk.DoubleVar, command, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)

        self.duration = duration
        self.start = start
        self.end = end
        total_min = duration.get() / 60.0

        self.command = disable_while_running(command)

        ttk.Label(self, text="Start time (min):").grid(row=1, column=0, sticky="w")
        self.start_scale = ttk.Scale(
            self, from_=0.0, to=total_min, variable=self.start,
            orient="horizontal",
            length=320,
        )
        self.start_scale.bind("<ButtonRelease-1>", self.command)
        self.start_scale.bind("<KeyRelease>", self.command)
        self.start_scale.grid(row=1, column=1, sticky="ew", padx=8)
        self.start_label = ttk.Label(self, text=f"{self.start.get():.1f}")
        self.start_label.grid(row=1, column=2, sticky="w")

        # --- End time slider ---
        ttk.Label(self, text="End time (min):").grid(row=2, column=0, sticky="w")
        self.end_scale = ttk.Scale(
            self, from_=0.0, to=total_min, variable=self.end,
            orient="horizontal",
            length=320,
        )
        self.end_scale.bind("<ButtonRelease-1>", self.command)
        self.end_scale.bind("<KeyRelease>", self.command)
        self.end_scale.grid(row=2, column=1, sticky="ew", padx=8)
        self.end_label = ttk.Label(self, text=f"{self.end.get():.1f}")
        self.end_label.grid(row=2, column=2, sticky="w")

        self.columnconfigure(1, weight=1)

    def refresh(self):
        start_min = self.start.get() / 60.0
        end_min = self.end.get() / 60.0
        self.start_label.config(text=f"{start_min:.1f}")
        self.end_label.config(text=f"{end_min:.1f}")
        self.start_scale.configure(to=self.duration.get())
        self.end_scale.configure(to=self.duration.get())
        

    