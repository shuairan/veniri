from dataclasses import dataclass
from typing import cast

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

    # --- Window States ---
    def get_window_state(self, window_id: int) -> WindowState:
        if window_id not in self._window_states:
            self._window_states[window_id] = WindowState(output="unknown", is_fullscreen=False)
        return self._window_states[window_id]

    def update_window_output(self, window_id: int, output: str) -> None:
        self.get_window_state(window_id).output = output

    def update_window_fullscreen(self, window_id: int, *, is_fullscreen: bool) -> None:
        self.get_window_state(window_id).is_fullscreen = is_fullscreen

    def remove_window(self, window_id: int) -> None:
        self._window_states.pop(window_id, None)

    def update_windows(self, e: WindowsChanged | WindowOpenedOrChanged | WindowClosed) -> list[int]:
        event_type = type(e)
        ids = []
        if event_type == WindowsChanged:
            event = cast("WindowsChanged", e)
            self.windows = {win.id: win for win in event.windows}
            ids.extend(win.id for win in event.windows)
        elif event_type == WindowOpenedOrChanged:
            event = cast("WindowOpenedOrChanged", e)
            window = event.window
            self.windows[window.id] = window
            ids.append(window.id)
        elif event_type == WindowClosed:
            event = cast("WindowClosed", e)
            self.windows.pop(event.id, None)
            ids.append(event.id)
        else:
            logger.error("Unknown event type")

        return ids

    def get_window(self, window_id: int) -> Window:
        return self.windows[window_id]
