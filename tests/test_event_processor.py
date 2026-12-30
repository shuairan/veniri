"""Event streams as niri sends them, from the raw event to the derived events."""

from unittest.mock import MagicMock, patch

import pytest
from conftest import _NIRI_MOCK, make_action, make_window
from niripy.events import (
    WindowClosed,
    WindowFocusChanged,
    WindowLayoutsChanged,
    WindowOpenedOrChanged,
    WindowsChanged,
    WorkspacesChanged,
)
from niripy.models import WindowLayout, Workspace

from veniri.config.rule_config import RuleConfig, SequenceRuleConfig
from veniri.eventstream.event_processor import EventProcessor
from veniri.veniri_events import (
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


FULL = (1920, 1080)


def layout(pos=(1, 1), size=(800, 600)):
    return WindowLayout(
        pos_in_scrolling_layout=pos, window_size=size, tile_size=size,
        tile_pos_in_workspace_view=None, window_offset_in_tile=(0, 0),
    )


def window(window_id, *, ws=1, pos=(1, 1), size=(800, 600), focused=False, **kwargs):
    win = make_window(window_id=window_id, workspace_id=ws, **kwargs)
    return win.model_copy(update={"layout": layout(pos, size), "is_focused": focused})


def workspaces(**outputs):
    """workspaces(w1="DP-1") -> workspace 1 on DP-1."""
    return WorkspacesChanged(workspaces=[
        Workspace.model_validate({
            "id": int(key[1:]), "idx": 1, "name": None, "output": output, "is_urgent": False,
            "is_active": True, "is_focused": key == "w1", "active_window_id": None,
        }, context={"instance": _NIRI_MOCK})
        for key, output in outputs.items()
    ])


class Session:
    def __init__(self, *windows):
        self.niri = MagicMock()
        self.niri.get_outputs.return_value = []
        for name in ("DP-1", "DP-2"):
            output = MagicMock()
            output.name = name
            output.logical.width, output.logical.height = FULL
            self.niri.get_outputs.return_value.append(output)
        self.processor = EventProcessor(self.niri)
        self.seen: list = []
        self.processor.events.subscribe(self.seen.append)
        self.send(workspaces(w1="DP-1", w2="DP-2"), WindowsChanged(windows=list(windows)))

    def send(self, *events) -> list[VeniriEvent]:
        """Process niri events and return the derived ones."""
        self.seen.clear()
        for event in events:
            self.processor.process_niri_event(event)
        return [e for e in self.seen if isinstance(e, VeniriEvent)]


def types(events):
    return [type(e) for e in events]


def layouts(*changes):
    return WindowLayoutsChanged(changes=list(changes))


def test_rules_see_niri_event_before_derived_event():
    session = Session()
    action = make_action()
    for event_type in (VnrWindowOpened, WindowOpenedOrChanged):
        session.processor.rules.register_rule(RuleConfig(event_type=event_type, actions=[action]))
    session.send(WindowOpenedOrChanged(window=window(1)))
    assert types(action.calls) == [WindowOpenedOrChanged, VnrWindowOpened]


def test_failing_detection_keeps_working_afterwards():
    session = Session(window(1))
    with patch.object(session.processor.state, "get_output_name_for_window", side_effect=RuntimeError):
        session.send(WindowOpenedOrChanged(window=window(1)))
    assert types(session.send(WindowOpenedOrChanged(window=window(1, ws=2)))) == [VnrWindowChangedMonitor]


class TestFocus:
    def test_fast_focus_changes_report_each_window(self):
        """Uses the id from the event, as niri may be further ahead when asked via IPC."""
        session = Session(window(1, focused=True), window(2), window(3))
        events = session.send(WindowFocusChanged(id=2), WindowFocusChanged(id=3))
        assert [(e.previous_window.id, e.window.id) for e in events] == [(1, 2), (2, 3)]
        assert events[0].window.is_focused
        session.niri.get_focused_window.assert_not_called()

    def test_window_opening_focused_has_previous_window(self):
        session = Session(window(1, focused=True))
        _, focused = session.send(WindowOpenedOrChanged(window=window(2, focused=True)))
        assert (focused.previous_window.id, focused.window.id) == (1, 2)
        [focused] = session.send(WindowFocusChanged(id=1))
        assert focused.previous_window.id == 2

    def test_title_change_of_focused_window_is_no_focus_change(self):
        session = Session(window(1, focused=True))
        assert session.send(WindowOpenedOrChanged(window=window(1, focused=True, title="new"))) == []


class TestMonitor:
    def test_moved_workspace_does_not_fire_late(self):
        session = Session(window(1))
        assert session.send(workspaces(w1="DP-2")) == []
        assert session.send(WindowOpenedOrChanged(window=window(1, title="new"))) == []

    def test_move_is_reported_even_after_focus_change(self):
        session = Session(window(1), window(2, focused=True))
        session.niri.get_focused_output.return_value.name = "DP-2"
        events = session.send(WindowFocusChanged(id=1), WindowOpenedOrChanged(window=window(1, ws=2, focused=True)))
        assert types(events) == [VnrWindowFocused, VnrWindowChangedMonitor]


class TestFullscreen:
    def test_window_opens_fullscreen(self):
        events = Session().send(WindowOpenedOrChanged(window=window(1, size=FULL)))
        assert types(events) == [VnrWindowOpened, VnrWindowFullscreenOpened]

    @pytest.mark.parametrize("already_fullscreen", [True, False])
    def test_closing_a_fullscreen_window(self, already_fullscreen):
        """Also when it was fullscreen before veniri started or reloaded its config."""
        session = Session(window(1, size=FULL if already_fullscreen else (800, 600)))
        session.send(layouts((1, layout(size=FULL))))
        [closed] = session.send(WindowClosed(id=1))
        assert isinstance(closed, VnrWindowFullscreenClosed)
        assert closed.window.id == 1

    def test_two_windows_in_one_event(self):
        session = Session(window(1, size=FULL), window(2, ws=2))
        events = session.send(layouts((1, layout()), (2, layout(size=FULL))))
        assert types(events) == [VnrWindowFullscreenClosed, VnrWindowFullscreenOpened]

    def test_expelled_to_fullscreen_in_one_event(self):
        session = Session(window(1, pos=(1, 1)), window(2, pos=(1, 2)))
        events = session.send(layouts((2, layout((2, 1), FULL)), (1, layout())))
        assert types(events) == [
            VnrWindowExpelledFromColumnStack, VnrWindowFullscreenOpened, VnrWindowExpelledToFullscreen,
        ]


class TestColumns:
    def test_closing_a_column_is_no_stack(self):
        """niri sends the shifted layouts before WindowClosed."""
        session = Session(window(1, pos=(1, 1)), window(2, pos=(2, 1)))
        assert session.send(layouts((2, layout((1, 1)))), WindowClosed(id=1)) == []

    def test_opening_a_column_is_no_stack(self):
        session = Session(window(1, pos=(1, 1)))
        events = session.send(WindowOpenedOrChanged(window=window(2, pos=(1, 1))), layouts((1, layout((2, 1)))))
        assert types(events) == [VnrWindowOpened]

    def test_window_on_other_workspace_leaves_no_ghost(self):
        session = Session(window(1, pos=(1, 1)), window(2, pos=(2, 1)), window(3, pos=(3, 1)))
        session.send(WindowOpenedOrChanged(window=window(1, ws=2)))
        assert session.send(layouts((2, layout((1, 1))), (3, layout((1, 2))))) != []
        [formed] = [e for e in [*session.seen] if isinstance(e, VnrColumnStackFormed)]
        assert [w.id for w in formed.windows] == [2, 3]


class TestSameWindowSequence:
    def _session(self, *event_types, same_window=True, strict=False, break_on=()):
        session = Session(window(1), window(2), window(3))
        done = make_action()
        session.processor.rules.register_sequence_rule(SequenceRuleConfig(
            steps=[{"event_type": event_type, "actions": []} for event_type in event_types],
            same_window=same_window, strict=strict, break_on=list(break_on), actions=[done],
        ))
        return session, done

    def _fullscreen(self, *window_ids):
        return [layouts((wid, layout((wid, 1), FULL))) for wid in window_ids]

    def _windowed(self, window_id):
        return layouts((window_id, layout((window_id, 1))))

    @pytest.mark.parametrize("same_window", [True, False])
    def test_other_window_does_not_complete_the_sequence(self, same_window):
        session, done = self._session(WindowFocusChanged, WindowClosed, same_window=same_window)
        session.send(WindowFocusChanged(id=1), WindowClosed(id=2))
        assert len(done.calls) == (0 if same_window else 1)

    @pytest.mark.parametrize("strict", [True, False])
    def test_windows_progress_independently(self, strict):
        session, done = self._session(VnrWindowFullscreenOpened, VnrWindowFullscreenClosed, strict=strict)
        session.send(*self._fullscreen(1, 2), self._windowed(1), self._windowed(2))
        assert [e.window.id for e in done.calls] == [1, 2]

    def test_only_the_same_window_breaks(self):
        session, done = self._session(
            VnrWindowFullscreenOpened, VnrWindowFullscreenClosed, break_on=["WindowClosed"],
        )
        session.send(*self._fullscreen(1, 2), WindowClosed(id=3), WindowClosed(id=2), self._windowed(1))
        assert [e.window.id for e in done.calls] == [1]

    def test_event_without_window_breaks_all(self):
        session, done = self._session(
            VnrWindowFullscreenOpened, VnrWindowFullscreenClosed, break_on=["WorkspacesChanged"],
        )
        session.send(*self._fullscreen(1, 2), workspaces(w1="DP-1", w2="DP-2"), self._windowed(1), self._windowed(2))
        assert done.calls == []

    def test_completes_for_window_closed_while_fullscreen(self):
        session, done = self._session(VnrWindowFullscreenOpened, VnrWindowFullscreenClosed)
        session.send(*self._fullscreen(1), WindowClosed(id=1))
        assert [e.window.id for e in done.calls] == [1]
