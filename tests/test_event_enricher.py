"""Tests for the pure detection functions in event_enricher."""

from unittest.mock import MagicMock

from conftest import make_window

from veniri.eventstream.event_enricher import detect_column_stacks, detect_fullscreen_switch, detect_monitor_switch
from veniri.state_tracker import StateTracker
from veniri.veniri_events import VnrColumnStackFormed, VnrWindowChangedMonitor, VnrWindowFullscreenClosed, VnrWindowFullscreenOpened


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _output(name: str = "DP-1", width: int = 1920, height: int = 1080):
    output = MagicMock()
    output.name = name
    output.logical.width = width
    output.logical.height = height
    return output


def _window_opened_or_changed(window):
    event = MagicMock()
    event.window = window
    return event


def _layout_changed(window_id: int, size: tuple[int, int]):
    layout = MagicMock()
    layout.window_size = size
    event = MagicMock()
    event.changes = [(window_id, layout)]
    return event


def _layout_changed_empty():
    event = MagicMock()
    event.changes = []
    return event


# ===========================================================================
# detect_monitor_switch
# ===========================================================================

class TestDetectMonitorSwitch:
    def test_returns_none_when_no_active_output(self):
        state = StateTracker()
        state.active_output = None
        win = make_window()
        event = _window_opened_or_changed(win)

        assert detect_monitor_switch(state, event) is None

    def test_returns_none_for_first_event_unknown_output(self):
        """First event for a window — old output is 'unknown', no switch detected."""
        state = StateTracker()
        state.active_output = _output("DP-1")
        win = make_window()
        event = _window_opened_or_changed(win)

        result = detect_monitor_switch(state, event)
        assert result is None
        # But the state should now be tracked
        assert state.get_window_state(win.id).output == "DP-1"

    def test_returns_none_when_output_unchanged(self):
        state = StateTracker()
        state.active_output = _output("DP-1")
        win = make_window()
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        assert detect_monitor_switch(state, event) is None

    def test_detects_output_change(self):
        state = StateTracker()
        state.active_output = _output("DP-2")
        win = make_window()
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        result = detect_monitor_switch(state, event)
        assert isinstance(result, VnrWindowChangedMonitor)
        assert result.window.id == win.id
        assert result.old_output == "DP-1"
        assert result.new_output == "DP-2"

    def test_updates_state_after_detection(self):
        state = StateTracker()
        state.active_output = _output("DP-2")
        win = make_window()
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        detect_monitor_switch(state, event)
        assert state.get_window_state(win.id).output == "DP-2"

    def test_updates_state_even_without_switch(self):
        state = StateTracker()
        state.active_output = _output("DP-1")
        win = make_window()
        event = _window_opened_or_changed(win)

        detect_monitor_switch(state, event)
        assert state.get_window_state(win.id).output == "DP-1"


# ===========================================================================
# detect_fullscreen_switch
# ===========================================================================

class TestDetectFullscreenSwitch:
    def test_returns_none_without_active_window(self):
        state = StateTracker()
        state.active_window = None
        state.active_output = _output()
        event = _layout_changed(1, (1920, 1080))

        assert detect_fullscreen_switch(state, event) is None

    def test_returns_none_without_active_output(self):
        state = StateTracker()
        state.active_window = make_window()
        state.active_output = None
        event = _layout_changed(1, (1920, 1080))

        assert detect_fullscreen_switch(state, event) is None

    def test_returns_none_without_logical_output(self):
        state = StateTracker()
        state.active_window = make_window()
        output = MagicMock()
        output.logical = None
        state.active_output = output
        event = _layout_changed(1, (1920, 1080))

        assert detect_fullscreen_switch(state, event) is None

    def test_detects_fullscreen_opened(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        event = _layout_changed(win.id, (1920, 1080))

        result = detect_fullscreen_switch(state, event)
        assert isinstance(result, VnrWindowFullscreenOpened)
        assert result.window is win
        assert result.output == "DP-1"

    def test_marks_state_as_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        event = _layout_changed(win.id, (1920, 1080))

        detect_fullscreen_switch(state, event)
        assert state.get_window_state(win.id).is_fullscreen is True

    def test_detects_fullscreen_closed(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        state.update_window_fullscreen(win.id, is_fullscreen=True)
        # Window now smaller than output
        event = _layout_changed(win.id, (800, 600))

        result = detect_fullscreen_switch(state, event)
        assert isinstance(result, VnrWindowFullscreenClosed)
        assert result.window is win
        assert result.output == "DP-1"

    def test_marks_state_as_not_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        state.update_window_fullscreen(win.id, is_fullscreen=True)
        event = _layout_changed(win.id, (800, 600))

        detect_fullscreen_switch(state, event)
        assert state.get_window_state(win.id).is_fullscreen is False

    def test_returns_none_when_not_fullscreen_and_size_differs(self):
        """Window is not fullscreen and size doesn't match output — no event."""
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        event = _layout_changed(win.id, (800, 600))

        assert detect_fullscreen_switch(state, event) is None

    def test_returns_none_when_layout_not_for_active_window(self):
        """Layout change is for a different window."""
        win = make_window(window_id=1)
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        event = _layout_changed(99, (1920, 1080))

        assert detect_fullscreen_switch(state, event) is None

    def test_fullscreen_close_on_empty_changes(self):
        """Was fullscreen, no layout in changes — should detect close."""
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        state.update_window_fullscreen(win.id, is_fullscreen=True)
        event = _layout_changed_empty()

        result = detect_fullscreen_switch(state, event)
        assert isinstance(result, VnrWindowFullscreenClosed)

    def test_no_event_on_empty_changes_when_not_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output = _output("DP-1", 1920, 1080)
        event = _layout_changed_empty()

        assert detect_fullscreen_switch(state, event) is None


# ===========================================================================
# detect_column_stacks
# ===========================================================================

def _layout_with_positions(changes: list[tuple[int, tuple[int, int] | None]]):
    """Create a WindowLayoutsChanged mock with column positions."""
    layout_changes = []
    for wid, pos in changes:
        layout = MagicMock()
        layout.pos_in_scrolling_layout = pos
        layout_changes.append((wid, layout))
    event = MagicMock()
    event.changes = layout_changes
    return event


class TestDetectColumnStacks:
    def test_returns_none_for_single_window_in_column(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        event = _layout_with_positions([(1, (3, 1))])

        assert detect_column_stacks(state, event) is None
        assert state.get_window_state(1).is_in_column_stack is False

    def test_detects_stack_when_second_window_joins(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)
        state._window_scrolling_positions[1] = (3, 1)

        event = _layout_with_positions([(2, (3, 2))])
        result = detect_column_stacks(state, event)

        assert isinstance(result, VnrColumnStackFormed)
        assert result.column_index == 3
        assert len(result.windows) == 2
        assert state.get_window_state(1).is_in_column_stack is True
        assert state.get_window_state(2).is_in_column_stack is True

    def test_detects_stack_when_both_windows_arrive_at_once(self):
        """WindowLayoutsChanged contains both windows in one event (e.g. new window opens)."""
        state = StateTracker()
        state.windows[33] = make_window(window_id=33, workspace_id=2)
        state.windows[34] = make_window(window_id=34, workspace_id=2)

        event = _layout_with_positions([(33, (5, 1)), (34, (5, 2))])
        result = detect_column_stacks(state, event)

        assert isinstance(result, VnrColumnStackFormed)
        assert result.column_index == 5
        assert len(result.windows) == 2

    def test_no_refire_when_column_already_stacked(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)
        state._window_scrolling_positions[1] = (3, 1)
        state._window_scrolling_positions[2] = (3, 2)
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        # Another layout change (e.g. resize) — stack already exists
        event = _layout_with_positions([(2, (3, 2))])
        assert detect_column_stacks(state, event) is None

    def test_no_refire_when_stack_moves_to_different_column(self):
        """Stack [24, 20] moves from column 5 to column 6 — no new event."""
        state = StateTracker()
        state.windows[24] = make_window(window_id=24)
        state.windows[20] = make_window(window_id=20)
        state.windows[39] = make_window(window_id=39)
        state._window_scrolling_positions[24] = (5, 1)
        state._window_scrolling_positions[20] = (5, 2)
        state._window_scrolling_positions[39] = (6, 1)
        state.get_window_state(24).is_in_column_stack = True
        state.get_window_state(20).is_in_column_stack = True

        # Stack moves right: 24/20 → column 6, window 39 → column 5
        event = _layout_with_positions([
            (39, (5, 1)), (24, (6, 1)), (20, (6, 2)),
        ])
        assert detect_column_stacks(state, event) is None
        # Window 39 is now alone — should be unmarked
        assert state.get_window_state(39).is_in_column_stack is False
        # Stack windows remain marked
        assert state.get_window_state(24).is_in_column_stack is True
        assert state.get_window_state(20).is_in_column_stack is True

    def test_no_refire_while_stack_scrolls_past_windows(self):
        """Stack moves from col 5 → 6 → 7 — no new events each step."""
        state = StateTracker()
        state.windows[24] = make_window(window_id=24)
        state.windows[20] = make_window(window_id=20)
        state.windows[37] = make_window(window_id=37)
        state.windows[38] = make_window(window_id=38)
        state._window_scrolling_positions[24] = (5, 1)
        state._window_scrolling_positions[20] = (5, 2)
        state._window_scrolling_positions[37] = (6, 1)
        state._window_scrolling_positions[38] = (7, 1)
        state.get_window_state(24).is_in_column_stack = True
        state.get_window_state(20).is_in_column_stack = True

        # Step 1: stack moves to col 6, displacing 37
        event = _layout_with_positions([
            (37, (5, 1)), (24, (6, 1)), (20, (6, 2)),
        ])
        assert detect_column_stacks(state, event) is None

        # Step 2: stack moves to col 7, displacing 38
        event = _layout_with_positions([
            (38, (6, 1)), (24, (7, 1)), (20, (7, 2)),
        ])
        assert detect_column_stacks(state, event) is None

    def test_returns_none_for_windows_in_different_columns(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)
        state._window_scrolling_positions[1] = (2, 1)

        event = _layout_with_positions([(2, (3, 1))])
        assert detect_column_stacks(state, event) is None

    def test_same_column_index_different_workspaces_not_grouped(self):
        """Windows on different workspaces with the same col_x are separate columns."""
        state = StateTracker()
        state.windows[1] = make_window(window_id=1, workspace_id=2)
        state.windows[2] = make_window(window_id=2, workspace_id=3)
        state._window_scrolling_positions[1] = (5, 1)

        event = _layout_with_positions([(2, (5, 1))])
        assert detect_column_stacks(state, event) is None

    def test_detects_stack_despite_other_workspace_at_same_column(self):
        """A column stack on workspace 2 is detected even when workspace 3 also uses col_x=5."""
        state = StateTracker()
        state.windows[10] = make_window(window_id=10, workspace_id=3)
        state.windows[33] = make_window(window_id=33, workspace_id=2)
        state.windows[34] = make_window(window_id=34, workspace_id=2)
        state._window_scrolling_positions[10] = (5, 1)
        state._window_scrolling_positions[33] = (5, 1)

        event = _layout_with_positions([(34, (5, 2))])
        result = detect_column_stacks(state, event)

        assert isinstance(result, VnrColumnStackFormed)
        assert result.column_index == 5
        assert len(result.windows) == 2
        assert all(w.workspace_id == 2 for w in result.windows)

    def test_windows_in_result_sorted_by_row(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)
        state._window_scrolling_positions[2] = (3, 1)

        event = _layout_with_positions([(1, (3, 2))])
        result = detect_column_stacks(state, event)

        assert isinstance(result, VnrColumnStackFormed)
        assert result.windows[0].id == 2
        assert result.windows[1].id == 1

    def test_updates_positions_even_when_no_stack_formed(self):
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        event = _layout_with_positions([(1, (5, 1))])

        detect_column_stacks(state, event)
        assert state._window_scrolling_positions[1] == (5, 1)

    def test_unmarks_when_window_leaves_tiling_layout(self):
        """Window goes fullscreen: pos becomes None, remaining window unmarked."""
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)
        state._window_scrolling_positions[1] = (3, 1)
        state._window_scrolling_positions[2] = (3, 2)
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        # Window 1 goes fullscreen (pos → None)
        event = _layout_with_positions([(1, None)])
        assert detect_column_stacks(state, event) is None
        assert state._window_scrolling_positions[1] is None
        # Window 2 is now alone — should be unmarked
        assert state.get_window_state(2).is_in_column_stack is False

    def test_redetects_after_stack_dissolved_and_reformed(self):
        """Stack dissolves, then reforms — should fire again."""
        state = StateTracker()
        state.windows[1] = make_window(window_id=1)
        state.windows[2] = make_window(window_id=2)

        # Form stack
        event = _layout_with_positions([(1, (3, 1)), (2, (3, 2))])
        result = detect_column_stacks(state, event)
        assert isinstance(result, VnrColumnStackFormed)

        # Dissolve: window 2 moves to its own column
        event = _layout_with_positions([(2, (4, 1))])
        assert detect_column_stacks(state, event) is None
        assert state.get_window_state(1).is_in_column_stack is False
        assert state.get_window_state(2).is_in_column_stack is False

        # Reform: window 2 joins back
        event = _layout_with_positions([(2, (3, 2))])
        result = detect_column_stacks(state, event)
        assert isinstance(result, VnrColumnStackFormed)
