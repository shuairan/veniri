from unittest.mock import MagicMock, call

import pytest
from conftest import make_window
from niripy.events import (
    WindowFocusChanged,
    WindowOpenedOrChanged,
    WindowsChanged,
    WorkspaceActiveWindowChanged,
    WorkspacesChanged,
)
from niripy.models import Workspace

from veniri.config.rule_config import RuleConfig
from veniri.eventstream.event_processor import EventProcessor
from veniri.rules.actions import ReplacePreviousWindow
from veniri.rules.filter import FilterSet
from veniri.state_tracker import StateTracker
from veniri.veniri_events import VnrWindowFocused, VnrWindowOpened


NEW, OLD = 10, 20


def _at(window_id, position):
    window = make_window(window_id=window_id)
    return window.model_copy(update={
        "layout": window.layout.model_copy(update={"pos_in_scrolling_layout": position}),
    })


def _execute(positions, active=NEW, workspaces=None, event_type=VnrWindowOpened, focused_workspace=1):
    state = StateTracker()
    for wid, position in positions.items():
        state.init_window(make_window(window_id=wid, workspace_id=(workspaces or {}).get(wid, 1)))
        state.set_scrolling_position(wid, position)
    state.focused_workspace_id = focused_workspace
    state.set_workspace_active_window(state.windows[active].workspace_id, active)
    niri = MagicMock()
    event = event_type(window=state.windows[NEW], output="DP-1", previous_window=state.windows[OLD])
    ReplacePreviousWindow().execute(event, niri, state)
    return niri.action.call_args_list


@pytest.mark.parametrize(("row", "moves_up"), [(1, 2), (2, 1), (3, 0)])
def test_takes_position_in_stack(row, moves_up):
    others = iter([30, 40])
    column = {OLD if r == row else next(others): (2, r) for r in (1, 2, 3)}
    assert _execute({**column, NEW: (3, 1)}) == [
        call("consume-or-expel-window-left", id=NEW),
        *[call("move-window-up")] * moves_up,
        call("close-window", id=OLD),
    ]


@pytest.mark.parametrize("position", [None, (1, 1), (4, 1)])
def test_skips_when_not_directly_right(position):
    assert _execute({OLD: (2, 1), NEW: position}) == []


def test_supports_focus_event():
    assert len(_execute({OLD: (1, 1), NEW: (2, 1)}, event_type=VnrWindowFocused)) == 2


def test_skips_when_workspace_is_not_focused():
    assert _execute({OLD: (1, 1), NEW: (2, 1)}, focused_workspace=2) == []


def test_skips_when_previous_window_is_floating():
    assert _execute({OLD: None, NEW: (1, 1)}) == []


def test_skips_on_other_workspace():
    assert _execute({OLD: (1, 1), NEW: (2, 1)}, workspaces={NEW: 2}, focused_workspace=2) == []


def test_skips_when_no_longer_active():
    assert _execute({OLD: (1, 1), NEW: (2, 1)}, active=OLD) == []


class TestOverview:
    """niri event order from the log: no window is focused, the active window changes before the window opens."""

    def _processor(self):
        niri = MagicMock()
        niri.get_outputs.return_value = []
        processor = EventProcessor(niri)
        opened = []
        processor.events.subscribe(lambda e: opened.append(e) if isinstance(e, VnrWindowOpened) else None)
        workspace = Workspace.model_validate({
            "id": 1, "idx": 1, "name": None, "output": "DP-2", "is_urgent": False, "is_active": True,
            "is_focused": True, "active_window_id": OLD,
        }, context={"instance": niri})
        processor.process_niri_event(WorkspacesChanged.model_construct(workspaces=[workspace]))
        processor.process_niri_event(WindowsChanged.model_construct(windows=[_at(OLD, (1, 1))]))
        processor.process_niri_event(WindowFocusChanged(id=None))
        return processor, niri, opened

    def test_replaces_without_focus(self):
        processor, niri, opened = self._processor()
        processor.rules.register_rule(RuleConfig.model_construct(
            event_type=VnrWindowOpened, filter=FilterSet(), actions=[ReplacePreviousWindow()],
        ))
        processor.process_niri_event(WorkspaceActiveWindowChanged(workspace_id=1, active_window_id=NEW))
        processor.process_niri_event(WindowOpenedOrChanged.model_construct(window=_at(NEW, (2, 1))))

        assert opened[0].output == "DP-2"
        assert opened[0].previous_window.id == OLD
        assert niri.action.call_args_list == [
            call("consume-or-expel-window-left", id=NEW), call("close-window", id=OLD),
        ]

    def test_no_previous_window_when_opened_in_background(self):
        processor, _, opened = self._processor()
        processor.process_niri_event(WindowOpenedOrChanged.model_construct(window=_at(NEW, (2, 1))))
        assert opened[0].previous_window is None
