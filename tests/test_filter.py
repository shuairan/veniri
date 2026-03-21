"""Tests for veniri.rules.filter — ParamMatcher, FilterDirective, FilterSet, evaluate_filter."""

from typing import Optional

import pytest
from pydantic import BaseModel

from veniri.rules.filter import (
    FilterDirective,
    FilterSet,
    ParamMatcher,
    _is_string_annotation,
    evaluate_filter,
)
from veniri.state_tracker import StateTracker
from veniri.veniri_events import VnrWindowChangedMonitor


# ---------------------------------------------------------------------------
# Helper models  (stand-ins for real niripy events in unit tests)
# ---------------------------------------------------------------------------

class FlatEvent(BaseModel):
    title: str
    count: int
    output: str | None = None


class WindowModel(BaseModel):
    title: str
    app_id: str


class EventWithWindow(BaseModel):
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
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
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
        M.validate_param("new_output", VnrWindowChangedMonitor)  # no error

    def test_hyphenated_field(self):
        M.validate_param("new-output", VnrWindowChangedMonitor)  # no error

    def test_invalid_field_raises(self):
        with pytest.raises(ValueError, match="has no field"):
            M.validate_param("nonexistent", VnrWindowChangedMonitor)

    def test_nested_window_field(self):
        # EventWithWindow has a 'window' field with 'title' on the nested model
        M.validate_param("title", EventWithWindow)  # no error

    def test_nested_invalid_field_raises(self):
        with pytest.raises(ValueError, match="has no field"):
            M.validate_param("nonexistent", EventWithWindow)


# ---------------------------------------------------------------------------
# evaluate_filter
# ---------------------------------------------------------------------------

class TestEvaluateFilter:
    def test_empty_filter_set_accepts(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B")
        assert evaluate_filter(event, FilterSet(), STATE) is True

    def test_single_match_passes(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_single_match_fails(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-1")
        fs = FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_multiple_matches_or_combined(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-1")
        fs = FilterSet(matches=[
            FilterDirective(params={"new_output": "DP-2"}),  # fails
            FilterDirective(params={"new_output": "DP-1"}),  # passes
        ])
        assert evaluate_filter(event, fs, STATE) is True

    def test_match_params_and_combined(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"old_output": "A", "new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_match_params_and_combined_partial_fail(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-2")
        fs = FilterSet(matches=[FilterDirective(params={"old_output": "A", "new_output": "DP-2"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_exclude_rejects(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-1")
        fs = FilterSet(excludes=[FilterDirective(params={"new_output": "DP-1"})])
        assert evaluate_filter(event, fs, STATE) is False

    def test_exclude_does_not_reject_non_matching(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        fs = FilterSet(excludes=[FilterDirective(params={"new_output": "DP-1"})])
        assert evaluate_filter(event, fs, STATE) is True

    def test_exclude_takes_priority_over_match(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-1")
        fs = FilterSet(
            matches=[FilterDirective(params={"old_output": "A"})],
            excludes=[FilterDirective(params={"new_output": "DP-1"})],
        )
        assert evaluate_filter(event, fs, STATE) is False

    def test_empty_params_match_everything(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B")
        fs = FilterSet(matches=[FilterDirective(params={})])
        assert evaluate_filter(event, fs, STATE) is True
