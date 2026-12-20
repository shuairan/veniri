"""Tests for the pure detection functions in event_enricher."""

from unittest.mock import MagicMock, patch

from conftest import make_window

from veniri.eventstream.event_enricher import (
    EventEnricher,
    detect_column_departures,
    detect_column_formations,
    detect_fullscreen_switch,
    detect_monitor_switch,
    detect_window_opened,
    make_column_fullscreen_correlator,
)
from veniri.rules.filter import NewProcessMatcher
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    VnrColumnStackFormed,
    VnrWindowChangedMonitor,
    VnrWindowExpelledFromColumnStack,
    VnrWindowExpelledToFullscreen,
    VnrWindowFocused,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _workspace(ws_id: int = 1, output_name: str = "DP-1"):
    ws = MagicMock()
    ws.id = ws_id
    ws.output_name = output_name
    return ws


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
# Timing: state is populated before VnrWindowOpened fires
# ===========================================================================

class TestNewProcessTimingOnVnrWindowOpened:
    """Verify that new-process can be evaluated on VnrWindowOpened.

    The pipeline ordering guarantee: state.update_windows() runs (state pipeline,
    subscribed first) before detect_window_opened() runs (enrichment pipeline,
    subscribed second). By the time VnrWindowOpened is emitted, the window is
    already in state.windows.
    """

    M = NewProcessMatcher()

    def _make_event(self, window_id: int = 1, pid: int = 1):
        from conftest import make_window_opened_event
        return make_window_opened_event(window_id=window_id)

    def test_new_process_true_on_vnr_window_opened_when_no_other_pid(self):
        """Single window → new-process=true should match on VnrWindowOpened."""
        state = StateTracker()
        woc = self._make_event(window_id=1)

        # Simulate state pipeline running first
        state.update_windows(woc)

        # Simulate enrichment pipeline producing VnrWindowOpened
        vnr_event = detect_window_opened(state, woc)
        assert vnr_event is not None

        assert self.M.check("new-process", True, vnr_event, state) is True

    def test_new_process_false_on_vnr_window_opened_when_pid_reused(self):
        """Another window with same PID → new-process=false should match on VnrWindowOpened."""
        state = StateTracker()
        other = make_window(window_id=2, pid=1)
        state.windows[other.id] = other

        woc = self._make_event(window_id=1)
        state.update_windows(woc)

        vnr_event = detect_window_opened(state, woc)
        assert vnr_event is not None

        assert self.M.check("new-process", False, vnr_event, state) is True
        assert self.M.check("new-process", True, vnr_event, state) is False


# ===========================================================================
# detect_monitor_switch
# ===========================================================================

class TestDetectMonitorSwitch:
    def test_returns_none_when_no_workspace(self):
        """Window has no workspace registered — cannot determine output."""
        state = StateTracker()
        win = make_window(workspace_id=None)
        state.init_window(win)
        event = _window_opened_or_changed(win)

        assert detect_monitor_switch(state, event) is None

    def test_returns_none_for_first_event_unknown_output(self):
        """First event for a window — old output_name is None, no switch detected."""
        state = StateTracker()
        state.workspaces[1] = _workspace(1, "DP-1")
        win = make_window()
        state.init_window(win)
        event = _window_opened_or_changed(win)

        result = detect_monitor_switch(state, event)
        assert result is None
        # But the state should now be tracked
        assert state.get_window_state(win.id).output_name == "DP-1"

    def test_returns_none_when_output_unchanged(self):
        state = StateTracker()
        state.workspaces[1] = _workspace(1, "DP-1")
        win = make_window()
        state.init_window(win)
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        assert detect_monitor_switch(state, event) is None

    def test_detects_output_change(self):
        state = StateTracker()
        state.workspaces[1] = _workspace(1, "DP-2")
        win = make_window()
        state.init_window(win)
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        result = detect_monitor_switch(state, event)
        assert isinstance(result, VnrWindowChangedMonitor)
        assert result.window.id == win.id
        assert result.old_output == "DP-1"
        assert result.new_output == "DP-2"

    def test_updates_state_after_detection(self):
        state = StateTracker()
        state.workspaces[1] = _workspace(1, "DP-2")
        win = make_window()
        state.init_window(win)
        state.update_window_output(win.id, "DP-1")
        event = _window_opened_or_changed(win)

        detect_monitor_switch(state, event)
        assert state.get_window_state(win.id).output_name == "DP-2"

    def test_updates_state_even_without_switch(self):
        state = StateTracker()
        state.workspaces[1] = _workspace(1, "DP-1")
        win = make_window()
        state.init_window(win)
        event = _window_opened_or_changed(win)

        detect_monitor_switch(state, event)
        assert state.get_window_state(win.id).output_name == "DP-1"


# ===========================================================================
# detect_fullscreen_switch
# ===========================================================================

class TestDetectFullscreenSwitch:
    def test_returns_none_without_active_window(self):
        state = StateTracker()
        state.active_window = None
        state.active_output_name = "DP-1"
        state.outputs = [_output()]
        state.init_window(make_window(window_id=1))
        event = _layout_changed(1, (1920, 1080))

        assert detect_fullscreen_switch(state, event) == []

    def test_returns_none_without_active_output(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = None
        state.init_window(win)
        event = _layout_changed(win.id, (1920, 1080))

        assert detect_fullscreen_switch(state, event) == []

    def test_returns_none_without_logical_output(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        output = MagicMock()
        output.name = "DP-1"
        output.logical = None
        state.active_output_name = "DP-1"
        state.outputs = [output]
        state.init_window(win)
        event = _layout_changed(win.id, (1920, 1080))

        assert detect_fullscreen_switch(state, event) == []

    def test_detects_fullscreen_opened(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        event = _layout_changed(win.id, (1920, 1080))

        [result] = detect_fullscreen_switch(state, event)
        assert isinstance(result, VnrWindowFullscreenOpened)
        assert result.window is win
        assert result.output == "DP-1"

    def test_marks_state_as_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        event = _layout_changed(win.id, (1920, 1080))

        detect_fullscreen_switch(state, event)
        assert state.get_window_state(win.id).is_fullscreen is True

    def test_detects_fullscreen_closed(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        state.update_window_fullscreen(win.id, is_fullscreen=True)
        # Window now smaller than output
        event = _layout_changed(win.id, (800, 600))

        [result] = detect_fullscreen_switch(state, event)
        assert isinstance(result, VnrWindowFullscreenClosed)
        assert result.window is win
        assert result.output == "DP-1"

    def test_marks_state_as_not_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        state.update_window_fullscreen(win.id, is_fullscreen=True)
        event = _layout_changed(win.id, (800, 600))

        detect_fullscreen_switch(state, event)
        assert state.get_window_state(win.id).is_fullscreen is False

    def test_returns_none_when_not_fullscreen_and_size_differs(self):
        """Window is not fullscreen and size doesn't match output — no event."""
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        event = _layout_changed(win.id, (800, 600))

        assert detect_fullscreen_switch(state, event) == []

    def test_returns_none_when_layout_not_for_active_window(self):
        """Layout change is for a different window."""
        win = make_window(window_id=1)
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        event = _layout_changed(99, (1920, 1080))

        assert detect_fullscreen_switch(state, event) == []

    def test_no_event_on_empty_changes_when_not_fullscreen(self):
        win = make_window()
        state = StateTracker()
        state.active_window = win
        state.active_output_name = "DP-1"
        state.outputs = [_output("DP-1", 1920, 1080)]
        state.init_window(win)
        event = _layout_changed_empty()

        assert detect_fullscreen_switch(state, event) == []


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


def _process_layout_event(state, event):
    """Call both detection functions in pipeline order (departures update positions first)."""
    departures = detect_column_departures(state, event)
    formation = detect_column_formations(state, event)
    return departures, formation


class TestDetectColumnFormations:
    def test_returns_none_for_single_window_in_column(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        event = _layout_with_positions([(1, (3, 1))])

        _, formation = _process_layout_event(state, event)
        assert formation is None
        assert state.get_window_state(1).is_in_column_stack is False

    def test_detects_stack_when_second_window_joins(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (3, 1))

        event = _layout_with_positions([(2, (3, 2))])
        _, formation = _process_layout_event(state, event)

        assert isinstance(formation, VnrColumnStackFormed)
        assert formation.column_index == 3
        assert len(formation.windows) == 2
        assert state.get_window_state(1).is_in_column_stack is True
        assert state.get_window_state(2).is_in_column_stack is True

    def test_detects_stack_when_both_windows_arrive_at_once(self):
        """WindowLayoutsChanged contains both windows in one event (e.g. new window opens)."""
        state = StateTracker()
        state.init_window(make_window(window_id=33, workspace_id=2))
        state.init_window(make_window(window_id=34, workspace_id=2))

        event = _layout_with_positions([(33, (5, 1)), (34, (5, 2))])
        _, formation = _process_layout_event(state, event)

        assert isinstance(formation, VnrColumnStackFormed)
        assert formation.column_index == 5
        assert len(formation.windows) == 2

    def test_no_refire_when_column_already_stacked(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (3, 1))
        state.set_scrolling_position(2, (3, 2))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        event = _layout_with_positions([(2, (3, 2))])
        departure, formation = _process_layout_event(state, event)
        assert departure is None
        assert formation is None

    def test_no_refire_when_stack_moves_to_different_column(self):
        """Stack [24, 20] moves from column 5 to column 6 — no new event."""
        state = StateTracker()
        state.init_window(make_window(window_id=24))
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=39))
        state.set_scrolling_position(24, (5, 1))
        state.set_scrolling_position(20, (5, 2))
        state.set_scrolling_position(39, (6, 1))
        state.get_window_state(24).is_in_column_stack = True
        state.get_window_state(20).is_in_column_stack = True

        event = _layout_with_positions([
            (39, (5, 1)), (24, (6, 1)), (20, (6, 2)),
        ])
        departure, formation = _process_layout_event(state, event)
        assert departure is None
        assert formation is None
        assert state.get_window_state(39).is_in_column_stack is False
        assert state.get_window_state(24).is_in_column_stack is True
        assert state.get_window_state(20).is_in_column_stack is True

    def test_no_refire_while_stack_scrolls_past_windows(self):
        """Stack moves from col 5 → 6 → 7 — no new events each step."""
        state = StateTracker()
        state.init_window(make_window(window_id=24))
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=37))
        state.init_window(make_window(window_id=38))
        state.set_scrolling_position(24, (5, 1))
        state.set_scrolling_position(20, (5, 2))
        state.set_scrolling_position(37, (6, 1))
        state.set_scrolling_position(38, (7, 1))
        state.get_window_state(24).is_in_column_stack = True
        state.get_window_state(20).is_in_column_stack = True

        event = _layout_with_positions([
            (37, (5, 1)), (24, (6, 1)), (20, (6, 2)),
        ])
        _, formation = _process_layout_event(state, event)
        assert formation is None

        event = _layout_with_positions([
            (38, (6, 1)), (24, (7, 1)), (20, (7, 2)),
        ])
        _, formation = _process_layout_event(state, event)
        assert formation is None

    def test_returns_none_for_windows_in_different_columns(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (2, 1))

        event = _layout_with_positions([(2, (3, 1))])
        _, formation = _process_layout_event(state, event)
        assert formation is None

    def test_same_column_index_different_workspaces_not_grouped(self):
        """Windows on different workspaces with the same col_x are separate columns."""
        state = StateTracker()
        state.init_window(make_window(window_id=1, workspace_id=2))
        state.init_window(make_window(window_id=2, workspace_id=3))
        state.set_scrolling_position(1, (5, 1))

        event = _layout_with_positions([(2, (5, 1))])
        _, formation = _process_layout_event(state, event)
        assert formation is None

    def test_detects_stack_despite_other_workspace_at_same_column(self):
        """A column stack on workspace 2 is detected even when workspace 3 also uses col_x=5."""
        state = StateTracker()
        state.init_window(make_window(window_id=10, workspace_id=3))
        state.init_window(make_window(window_id=33, workspace_id=2))
        state.init_window(make_window(window_id=34, workspace_id=2))
        state.set_scrolling_position(10, (5, 1))
        state.set_scrolling_position(33, (5, 1))

        event = _layout_with_positions([(34, (5, 2))])
        _, formation = _process_layout_event(state, event)

        assert isinstance(formation, VnrColumnStackFormed)
        assert formation.column_index == 5
        assert len(formation.windows) == 2
        assert all(w.workspace_id == 2 for w in formation.windows)

    def test_windows_in_result_sorted_by_row(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(2, (3, 1))

        event = _layout_with_positions([(1, (3, 2))])
        _, formation = _process_layout_event(state, event)

        assert isinstance(formation, VnrColumnStackFormed)
        assert formation.windows[0].id == 2
        assert formation.windows[1].id == 1

    def test_updates_positions_even_when_no_stack_formed(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        event = _layout_with_positions([(1, (5, 1))])

        _process_layout_event(state, event)
        assert state._window_scrolling_positions[1] == (5, 1)

    def test_redetects_after_stack_dissolved_and_reformed(self):
        """Stack dissolves (with departure), then reforms — should fire again."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))

        # Form stack
        event = _layout_with_positions([(1, (3, 1)), (2, (3, 2))])
        _, formation = _process_layout_event(state, event)
        assert isinstance(formation, VnrColumnStackFormed)

        # Dissolve: window 2 moves to its own column
        event = _layout_with_positions([(2, (4, 1))])
        _process_layout_event(state, event)
        assert state.get_window_state(1).is_in_column_stack is False
        assert state.get_window_state(2).is_in_column_stack is False

        # Reform: window 2 joins back
        event = _layout_with_positions([(2, (3, 2))])
        _, formation = _process_layout_event(state, event)
        assert isinstance(formation, VnrColumnStackFormed)


class TestDetectColumnDepartures:
    def test_emits_departure_when_window_leaves_tiling_layout(self):
        """Window goes fullscreen: pos becomes None, departure event emitted, remaining window unmarked."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (3, 1))
        state.set_scrolling_position(2, (3, 2))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        event = _layout_with_positions([(1, None)])
        departure = detect_column_departures(state, event)

        assert departure is not None
        assert departure.window.id == 1
        assert [w.id for w in departure.former_neighbors] == [2]
        assert 1 not in state._window_scrolling_positions
        assert state.get_window_state(1).is_in_column_stack is False
        assert state.get_window_state(1).previous_column_members == [2]
        # Window 2 is now alone — should be unmarked
        assert state.get_window_state(2).is_in_column_stack is False

    def test_emits_departure_when_window_moves_to_different_column(self):
        """Window moves from stacked column to a new column."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (3, 1))
        state.set_scrolling_position(2, (3, 2))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        event = _layout_with_positions([(2, (4, 1))])
        departure = detect_column_departures(state, event)

        assert departure is not None
        assert departure.window.id == 2
        assert [w.id for w in departure.former_neighbors] == [1]
        assert state.get_window_state(2).previous_column_members == [1]

    def test_no_departure_for_unstacked_window(self):
        """A window not in a column stack should not emit departure when moving."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.set_scrolling_position(1, (3, 1))

        event = _layout_with_positions([(1, (4, 1))])
        assert detect_column_departures(state, event) is None

    def test_no_departure_when_stack_moves_together(self):
        """Stack moves from col 5 to col 6 — not a departure."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (5, 1))
        state.set_scrolling_position(2, (5, 2))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        event = _layout_with_positions([(1, (6, 1)), (2, (6, 2))])
        assert detect_column_departures(state, event) is None

    def test_departure_from_three_window_stack(self):
        """One window leaves a 3-window stack: departure for leaver, stack of 2 remains."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.init_window(make_window(window_id=3))
        state.set_scrolling_position(1, (5, 1))
        state.set_scrolling_position(2, (5, 2))
        state.set_scrolling_position(3, (5, 3))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True
        state.get_window_state(3).is_in_column_stack = True

        event = _layout_with_positions([(3, (6, 1))])
        departure = detect_column_departures(state, event)

        assert departure is not None
        assert departure.window.id == 3
        assert sorted(w.id for w in departure.former_neighbors) == [1, 2]
        assert state.get_window_state(3).previous_column_members == [1, 2]
        # Remaining 2 still form a stack
        assert state.get_window_state(1).is_in_column_stack is True
        assert state.get_window_state(2).is_in_column_stack is True

    def test_previous_column_members_set_on_departure(self):
        """Previous column members should be stored in state on departure."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.set_scrolling_position(1, (3, 1))
        state.set_scrolling_position(2, (3, 2))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True

        event = _layout_with_positions([(1, None)])
        detect_column_departures(state, event)
        assert state.get_window_state(1).previous_column_members == [2]
        assert state.get_window_state(1).previous_column_position == 0

    def test_previous_column_position_reflects_row_order(self):
        """Window at row 2 in a 3-window stack should get position 1 (middle)."""
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.init_window(make_window(window_id=2))
        state.init_window(make_window(window_id=3))
        state.set_scrolling_position(1, (5, 1))
        state.set_scrolling_position(2, (5, 2))
        state.set_scrolling_position(3, (5, 3))
        state.get_window_state(1).is_in_column_stack = True
        state.get_window_state(2).is_in_column_stack = True
        state.get_window_state(3).is_in_column_stack = True

        event = _layout_with_positions([(2, None)])
        detect_column_departures(state, event)
        assert state.get_window_state(2).previous_column_position == 1


# ===========================================================================
# RestoreToColumn action
# ===========================================================================

class TestCorrelateColumnFullscreen:
    def _departure(self, window_id=1):
        return VnrWindowExpelledFromColumnStack(
            window=make_window(window_id=window_id),
            former_neighbors=[make_window(window_id=20)],
            output="DP-1",
        )

    def _fullscreen(self, window_id=1):
        return VnrWindowFullscreenOpened(
            window=make_window(window_id=window_id),
            output="DP-1",
        )

    def test_emits_when_departure_then_fullscreen_same_window(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.get_window_state(1).previous_column_position = 0
        correlator = make_column_fullscreen_correlator(state)

        pending = correlator(None, self._departure())
        assert isinstance(pending, tuple)
        assert isinstance(pending[0], VnrWindowExpelledFromColumnStack)

        result = correlator(pending, self._fullscreen())
        assert isinstance(result, VnrWindowExpelledToFullscreen)
        assert result.window.id == 1
        assert result.column_position == 0

    def test_returns_none_when_fullscreen_for_different_window(self):
        state = StateTracker()
        correlator = make_column_fullscreen_correlator(state)

        pending = correlator(None, self._departure(window_id=1))
        result = correlator(pending, self._fullscreen(window_id=99))
        assert result is None

    def test_returns_none_when_fullscreen_without_prior_departure(self):
        state = StateTracker()
        correlator = make_column_fullscreen_correlator(state)

        result = correlator(None, self._fullscreen())
        assert result is None

    def test_uses_position_from_state(self):
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.get_window_state(1).previous_column_position = 2
        correlator = make_column_fullscreen_correlator(state)

        pending = correlator(None, self._departure())
        result = correlator(pending, self._fullscreen())
        assert isinstance(result, VnrWindowExpelledToFullscreen)
        assert result.column_position == 2

    @patch("veniri.eventstream.event_enricher.time")
    def test_returns_none_when_fullscreen_arrives_too_late(self, mock_time):
        """Fullscreen event after max_delay should not correlate."""
        mock_time.monotonic.side_effect = [100.0, 101.0]  # 1s apart > 0.5s default
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.get_window_state(1).previous_column_position = 0
        correlator = make_column_fullscreen_correlator(state)

        pending = correlator(None, self._departure())
        result = correlator(pending, self._fullscreen())
        assert result is None

    @patch("veniri.eventstream.event_enricher.time")
    def test_correlates_within_time_limit(self, mock_time):
        """Fullscreen event within max_delay should correlate."""
        mock_time.monotonic.side_effect = [100.0, 100.3]  # 0.3s apart < 0.5s default
        state = StateTracker()
        state.init_window(make_window(window_id=1))
        state.get_window_state(1).previous_column_position = 0
        correlator = make_column_fullscreen_correlator(state)

        pending = correlator(None, self._departure())
        result = correlator(pending, self._fullscreen())
        assert isinstance(result, VnrWindowExpelledToFullscreen)


class TestRestoreToColumn:
    def test_restores_to_bottom_position(self):
        """Window was at position 2 (bottom) in a 3-window stack — no move-up needed."""
        from unittest.mock import MagicMock

        from veniri.rules.actions import RestoreToColumn

        action = RestoreToColumn()
        win = make_window(window_id=10)
        state = StateTracker()
        state.active_window = win
        state.init_window(win)
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=30))
        state.get_window_state(10).previous_column_members = [20, 30]
        state.get_window_state(10).previous_column_position = 2
        niri = MagicMock()

        event = VnrWindowFullscreenClosed(window=win, output="DP-1")
        action.execute(event, niri, state)

        niri.action.assert_called_once_with("consume-or-expel-window-left", id=10)
        assert state.get_window_state(10).previous_column_members is None
        assert state.get_window_state(10).previous_column_position is None

    def test_restores_to_top_position(self):
        """Window was at position 0 (top) in a 3-window stack — moves up twice."""
        from unittest.mock import MagicMock, call

        from veniri.rules.actions import RestoreToColumn

        action = RestoreToColumn()
        win = make_window(window_id=10)
        state = StateTracker()
        state.active_window = win
        state.init_window(win)
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=30))
        state.get_window_state(10).previous_column_members = [20, 30]
        state.get_window_state(10).previous_column_position = 0
        niri = MagicMock()

        event = VnrWindowFullscreenClosed(window=win, output="DP-1")
        action.execute(event, niri, state)

        assert niri.action.call_args_list == [
            call("consume-or-expel-window-left", id=10),
            call("move-window-up"),
            call("move-window-up"),
        ]

    def test_restores_to_middle_position(self):
        """Window was at position 1 (middle) in a 3-window stack — moves up once."""
        from unittest.mock import MagicMock, call

        from veniri.rules.actions import RestoreToColumn

        action = RestoreToColumn()
        win = make_window(window_id=10)
        state = StateTracker()
        state.active_window = win
        state.init_window(win)
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=30))
        state.get_window_state(10).previous_column_members = [20, 30]
        state.get_window_state(10).previous_column_position = 1
        niri = MagicMock()

        event = VnrWindowFullscreenClosed(window=win, output="DP-1")
        action.execute(event, niri, state)

        assert niri.action.call_args_list == [
            call("consume-or-expel-window-left", id=10),
            call("move-window-up"),
        ]

    def test_skips_when_window_not_active(self):
        from unittest.mock import MagicMock

        from veniri.rules.actions import RestoreToColumn

        action = RestoreToColumn()
        win = make_window(window_id=10)
        other_win = make_window(window_id=99)
        state = StateTracker()
        state.active_window = other_win  # different window is active
        state.init_window(win)
        state.init_window(make_window(window_id=20))
        state.init_window(make_window(window_id=30))
        state.get_window_state(10).previous_column_members = [20, 30]
        niri = MagicMock()

        event = VnrWindowFullscreenClosed(window=win, output="DP-1")
        action.execute(event, niri, state)

        niri.action.assert_not_called()
        # previous_column_members NOT cleared — might still be useful
        assert state.get_window_state(10).previous_column_members == [20, 30]

    def test_skips_when_no_previous_members(self):
        from unittest.mock import MagicMock

        from veniri.rules.actions import RestoreToColumn

        action = RestoreToColumn()
        win = make_window(window_id=10)
        state = StateTracker()
        state.active_window = win
        state.init_window(win)
        niri = MagicMock()

        event = VnrWindowFullscreenClosed(window=win, output="DP-1")
        action.execute(event, niri, state)

        niri.action.assert_not_called()


# ---------------------------------------------------------------------------
# VnrWindowFocused.previous_window populated by _on_focus_changed
# ---------------------------------------------------------------------------

class TestFocusChangedPreviousWindow:
    """_on_focus_changed must include the previously focused window in VnrWindowFocused."""

    def _make_enricher(self, state, niri):
        from reactivex import Subject
        events = Subject()
        return EventEnricher(niri=niri, events=events, state=state), events

    def _make_niri_mock(self, focused_window, output_name="DP-1"):
        niri = MagicMock()
        niri.get_focused_window.return_value = focused_window
        output = MagicMock()
        output.name = output_name
        niri.get_focused_output.return_value = output
        return niri

    def _fire_focus_changed(self, events, window_id):
        from niripy.events import WindowFocusChanged
        events.on_next(WindowFocusChanged(id=window_id))

    def test_previous_window_is_set_when_window_was_focused_before(self):
        old_win = make_window(window_id=1, app_id="old-app")
        new_win = make_window(window_id=2, app_id="new-app")

        state = StateTracker()
        state.active_window = old_win
        state.init_window(old_win)
        state.init_window(new_win)

        niri = self._make_niri_mock(new_win)
        enricher, events = self._make_enricher(state, niri)

        emitted: list[VnrWindowFocused] = []
        events.subscribe(lambda e: emitted.append(e) if isinstance(e, VnrWindowFocused) else None)

        self._fire_focus_changed(events, window_id=new_win.id)
        enricher.dispose()

        assert len(emitted) == 1
        assert emitted[0].window.id == new_win.id
        assert emitted[0].previous_window is not None
        assert emitted[0].previous_window.id == old_win.id

    def test_previous_window_is_none_when_no_window_was_focused(self):
        new_win = make_window(window_id=2, app_id="new-app")

        state = StateTracker()
        state.active_window = None
        state.init_window(new_win)

        niri = self._make_niri_mock(new_win)
        enricher, events = self._make_enricher(state, niri)

        emitted: list[VnrWindowFocused] = []
        events.subscribe(lambda e: emitted.append(e) if isinstance(e, VnrWindowFocused) else None)

        self._fire_focus_changed(events, window_id=new_win.id)
        enricher.dispose()

        assert len(emitted) == 1
        assert emitted[0].previous_window is None
