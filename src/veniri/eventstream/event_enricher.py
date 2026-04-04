"""Event enricher: derives VeniriEvents from niri events + state.

Subscribes to the shared event bus and re-emits enriched events.
Detection functions are pure logic (no niri IPC).
"""
import logging
import time

from niripy import Instance
from niripy.events import (
    WindowClosed,
    WindowFocusChanged,
    WindowLayoutsChanged,
    WindowOpenedOrChanged,
    WindowsChanged,
    WorkspaceActivated,
    WorkspacesChanged,
)
from reactivex import Subject
from reactivex import operators as ops

from veniri.eventstream.functions import of_type
from veniri.state_tracker import ColumnChangeKind, StateTracker
from veniri.veniri_events import (
    VnrColumnStackFormed,
    VnrWindowChangedMonitor,
    VnrWindowExpelledFromColumnStack,
    VnrWindowExpelledToFullscreen,
    VnrWindowFocused,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
    VnrWindowOpened,
)


logger = logging.getLogger(__name__)


class EventEnricher:
    def __init__(self, niri: Instance, events: Subject, state: StateTracker):
        self.niri = niri
        self.events = events
        self.state = state
        self._subscriptions: list = []

        self._setup_state_pipelines()
        self._setup_enrichment_pipelines()

    def dispose(self) -> None:
        for sub in self._subscriptions:
            sub.dispose()
        self._subscriptions.clear()

    # --- State tracking pipelines ---

    def _sub(self, observable, **kwargs):
        self._subscriptions.append(observable.subscribe(**kwargs))

    def _setup_state_pipelines(self) -> None:
        self._sub(
            self.events.pipe(
                of_type(WorkspacesChanged),
                ops.map(lambda e: self.state.update_workspaces(e.workspaces)),
            ),
            on_next=lambda ws_ids: logger.debug(f"state updated for workspaces: {ws_ids}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowsChanged, WindowOpenedOrChanged, WindowClosed),
                ops.map(self.state.update_windows),
            ),
            on_next=lambda window_ids: logger.debug(f"state updated for windows: {window_ids}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowFocusChanged),
                ops.map(self._on_focus_changed),
            ),
            on_next=lambda window_id: logger.debug(f"Active window: id={window_id}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WorkspaceActivated),
                ops.map(self._on_workspace_activated),
            ),
            on_next=lambda output_name: logger.info(f"Active monitor: {output_name}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    # --- Event enrichment pipelines ---

    def _setup_enrichment_pipelines(self) -> None:
        self._sub(
            self.events.pipe(
                of_type(WindowOpenedOrChanged),
                ops.map(lambda e: detect_window_opened(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowOpenedOrChanged),
                ops.map(lambda e: detect_window_focused(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowOpenedOrChanged),
                ops.map(lambda e: detect_monitor_switch(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowLayoutsChanged),
                ops.map(lambda e: detect_fullscreen_switch(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # INVARIANT: Subscription order matters here. RxPY's Subject dispatches
        # on_next synchronously in registration order. Departures must run before
        # formations because departures update scrolling positions that formations read.
        self._sub(
            self.events.pipe(
                of_type(WindowLayoutsChanged),
                ops.map(lambda e: detect_column_departures(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        self._sub(
            self.events.pipe(
                of_type(WindowLayoutsChanged),
                ops.map(lambda e: detect_column_formations(self.state, e)),
                ops.filter(lambda e: e is not None),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Correlate departure + fullscreen for the same window
        self._sub(
            self.events.pipe(
                of_type(VnrWindowExpelledFromColumnStack, VnrWindowFullscreenOpened),
                ops.scan(make_column_fullscreen_correlator(self.state), seed=None),
                ops.filter(lambda e: isinstance(e, VnrWindowExpelledToFullscreen)),
            ),
            on_next=self.events.on_next,
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    # --- Niri IPC callbacks ---

    def _on_focus_changed(self, event: WindowFocusChanged) -> int | None:
        try:
            if event.id is not None:
                window = self.niri.get_focused_window()
                output = self.niri.get_focused_output()
                self.state.track_focused_window(window, output.name)
                self.events.on_next(VnrWindowFocused(window=window, output=output.name))
                return event.id
            self.state.active_window = None
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error tracking window: {e}")
        return event.id

    def _on_workspace_activated(self, event: WorkspaceActivated) -> str:
        try:
            output = self.niri.get_focused_output()
            return self.state.track_focused_output(output.name)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error tracking monitor: {e}")
        return "unknown"


# ---------------------------------------------------------------------------
# Pure detection functions (no IPC, no side effects beyond state updates)
# ---------------------------------------------------------------------------


def detect_window_opened(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowOpened | None:
    """Emit VnrWindowOpened when a window is seen for the first time (new-window=true)."""
    try:
        if state.get_window_state(event.window.id).is_new:
            return VnrWindowOpened(window=event.window)
    except KeyError:
        pass
    return None


def detect_window_focused(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowFocused | None:
    """Emit VnrWindowFocused when a new window opens already focused.

    niri does not fire WindowFocusChanged for newly opened windows;
    the focus info is embedded in the WindowOpenedOrChanged event instead.
    """
    window = event.window
    if not window.is_focused:
        return None
    try:
        if not state.get_window_state(window.id).is_new:
            return None
    except KeyError:
        return None
    output = state.get_window_state(window.id).output_name or ""
    return VnrWindowFocused(window=window, output=output)


def detect_monitor_switch(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowChangedMonitor | None:
    """Detect if a window moved to a different output.

    Derives the current output from the window's workspace rather than
    assuming active_output_name (which only reflects the focused monitor).
    """
    window = event.window
    current_output = state.get_output_name_for_window(window)
    if current_output is None:
        return None

    old_output = state.get_window_state(window.id).output_name
    state.update_window_output(window.id, current_output)

    if old_output is not None and old_output != current_output:
        return VnrWindowChangedMonitor(window=window, old_output=old_output, new_output=current_output)
    return None


def detect_fullscreen_switch(
    state: StateTracker, event: WindowLayoutsChanged,
) -> VnrWindowFullscreenOpened | VnrWindowFullscreenClosed | None:
    """Detect if any window entered or left fullscreen."""

    for window_id, layout in event.changes:
        window = state.windows.get(window_id)
        if window is None:
            logger.warning(f"Window {window_id} not available, skipping")
            continue
        ws = state.get_window_state(window_id)
        output = state.get_output(ws.output_name)
        # Fall back to active_output_name for the focused window when output is not yet tracked
        if output is None and state.active_window and state.active_window.id == window_id:
            output = state.get_output(state.active_output_name)
        if output is None or output.logical is None:
            continue

        output_size = (output.logical.width, output.logical.height)
        was_fullscreen = ws.is_fullscreen

        if layout.window_size == output_size and not was_fullscreen:
            state.update_window_fullscreen(window_id, is_fullscreen=True)
            return VnrWindowFullscreenOpened(window=window, output=output.name)

        if was_fullscreen and layout.window_size != output_size:
            state.update_window_fullscreen(window_id, is_fullscreen=False)
            return VnrWindowFullscreenClosed(window=window, output=output.name)

    # A fullscreen window absent from the layout changes has left fullscreen.
    # TODO: Activating triggers a VnrWindowFullscreenClosed for the active window, which just left the column stack!??!
    #  -> results in a bug for sequences
    # changed_ids = {window_id for window_id, _ in event.changes}
    # if state.active_window and state.active_window.id not in changed_ids:
    #    win_id = state.active_window.id
    #    if win_id in state._window_states and state.get_window_state(win_id).is_fullscreen:
    #        state.update_window_fullscreen(win_id, is_fullscreen=False)
    #        output_name = state.get_window_state(win_id).output_name or state.active_output_name or ""
    #        return VnrWindowFullscreenClosed(window=state.active_window, output=output_name)

    return None


def detect_column_departures(
    state: StateTracker, event: WindowLayoutsChanged,
) -> VnrWindowExpelledFromColumnStack | None:
    """Detect a window that separated from its column stack.

    Also updates scrolling positions — must run before detect_column_formations.
    """
    changes = state.process_position_changes(event.changes)
    departures = [c for c in changes if c.kind == ColumnChangeKind.DEPARTED]

    if not departures:
        return None

    if len(departures) > 1:
        logger.warning(
            f"Multiple column departures in one event (unexpected): "
            f"windows {[c.window_id for c in departures]}, only first is emitted",
        )

    dep = departures[0]
    ws = state.get_window_state(dep.window_id)
    return VnrWindowExpelledFromColumnStack(
        window=state.get_window(dep.window_id),
        former_neighbors=[state.get_window(mid) for mid in dep.former_neighbors if mid in state.windows],
        output=ws.output_name or "",
    )


def make_column_fullscreen_correlator(state: StateTracker, max_delay: float = 0.5):
    """Create a scan reducer that correlates departure + fullscreen for the same window.

    The fullscreen event must arrive within *max_delay* seconds of the departure,
    otherwise the pending departure is considered stale and discarded.
    """

    def correlator(
        pending: tuple[VnrWindowExpelledFromColumnStack, float] | VnrWindowExpelledToFullscreen | None,
        event: VnrWindowExpelledFromColumnStack | VnrWindowFullscreenOpened,
    ) -> tuple[VnrWindowExpelledFromColumnStack, float] | VnrWindowExpelledToFullscreen | None:
        if isinstance(event, VnrWindowExpelledFromColumnStack):
            return (event, time.monotonic())  # store with timestamp

        # VnrWindowFullscreenOpened — check if it matches a recent pending departure
        if isinstance(pending, tuple):
            stored_event, ts = pending
            if event.window.id == stored_event.window.id and (time.monotonic() - ts) <= max_delay:
                ws = state.get_window_state(event.window.id)
                return VnrWindowExpelledToFullscreen(
                    window=stored_event.window,
                    former_neighbors=stored_event.former_neighbors,
                    column_position=ws.previous_column_position or 0,
                    output=stored_event.output,
                )
        return None

    return correlator


def detect_column_formations(
    state: StateTracker, event: WindowLayoutsChanged,
) -> VnrColumnStackFormed | None:
    """Detect new column stacks (2+ windows in one column).

    Reads already-updated positions — must run after detect_column_departures.
    """
    result = state.find_new_stacks(event.changes)
    if result is None:
        return None

    _ws_id, col_x, members = result
    state.mark_column_stack(members)
    windows = [state.get_window(wid) for wid in members]
    output = state.get_window_state(members[0]).output_name or ""
    return VnrColumnStackFormed(column_index=col_x, windows=windows, output=output)
