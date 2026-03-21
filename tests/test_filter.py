from typing import Optional

from pydantic import BaseModel

from veniri.rules.filter import ParamMatcher, _is_string_annotation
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
# ParamMatcher._match
# ---------------------------------------------------------------------------

class TestParamMatcherMatch:
    M = ParamMatcher(params={})  # params don't matter for _match

    def test_string_exact(self):
        assert self.M._match(FlatEvent(title="Firefox", count=1), "title", "Firefox") is True

    def test_string_regex(self):
        assert self.M._match(FlatEvent(title="Firefox — Google", count=1), "title", "Fire.*") is True

    def test_string_regex_no_match(self):
        assert self.M._match(FlatEvent(title="Chromium", count=1), "title", "^Firefox") is False

    def test_string_none_value(self):
        assert self.M._match(FlatEvent(title="x", count=1, output=None), "output", "anything") is False

    def test_int_equality(self):
        assert self.M._match(FlatEvent(title="x", count=42), "count", 42) is True

    def test_int_inequality(self):
        assert self.M._match(FlatEvent(title="x", count=42), "count", 99) is False

    def test_unknown_field_returns_false(self):
        assert self.M._match(FlatEvent(title="x", count=1), "nonexistent", "x") is False

    def test_hyphenated_key_maps_to_underscore(self):
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        assert self.M._match(event, "new-output", "DP-2") is True


# ---------------------------------------------------------------------------
# ParamMatcher.predicate
# ---------------------------------------------------------------------------

class TestParamMatcherPredicate:
    def test_match_on_flat_event(self):
        matcher = ParamMatcher(params={"new_output": "DP-2"})
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        assert matcher.predicate(event, STATE) is True

    def test_no_match_on_flat_event(self):
        matcher = ParamMatcher(params={"new_output": "DP-1"})
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        assert matcher.predicate(event, STATE) is False

    def test_multiple_params_all_must_match(self):
        matcher = ParamMatcher(params={"old_output": "A", "new_output": "DP-2"})
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        assert matcher.predicate(event, STATE) is True

    def test_multiple_params_partial_match_fails(self):
        matcher = ParamMatcher(params={"old_output": "X", "new_output": "DP-2"})
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="DP-2")
        assert matcher.predicate(event, STATE) is False

    def test_match_window_field_when_event_has_window(self):
        matcher = ParamMatcher(params={"title": "Firefox"})
        event = EventWithWindow(output="DP-1", window=WindowModel(title="Firefox", app_id="firefox"))
        assert matcher.predicate(event, STATE) is True

    def test_no_match_window_field(self):
        matcher = ParamMatcher(params={"title": "Chromium"})
        event = EventWithWindow(output="DP-1", window=WindowModel(title="Firefox", app_id="firefox"))
        assert matcher.predicate(event, STATE) is False

    def test_event_level_field_not_delegated_to_window(self):
        # "output" exists on EventWithWindow itself → matched against event, not window
        matcher = ParamMatcher(params={"output": "DP-1"})
        event = EventWithWindow(output="DP-1", window=WindowModel(title="x", app_id="x"))
        assert matcher.predicate(event, STATE) is True

    def test_regex_match_on_window_field(self):
        matcher = ParamMatcher(params={"title": "Fire.*"})
        event = EventWithWindow(output="DP-1", window=WindowModel(title="Firefox", app_id="firefox"))
        assert matcher.predicate(event, STATE) is True

    def test_empty_params_always_matches(self):
        matcher = ParamMatcher(params={})
        event = VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B")
        assert matcher.predicate(event, STATE) is True
