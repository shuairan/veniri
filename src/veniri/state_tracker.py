from dataclasses import dataclass

from niripy.events import WindowClosed, WindowOpenedOrChanged, WindowsChanged
from niripy.models import Output, Window

from veniri.logger import logger


@dataclass
class WindowState:
    output: str
    is_fullscreen: bool


class StateTracker:
    def __init__(self) -> None:
        self.active_window: Window | None = None
        self.active_output: Output | None = None
        self.outputs: list[Output] = []
        self._window_states: dict[int, WindowState] = {}
        self.windows: dict[int, Window] = {}

    # --- High-level tracking (called from EventProcessor) ---

    def track_focused_window(self, window: Window | None, output: Output) -> int | None:
        """Update active window and output after a focus change."""
        self.active_window = window
        self.active_output = output
        if window is not None:
            self.update_window_output(window.id, output.name)
            return window.id
        return None

    def track_focused_output(self, output: Output) -> str:
        """Update active output after a workspace activation."""
        self.active_output = output
        return output.name

    # --- Window States ---

    def get_window_state(self, window_id: int) -> WindowState:
        if window_id not in self._window_states:
            self._window_states[window_id] = WindowState(output="unknown", is_fullscreen=False)
        return self._window_states[window_id]

    def update_window_output(self, window_id: int, output: str) -> None:
        logger.debug(f"state updated for window {window_id}: output={output}")
        self.get_window_state(window_id).output = output

    def update_window_fullscreen(self, window_id: int, *, is_fullscreen: bool) -> None:
        logger.debug(f"state updated for window {window_id}: fullscreen={is_fullscreen}")
        self.get_window_state(window_id).is_fullscreen = is_fullscreen

    def remove_window(self, window_id: int) -> None:
        self._window_states.pop(window_id, None)

    # --- Windows dict ---

    def update_windows(self, e: WindowsChanged | WindowOpenedOrChanged | WindowClosed) -> list[int]:
        if isinstance(e, WindowsChanged):
            self.windows = {win.id: win for win in e.windows}
            return [win.id for win in e.windows]
        if isinstance(e, WindowOpenedOrChanged):
            self.windows[e.window.id] = e.window
            return [e.window.id]
        if isinstance(e, WindowClosed):
            self.windows.pop(e.id, None)
            return [e.id]
        logger.error(f"Unknown event type: {type(e).__name__}")
        return []

    def get_window(self, window_id: int) -> Window:
        return self.windows[window_id]
