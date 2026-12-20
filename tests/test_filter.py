"""Tests for veniri.rules.filter — ParamMatcher, FilterDirective, FilterSet, evaluate_filter."""

from typing import Optional

import pytest
from conftest import make_monitor_event, make_window, make_window_opened_event
from niripy.events import WindowOpenedOrChanged
from pydantic import BaseModel

from veniri.rules.filter import (
    FilterDirective,
    FilterSet,
    NewProcessMatcher,
    NewWindowMatcher,
    ParamMatcher,
    PreviousWindowMatcher,
    _is_string_annotation,
    evaluate_filter,
)
from veniri.state_tracker import StateTracker, WindowState
from veniri.veniri_events import VeniriEvent, VnrWindowChangedMonitor, VnrWindowFocused, VnrWindowOpened


# ---------------------------------------------------------------------------
# Helper models  (stand-ins for real niripy events in unit tests)
# ---------------------------------------------------------------------------

class FlatEvent(VeniriEvent):
    title: str
    count: int
    output: str | None = None


class WindowModel(BaseModel):
    title: str
    app_id: str


class EventWithWindow(VeniriEvent):
    output: str
    window: WindowModel


STATE = StateTracker()
M = ParamMatcher()


# ---------------------------------------------------------------------------
# _is_string_annotation
# ---------------------------------------------------------------------------

class TestIsStringAnnotation:
    def test_str(self):
        assert _is_string_annotation(str) is True

    def test_str_or_none(self):
        assert _is_string_annotation(str | None) is True

    def test_optional_str(self):
        assert _is_string_annotation(Optional[str]) is True  # noqa: UP045

    def test_int(self):
        assert _is_string_annotation(int) is False

    def test_int_or_none(self):
        assert _is_string_annotation(int | None) is False

    def test_none_annotation(self):
        assert _is_string_annotation(None) is False


# ---------------------------------------------------------------------------
# ParamMatcher.check
# ---------------------------------------------------------------------------

class TestParamMatcherCheck:
    def test_string_exact(self):
        assert M.check("title", "Firefox", FlatEvent(title="Firefox", count=1), STATE) is True

    def test_string_regex(self):
        assert M.check("title", "Fire.*", FlatEvent(title="Firefox — Google", count=1), STATE) is True

    def test_string_regex_no_match(self):
        assert M.check("title", "^Firefox", FlatEvent(title="Chromium", count=1), STATE) is False

    def test_string_none_value(self):
        assert M.check("output", "anything", FlatEvent(title="x", count=1, output=None), STATE) is False

    def test_int_equality(self):
        assert M.check("count", 42, FlatEvent(title="x", count=42), STATE) is True

    def test_int_inequality(self):
        assert M.check("count", 99, FlatEvent(title="x", count=42), STATE) is False

    def test_unknown_field_returns_false(self):
        assert M.check("nonexistent", "x", FlatEvent(title="x", count=1), STATE) is False

    def test_hyphenated_key_maps_to_underscore(self):
        event = make_monitor_event(old_output="A", new_output="DP-2")
        assert M.check("new-output", "DP-2", event, STATE) is True

    def test_window_field_resolution(self):
        event = EventWithWindow(output="DP-1", window=WindowModel(title="Firefox", app_id="firefox"))
        assert M.check("title", "Firefox", event, STATE) is True

    def test_event_level_field_not_delegated_to_window(self):
        event = EventWithWindow(output="DP-1", window=WindowModel(title="x", app_id="x"))
        assert M.check("output", "DP-1", event, STATE) is True

    def test_regex_match_on_window_field(self):
        event = EventWithWindow(output="DP-1", window=WindowModel(title="Firefox", app_id="firefox"))
        assert M.check("title", "Fire.*", event, STATE) is True


# ---------------------------------------------------------------------------
# ParamMatcher.validate_param
# ---------------------------------------------------------------------------

class TestParamMatcherValidateParam:
    def test_valid_field(self):
        M.validate_param("new_output", "x", VnrWindowChangedMonitor)  # no error

    def test_hyphenated_field(self):
        M.validate_param("new-output", True, VnrWindowChangedMonitor)  # no error

    def test_invalid_field_raises(self):
        with pytest.raises(ValueError, match="has no field"):
            M.validate_param("nonexistent", "x", VnrWindowChangedMonitor)

    def test_nested_window_field(self):
        # EventWithWindow has a 'window' field with 'title' on the nested model
        M.validate_param("title", "x", EventWithWindow)  # no error

    def test_nested_invalid_field_raises(self):
        with pytest.raises(ValueError, match="has no field"):
            M.validate_param("nonexistent", "x", EventWithWindow)


# ---------------------------------------------------------------------------
# evaluate_filter
# ---------------------------------------------------------------------------

class TestEvaluateFilter:
    def test_empty_filter_set_accepts(self):
        event = make_monitor_event(old_output="A", new_output="B")
        assert evaluate_filter(event, FilterSet(), STATE) is True

    def test_single_match_passes(self):
        event = make_monitor_event(old_output="A", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_single_match_fails(self):
        event = make_monitor_event(old_output="A", new_output="DP-1")
        fs = FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_multiple_matches_or_combined(self):
        event = make_monitor_event(old_output="A", new_output="DP-1")
        fs = FilterSet(matches=[
            FilterDirective(params={"new_output": "DP-2"}),  # fails
            FilterDirective(params={"new_output": "DP-1"}),  # passes
        ])
        assert evaluate_filter(event, fs, STATE) is True

    def test_match_params_and_combined(self):
        event = make_monitor_event(old_output="A", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"old_output": "A", "new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_match_params_and_combined_partial_fail(self):
        event = make_monitor_event(old_output="X", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"old_output": "A", "new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_exclude_rejects(self):
        event = make_monitor_event(old_output="A", new_output="DP-1")
        fs = FilterSet(excludes=[FilterDirective(params={"new_output": "DP-1"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_exclude_does_not_reject_non_matching(self):
        event = make_monitor_event(old_output="A", new_output="DP-2")
        fs = FilterSet(excludes=[FilterDirective(params={"new_output": "DP-1"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_exclude_takes_priority_over_match(self):
        event = make_monitor_event(old_output="A", new_output="DP-1")
        fs = FilterSet(
            matches=[FilterDirective(params={"old_output": "A"})],
            excludes=[FilterDirective(params={"new_output": "DP-1"})],
        )
        assert evaluate_filter(event, fs, STATE) is False

    def test_empty_params_match_everything(self):
        event = make_monitor_event(old_output="A", new_output="B")
        fs = FilterSet(matches=[FilterDirective(params={})])
        assert evaluate_filter(event, fs, STATE) is True


# ---------------------------------------------------------------------------
# NewWindowMatcher
# ---------------------------------------------------------------------------

class TestNewWindowMatcher:
    M = NewWindowMatcher()

    def _state_with_new_window(self, window_id: int = 1) -> StateTracker:
        state = StateTracker()
        state._window_states[window_id] = WindowState(output_name="DP-1", is_fullscreen=False, is_new=True)
        return state

    def _state_with_existing_window(self, window_id: int = 1) -> StateTracker:
        state = StateTracker()
        state._window_states[window_id] = WindowState(output_name="DP-1", is_fullscreen=False, is_new=False)
        return state

    def test_new_window_matches_true(self):
        event = make_window_opened_event(window_id=1)
        state = self._state_with_new_window(window_id=1)
        assert self.M.check("new-window", True, event, state) is True

    def test_new_window_does_not_match_false(self):
        event = make_window_opened_event(window_id=1)
        state = self._state_with_new_window(window_id=1)
        assert self.M.check("new-window", False, event, state) is False

    def test_existing_window_matches_false(self):
        event = make_window_opened_event(window_id=1)
        state = self._state_with_existing_window(window_id=1)
        assert self.M.check("new-window", False, event, state) is True

    def test_existing_window_does_not_match_true(self):
        event = make_window_opened_event(window_id=1)
        state = self._state_with_existing_window(window_id=1)
        assert self.M.check("new-window", True, event, state) is False

    def test_no_window_field_returns_false(self):
        event = FlatEvent(title="x", count=1)
        state = self._state_with_new_window()
        assert self.M.check("new-window", True, event, state) is False

    def test_validate_param_accepts_window_opened(self):
        self.M.validate_param("new-window", True, WindowOpenedOrChanged)  # no error

    def test_validate_param_rejects_event_without_window(self):
        with pytest.raises(ValueError, match="not supported"):
            self.M.validate_param("new-window", True, FlatEvent)


# ---------------------------------------------------------------------------
# NewProcessMatcher
# ---------------------------------------------------------------------------

class TestNewProcessMatcher:
    M = NewProcessMatcher()

    def _state_with_windows(self, *windows) -> StateTracker:
        state = StateTracker()
        for w in windows:
            state.windows[w.id] = w
        return state

    def test_new_process_true_when_no_other_window_shares_pid(self):
        """Only this window uses this PID — it's a fresh process."""
        event = make_window_opened_event(window_id=1)
        other = make_window(window_id=2, pid=99)
        state = self._state_with_windows(make_window(window_id=1), other)
        assert self.M.check("new-process", True, event, state) is True

    def test_new_process_true_when_only_own_window_in_state(self):
        """State only has this window — fresh process."""
        event = make_window_opened_event(window_id=1)
        state = self._state_with_windows(make_window(window_id=1))
        assert self.M.check("new-process", True, event, state) is True

    def test_new_process_false_when_another_window_shares_pid(self):
        """Another window with the same PID exists — process was already running."""
        event = make_window_opened_event(window_id=1)
        other = make_window(window_id=2, pid=1)
        state = self._state_with_windows(make_window(window_id=1), other)
        assert self.M.check("new-process", False, event, state) is True

    def test_new_process_true_returns_false_when_process_running(self):
        """new-process=true does not match when another window shares the PID."""
        event = make_window_opened_event(window_id=1)
        other = make_window(window_id=2, pid=1)
        state = self._state_with_windows(make_window(window_id=1), other)
        assert self.M.check("new-process", True, event, state) is False

    def test_pid_none_returns_false(self):
        """Windows without a PID never match."""
        event_window = make_window(window_id=1, pid=None)
        event = WindowOpenedOrChanged(window=event_window)
        other = make_window(window_id=2, pid=None)
        state = self._state_with_windows(event_window, other)
        assert self.M.check("new-process", True, event, state) is False

    def test_no_window_field_returns_false(self):
        """Events without a window attribute always return False."""
        event = FlatEvent(title="x", count=1)
        state = StateTracker()
        assert self.M.check("new-process", True, event, state) is False

    def test_validate_param_accepts_window_opened_or_changed(self):
        self.M.validate_param("new-process", True, WindowOpenedOrChanged)  # no error

    def test_validate_param_accepts_vnr_window_opened(self):
        self.M.validate_param("new-process", True, VnrWindowOpened)  # no error

    def test_validate_param_rejects_event_without_window(self):
        with pytest.raises(ValueError, match="only valid on"):
            self.M.validate_param("new-process", True, FlatEvent)

    def test_validate_param_rejects_window_event_not_on_allowlist(self):
        """Events with a window field that are not on the allowlist are also rejected."""
        from veniri.veniri_events import VnrWindowFocused
        with pytest.raises(ValueError, match="only valid on"):
            self.M.validate_param("new-process", True, VnrWindowFocused)


# ---------------------------------------------------------------------------
# PreviousWindowMatcher
# ---------------------------------------------------------------------------

class TestPreviousWindowMatcher:
    M = PreviousWindowMatcher()

    def _focused_event(self, prev_window):
        return VnrWindowFocused(window=make_window(window_id=99), output="DP-1", previous_window=prev_window)

    def test_previous_app_id_exact_match(self):
        prev = make_window(window_id=2, app_id="firefox")
        assert self.M.check("previous-app-id", "firefox", self._focused_event(prev), STATE) is True

    def test_previous_app_id_regex_match(self):
        prev = make_window(window_id=2, app_id="org.gnome.Nautilus")
        assert self.M.check("previous-app-id", "gnome", self._focused_event(prev), STATE) is True

    def test_previous_app_id_no_match(self):
        prev = make_window(window_id=2, app_id="chromium")
        assert self.M.check("previous-app-id", "^firefox$", self._focused_event(prev), STATE) is False

    def test_previous_title_regex(self):
        prev = make_window(window_id=2, title="YouTube — Mozilla Firefox")
        assert self.M.check("previous-title", "YouTube", self._focused_event(prev), STATE) is True

    def test_returns_false_when_previous_window_is_none(self):
        event = VnrWindowFocused(window=make_window(window_id=99), output="DP-1", previous_window=None)
        assert self.M.check("previous-app-id", "firefox", event, STATE) is False

    def test_previous_is_fullscreen_true(self):
        prev = make_window(window_id=2)
        state = StateTracker()
        state._window_states[2] = WindowState(output_name="DP-1", is_fullscreen=True)
        assert self.M.check("previous-is-fullscreen", True, self._focused_event(prev), state) is True

    def test_previous_is_fullscreen_false_when_not_fullscreen(self):
        prev = make_window(window_id=2)
        state = StateTracker()
        state._window_states[2] = WindowState(output_name="DP-1", is_fullscreen=False)
        assert self.M.check("previous-is-fullscreen", True, self._focused_event(prev), state) is False

    def test_previous_is_fullscreen_state_not_tracked_returns_false(self):
        prev = make_window(window_id=2)
        assert self.M.check("previous-is-fullscreen", True, self._focused_event(prev), STATE) is False

    def test_validate_param_accepts_vnr_window_focused(self):
        self.M.validate_param("previous-app-id", "x", VnrWindowFocused)  # no error

    def test_validate_param_rejects_event_without_previous_window(self):
        with pytest.raises(ValueError, match="previous_window"):
            self.M.validate_param("previous-app-id", "x", VnrWindowChangedMonitor)

    def test_validate_param_rejects_invalid_window_field(self):
        with pytest.raises(ValueError, match="has no field"):
            self.M.validate_param("previous-nonexistent-field", "x", VnrWindowFocused)


# ---------------------------------------------------------------------------
# WindowState.is_new via update_windows
# ---------------------------------------------------------------------------

class TestWindowStateIsNew:
    def test_new_window_is_new(self):
        state = StateTracker()
        event = make_window_opened_event(window_id=42)
        state.update_windows(event)
        assert state.get_window_state(42).is_new is True

    def test_existing_window_is_not_new(self):
        state = StateTracker()
        event = make_window_opened_event(window_id=42)
        state.update_windows(event)   # first: new
        state.update_windows(event)   # second: existing
        assert state.get_window_state(42).is_new is False
