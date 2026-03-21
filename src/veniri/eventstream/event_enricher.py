"""Event enricher: derives VeniriEvents from niri events + state.

Subscribes to the shared event bus and re-emits enriched events.
Detection functions are pure logic (no niri IPC).
"""

from niripy import Instance
from niripy.events import (
    WindowClosed,
    WindowFocusChanged,
    WindowLayoutsChanged,
    WindowOpenedOrChanged,
    WindowsChanged,
    WorkspaceActivated,
)
from reactivex import Subject
from reactivex import operators as ops

from veniri.eventstream.functions import of_type
from veniri.logger import logger
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    VnrWindowChangedMonitor,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
)


class EventEnricher:
    def __init__(self, niri: Instance, events: Subject, state: StateTracker):
        self.niri = niri
        self.events = events
        self.state = state

        self._setup_state_pipelines()
        self._setup_enrichment_pipelines()

    # --- State tracking pipelines ---

    def _setup_state_pipelines(self) -> None:
        self.events.pipe(
            of_type(WindowsChanged, WindowOpenedOrChanged, WindowClosed),
            ops.map(self.state.update_windows),
        ).subscribe(
            on_next=lambda window_ids: logger.info(f"State updated for windows: {window_ids}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self.events.pipe(
            of_type(WindowFocusChanged),
            ops.map(self._on_focus_changed),
        ).subscribe(
            on_next=lambda window_id: logger.info(f"Active window: {window_id}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self.events.pipe(
            of_type(WorkspaceActivated),
            ops.map(self._on_workspace_activated),
        ).subscribe(
            on_next=lambda output_name: logger.info(f"Active monitor: {output_name}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    # --- Event enrichment pipelines ---

    def _setup_enrichment_pipelines(self) -> None:
        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.map(lambda e: detect_monitor_switch(self.state, e)),
            ops.filter(lambda e: e is not None),
        ).subscribe(
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # debounce: WindowLayoutsChanged fires multiple times for fullscreen switch to other monitor
        self.events.pipe(
            of_type(WindowLayoutsChanged),
            ops.debounce(0.1),
            ops.map(lambda e: detect_fullscreen_switch(self.state, e)),
            ops.filter(lambda e: e is not None),
        ).subscribe(
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    # --- Niri IPC callbacks ---

    def _on_focus_changed(self, event: WindowFocusChanged) -> int | None:
        try:
            if event.id is not None:
                window = self.niri.get_focused_window()
                output = self.niri.get_focused_output()
                return self.state.track_focused_window(window, output)
            self.state.active_window = None
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error tracking window: {e}")
        return event.id

    def _on_workspace_activated(self, event: WorkspaceActivated) -> str:
        try:
            output = self.niri.get_focused_output()
            return self.state.track_focused_output(output)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error tracking monitor: {e}")
        return "unknown"


# ---------------------------------------------------------------------------
# Pure detection functions (no IPC, no side effects beyond state updates)
# ---------------------------------------------------------------------------


def detect_monitor_switch(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowChangedMonitor | None:
    """Detect if a window moved to a different output, using tracked state."""
    window_id = event.window.id
    if state.active_output is None:
        return None

    current_output = state.active_output.name
    old_output = state.get_window_state(window_id).output
    state.update_window_output(window_id, current_output)

    if old_output != "unknown" and old_output != current_output:
        return VnrWindowChangedMonitor(window_id=window_id, old_output=old_output, new_output=current_output)
    return None


def detect_fullscreen_switch(
    state: StateTracker, event: WindowLayoutsChanged,
) -> VnrWindowFullscreenOpened | VnrWindowFullscreenClosed | None:
    """Detect if the active window entered or left fullscreen."""
    active_window = state.active_window
    active_output = state.active_output
    if not active_window or not active_output or not active_output.logical:
        return None

    layout = next((layout for wid, layout in event.changes if wid == active_window.id), None)
    output_size = (active_output.logical.width, active_output.logical.height)
    was_fullscreen = state.get_window_state(active_window.id).is_fullscreen

    if layout and layout.window_size == output_size:
        state.update_window_fullscreen(active_window.id, is_fullscreen=True)
        return VnrWindowFullscreenOpened(window=active_window, output=active_output.name)

    if was_fullscreen and (not layout or layout.window_size != output_size):
        state.update_window_fullscreen(active_window.id, is_fullscreen=False)
        return VnrWindowFullscreenClosed(window=active_window, output=active_output.name)

    return None
