"""Shared test helpers for rule engine and sequence matcher tests."""

from unittest.mock import MagicMock

from niripy import Instance
from niripy.events import NiriEvent, WindowOpenedOrChanged
from niripy.models import Window, WindowLayout
from reactivex import Subject

from veniri.eventstream.rule_engine import RuleEngine
from veniri.rules.types import Action
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrWindowChangedMonitor


_LAYOUT = WindowLayout.model_validate({
    "window_size": [100, 100], "tile_size": [100, 100],
    "pos_in_scrolling_layout": [0, 0],
    "tile_pos_in_workspace_view": [0, 0],
    "window_offset_in_tile": [0, 0],
})
_NIRI_MOCK = MagicMock()


class RecordingAction(Action):
    """Action that records every execute() call."""
    label: str = "test"
    calls: list[AnyEvent] = []

    def model_post_init(self, _context):
        object.__setattr__(self, "calls", [])

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        self.calls.append(event)


def make_window(*, window_id: int = 1, app_id: str = "test", title: str = "test", workspace_id: int | None = 1, pid: int | None = 1) -> Window:
    return Window.model_validate({
        "id": window_id, "title": title, "app_id": app_id, "pid": pid,
        "workspace_id": workspace_id, "is_focused": False, "is_floating": False,
        "is_urgent": False, "layout": _LAYOUT, "focus_timestamp": None,
    }, context={"instance": _NIRI_MOCK})


def make_window_opened_event(*, window_id: int = 1, app_id: str = "test", title: str = "test") -> WindowOpenedOrChanged:
    return WindowOpenedOrChanged(window=make_window(window_id=window_id, app_id=app_id, title=title))


def make_monitor_event(
    *, window_id: int = 1, old_output: str = "DP-1", new_output: str = "DP-2",
) -> VnrWindowChangedMonitor:
    return VnrWindowChangedMonitor(
        window=make_window(window_id=window_id), old_output=old_output, new_output=new_output,
    )


def make_action(label: str = "test") -> RecordingAction:
    return RecordingAction(label=label)


def make_engine() -> tuple[RuleEngine, Subject, StateTracker]:
    niri = MagicMock()
    events: Subject = Subject()
    state = StateTracker()
    engine = RuleEngine(niri, events, state)
    return engine, events, state
