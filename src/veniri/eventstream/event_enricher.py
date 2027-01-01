"""Event enricher: derives VeniriEvents from niri events + state."""
import logging
import time
from collections.abc import Callable
from typing import Any

from niripy import Instance
from niripy.events import (
    ConfigLoaded,
    WindowClosed,
    WindowFocusChanged,
    WindowLayoutsChanged,
    WindowOpenedOrChanged,
    WindowsChanged,
    WorkspaceActivated,
    WorkspaceActiveWindowChanged,
    WorkspacesChanged,
)
from niripy.models import WindowLayout
from reactivex import Subject

from veniri.state_tracker import ColumnChangeKind, StateTracker
from veniri.veniri_events import (
    AnyEvent,
    VeniriEvent,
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

Emit = Callable[[VeniriEvent], None]


class EventEnricher:
    """Updates the state for each niri event and emits the derived events.

    emit defaults to publishing on the event bus right away. EventProcessor passes a queue
    instead, so that derived events reach the rules after the niri event that caused them.
    """

    def __init__(self, niri: Instance, events: Subject, state: StateTracker, emit: Emit | None = None):
        self.niri = niri
        self.state = state
        self._emit: Emit = emit or events.on_next
        self._correlate = make_column_fullscreen_correlator(state)
        self._pending_departure: Any = None

        # Steps run in the listed order.
        detect = self._detect
        self._steps: dict[type[AnyEvent], list[Callable[[Any], None]]] = {
            ConfigLoaded: [self._refresh_outputs],
            WorkspacesChanged: [self._refresh_outputs, lambda e: state.update_workspaces(e.workspaces)],
            WorkspaceActivated: [self._on_workspace_activated],
            # niri sends this before the WindowOpenedOrChanged of a new window.
            WorkspaceActiveWindowChanged: [
                lambda e: state.set_workspace_active_window(e.workspace_id, e.active_window_id),
            ],
            WindowsChanged: [state.update_windows],
            WindowFocusChanged: [detect(detect_focus_changed)],
            WindowOpenedOrChanged: [
                state.update_windows,
                detect(detect_window_opened),
                detect(detect_window_focused),
                # Compares against the old output's size, so it has to run before the monitor switch.
                detect(detect_fullscreen_switch),
                detect(detect_monitor_switch),
                # Departures update the positions that formations read.
                detect(detect_column_departures),
                detect(detect_column_formations),
            ],
            WindowLayoutsChanged: [
                detect(detect_column_departures),
                detect(detect_column_formations),
                detect(detect_fullscreen_switch),
            ],
            WindowClosed: [detect(detect_fullscreen_window_closed), state.update_windows],
        }
        self._subscription = events.subscribe(on_next=self._handle)

    def dispose(self) -> None:
        self._subscription.dispose()

    def _handle(self, event: AnyEvent) -> None:
        for step in self._steps.get(type(event), []):
            try:
                step(event)
            except Exception:
                logger.exception(f"Error while processing {type(event).__name__}")

    def _detect(self, func: Callable[[StateTracker, Any], Any]) -> Callable[[Any], None]:
        def step(event: Any) -> None:
            result = func(self.state, event)
            for derived in result if isinstance(result, list) else [result]:
                if derived is not None:
                    self._publish(derived)

        return step

    def _publish(self, event: VeniriEvent) -> None:
        self._emit(event)
        if isinstance(event, VnrWindowExpelledFromColumnStack | VnrWindowFullscreenOpened):
            self._pending_departure = self._correlate(self._pending_departure, event)
            if isinstance(self._pending_departure, VnrWindowExpelledToFullscreen):
                self._emit(self._pending_departure)

    def _refresh_outputs(self, _event: ConfigLoaded | WorkspacesChanged) -> None:
        """niri has no output event; monitors and their sizes change along with these events."""
        self.state.outputs = self.niri.get_outputs()

    def _on_workspace_activated(self, event: WorkspaceActivated) -> None:
        if event.focused:
            self.state.focused_workspace_id = event.id
        workspace = self.state.workspaces.get(event.id)
        if event.focused and workspace is not None and workspace.output_name is not None:
            self.state.active_output_name = workspace.output_name


def _layout_changes(event: WindowLayoutsChanged | WindowOpenedOrChanged) -> list[tuple[int, WindowLayout]]:
    """niri does not repeat a layout in WindowLayoutsChanged if WindowOpenedOrChanged already carried it."""
    if isinstance(event, WindowOpenedOrChanged):
        return [(event.window.id, event.window.layout)]
    return event.changes


def detect_window_opened(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowOpened | None:
    """Emit VnrWindowOpened when a window is seen for the first time (new-window=true)."""
    try:
        ws = state.get_window_state(event.window.id)
        if ws.is_new:
            return VnrWindowOpened(
                window=event.window,
                output=ws.output_name or "",
                previous_window=state.get_previous_active_window(event.window),
            )
    except KeyError:
        pass
    return None


def detect_focus_changed(state: StateTracker, event: WindowFocusChanged) -> VnrWindowFocused | None:
    if event.id is None:
        state.set_active_window(None)
        return None
    if event.id not in state.windows:
        logger.warning(f"Focused window {event.id} is unknown, skipping")
        return None
    return _focus_window(state, event.id)


def detect_window_focused(
    state: StateTracker, event: WindowOpenedOrChanged,
) -> VnrWindowFocused | None:
    """Emit VnrWindowFocused when focus arrives embedded in WindowOpenedOrChanged.

    niri does not send WindowFocusChanged in that case, e.g. for windows that open focused.
    """
    return _focus_window(state, event.window.id) if event.window.is_focused else None


def _focus_window(state: StateTracker, window_id: int) -> VnrWindowFocused | None:
    previous = state.active_window
    if previous is not None and previous.id == window_id:
        return None
    window = state.set_active_window(window_id)
    if window is None:
        return None
    output = state.get_window_state(window_id).output_name or state.active_output_name or ""
    return VnrWindowFocused(window=window, output=output, previous_window=previous)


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
    state: StateTracker, event: WindowLayoutsChanged | WindowOpenedOrChanged,
) -> list[VnrWindowFullscreenOpened | VnrWindowFullscreenClosed]:
    """Detect windows that entered or left fullscreen."""
    results: list[VnrWindowFullscreenOpened | VnrWindowFullscreenClosed] = []
    for window_id, layout in _layout_changes(event):
        window = state.windows.get(window_id)
        if window is None:
            logger.warning(f"Window {window_id} not available, skipping")
            continue
        is_fullscreen = state.fills_output(window_id, layout)
        output = state.get_window_output(window_id)
        if is_fullscreen is None or output is None or is_fullscreen == state.get_window_state(window_id).is_fullscreen:
            continue
        state.update_window_fullscreen(window_id, is_fullscreen=is_fullscreen)
        event_type = VnrWindowFullscreenOpened if is_fullscreen else VnrWindowFullscreenClosed
        results.append(event_type(window=window, output=output.name))
    return results


def detect_fullscreen_window_closed(state: StateTracker, event: WindowClosed) -> VnrWindowFullscreenClosed | None:
    """A window that closes while fullscreen also leaves fullscreen. Must run before the window is removed."""
    if event.id not in state.windows:
        return None
    ws = state.get_window_state(event.id)
    if not ws.is_fullscreen:
        return None
    return VnrWindowFullscreenClosed(window=state.get_window(event.id), output=ws.output_name or "")


def detect_column_departures(
    state: StateTracker, event: WindowLayoutsChanged | WindowOpenedOrChanged,
) -> VnrWindowExpelledFromColumnStack | None:
    """Detect a window that separated from its column stack.

    Also updates scrolling positions, so it must run before detect_column_formations.
    """
    if isinstance(event, WindowOpenedOrChanged):
        position = event.window.layout.pos_in_scrolling_layout
        if position is not None:
            # The neighbours' new positions follow in WindowLayoutsChanged, comparing now would be premature.
            state.set_scrolling_position(event.window.id, position)
            return None

    changes = state.process_position_changes(_layout_changes(event))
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
    state: StateTracker, _event: WindowLayoutsChanged | WindowOpenedOrChanged,
) -> VnrColumnStackFormed | None:
    """Detect a new or grown column stack. Must run after detect_column_departures."""
    stack = state.find_new_stack()
    if stack is None:
        return None

    col_x, members = stack
    state.mark_column_stack(members)
    windows = [state.get_window(wid) for wid in members]
    output = state.get_window_state(members[0]).output_name or ""
    return VnrColumnStackFormed(column_index=col_x, windows=windows, output=output)
