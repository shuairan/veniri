"""Tests for the pure detection functions in event_enricher."""

from unittest.mock import MagicMock

from conftest import make_window

from veniri.eventstream.event_enricher import detect_fullscreen_switch, detect_monitor_switch
from veniri.state_tracker import StateTracker
from veniri.veniri_events import VnrWindowChangedMonitor, VnrWindowFullscreenClosed, VnrWindowFullscreenOpened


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
        assert result.window_id == win.id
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
