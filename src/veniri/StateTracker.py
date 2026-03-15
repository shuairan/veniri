from dataclasses import dataclass

from niripy.models import Window, Output


@dataclass
class WindowState:
    output: str
    is_fullscreen: bool


class StateTracker:
    def __init__(self):
        self.active_window: Window | None = None
        self.active_output: Output | None = None
        self.outputs: list[Output] = []
        self._window_states: dict[int, WindowState] = {}

    # --- Window States ---
    def get_window_state(self, window_id: int) -> WindowState:
        if window_id not in self._window_states:
            self._window_states[window_id] = WindowState(output="unknown", is_fullscreen=False)
        return self._window_states[window_id]

    def update_window_output(self, window_id: int, output: str):
        self.get_window_state(window_id).output = output

    def update_window_fullscreen(self, window_id: int, is_fullscreen: bool):
        self.get_window_state(window_id).is_fullscreen = is_fullscreen

    def remove_window(self, window_id: int):
        self._window_states.pop(window_id, None)
