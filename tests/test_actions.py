from unittest.mock import MagicMock, patch

import pytest
from conftest import make_window
from pydantic import BaseModel

from veniri.config.output_config import OutputsConfig
from veniri.rules.actions import (
    ApplyDefaultColumnWidthAction,
    NiriCmd,
    SetWindowSize,
    SpawnSh,
    _get_attr,
    _parse_size_change,
)
from veniri.veniri_events import VeniriEvent, VnrWindowChangedMonitor, VnrWindowFocused


# ---------------------------------------------------------------------------
# ApplyDefaultColumnWidthAction
# ---------------------------------------------------------------------------

class TestApplyDefaultColumnWidthAction:
    def test_no_config_is_noop(self):
        action = ApplyDefaultColumnWidthAction()
        niri = MagicMock()
        action.execute(VnrWindowChangedMonitor(window=make_window(), old_output="DP-1", new_output="DP-2"), niri)
        niri.action.assert_not_called()

    def test_wrong_event_type_is_noop(self):
        config = OutputsConfig.model_validate({"DP-2": {"default_column_width": 0.5}})
        action = ApplyDefaultColumnWidthAction(outputs_config=config)
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_not_called()

    def test_unknown_output_is_noop(self):
        config = OutputsConfig.model_validate({"DP-1": {"default_column_width": 0.5}})
        action = ApplyDefaultColumnWidthAction(outputs_config=config)
        niri = MagicMock()
        action.execute(VnrWindowChangedMonitor(window=make_window(), old_output="DP-1", new_output="HDMI-1"), niri)
        niri.action.assert_not_called()

    def test_calls_set_column_width_with_correct_proportion(self):
        config = OutputsConfig.model_validate({"DP-2": {"default_column_width": 0.7}})
        action = ApplyDefaultColumnWidthAction(outputs_config=config)
        niri = MagicMock()
        action.execute(VnrWindowChangedMonitor(window=make_window(), old_output="DP-1", new_output="DP-2"), niri)
        niri.action.assert_called_once_with("set-window-width", id=1, change={"SetProportion": 70.0})

    def test_supported_events(self):
        assert ApplyDefaultColumnWidthAction().supported_events() == (VnrWindowChangedMonitor,)


# ---------------------------------------------------------------------------
# NiriCmd.resolve_params  (static — no instance needed)
# ---------------------------------------------------------------------------

class TestNiriCmdResolveParams:
    def test_empty_params(self):
        assert NiriCmd.resolve_params(VeniriEvent(), {}) == {}

    def test_literal_value_passed_through(self):
        result = NiriCmd.resolve_params(VeniriEvent(), {"workspace": "my-workspace"})
        assert result == {"workspace": "my-workspace"}

    def test_change_key_is_json_parsed(self):
        result = NiriCmd.resolve_params(VeniriEvent(), {"change": "{'SetProportion': 70}"})
        assert result == {"change": {"SetProportion": 70}}

    def test_template_resolves_event_field(self):
        event = VnrWindowChangedMonitor(window=make_window(window_id=42), old_output="A", new_output="B")
        result = NiriCmd.resolve_params(event, {"id": "{id}"})
        assert result == {"id": 42}

    def test_template_with_hyphenated_key(self):
        event = VnrWindowChangedMonitor(window=make_window(), old_output="A", new_output="DP-2")
        result = NiriCmd.resolve_params(event, {"out": "{new-output}"})
        assert result == {"out": "DP-2"}


# ---------------------------------------------------------------------------
# NiriCmd._get_attr  (static — no instance needed)
# ---------------------------------------------------------------------------

class TestNiriCmdGetAttr:
    def test_field_directly_on_event(self):
        event = VnrWindowChangedMonitor(window=make_window(), old_output="A", new_output="B")
        assert _get_attr(event, "old_output") == "A"

    def test_field_in_nested_model(self):
        class Inner(BaseModel):
            title: str

        class Outer(BaseModel):
            window: Inner

        assert _get_attr(Outer(window=Inner(title="Firefox")), "title") == "Firefox"

    def test_nested_window_field(self):
        event = VnrWindowChangedMonitor(window=make_window(window_id=5), old_output="A", new_output="B")
        assert _get_attr(event, "id") == 5

    def test_missing_field_raises_attribute_error(self):
        with pytest.raises(AttributeError):
            _get_attr(VeniriEvent(), "nonexistent")


# ---------------------------------------------------------------------------
# NiriCmd.execute
# ---------------------------------------------------------------------------

class TestNiriCmdExecute:
    def test_calls_niri_action_with_resolved_params(self):
        event = VnrWindowChangedMonitor(window=make_window(window_id=42), old_output="A", new_output="B")
        action = NiriCmd(cmd="focus-window", params={"id": "{id}"})
        niri = MagicMock()
        action.execute(event, niri)
        niri.action.assert_called_once_with("focus-window", id=42)

    def test_calls_niri_action_without_params(self):
        action = NiriCmd(cmd="focus-workspace-down")
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_called_once_with("focus-workspace-down")


# ---------------------------------------------------------------------------
# SpawnSh
# ---------------------------------------------------------------------------

class TestSpawnSh:
    def _run(self, action, event):
        with patch("veniri.rules.actions.subprocess.Popen") as mock_popen:
            action.execute(event, MagicMock())
        return mock_popen.call_args

    def test_runs_shell_command(self):
        call = self._run(SpawnSh(cmd="echo hello", cwd="/work"), VeniriEvent())
        assert call.args == (["/bin/sh", "-c", "echo hello"],)
        assert call.kwargs["cwd"] == "/work"

    def test_event_fields_are_environment_variables(self):
        event = VnrWindowFocused(
            window=make_window(window_id=5, title="$(id) ' \"", app_id="new"), output="DP-1",
            previous_window=make_window(window_id=4, app_id="old"),
        )
        env = self._run(SpawnSh(cmd="x"), event).kwargs["env"]
        assert env["VENIRI_ID"] == "5"
        assert env["VENIRI_TITLE"] == "$(id) ' \""
        assert env["VENIRI_OUTPUT"] == "DP-1"
        assert env["VENIRI_IS_FOCUSED"] == "false"
        assert env["VENIRI_PREVIOUS_APP_ID"] == "old"
        assert "PATH" in env

    def test_supported_events_includes_niri_and_veniri(self):
        from niripy.events import NiriEvent
        action = SpawnSh(cmd="x")
        supported = action.supported_events()
        assert NiriEvent in supported
        assert VeniriEvent in supported


# ---------------------------------------------------------------------------
# _parse_size_change
# ---------------------------------------------------------------------------

class TestParseSizeChange:
    def test_positive_int_is_set_fixed(self):
        assert _parse_size_change(500) == {"SetFixed": 500}

    def test_zero_is_set_fixed(self):
        assert _parse_size_change(0) == {"SetFixed": 0}

    def test_negative_int_is_adjust_fixed(self):
        assert _parse_size_change(-50) == {"AdjustFixed": -50}

    def test_string_plus_is_adjust_fixed(self):
        assert _parse_size_change("+50") == {"AdjustFixed": 50}

    def test_string_minus_is_adjust_fixed(self):
        assert _parse_size_change("-50") == {"AdjustFixed": -50}

    def test_plain_string_number_is_set_fixed(self):
        assert _parse_size_change("500") == {"SetFixed": 500}


# ---------------------------------------------------------------------------
# SetWindowSize
# ---------------------------------------------------------------------------

class TestSetWindowSize:
    def test_sets_both_width_and_height(self):
        action = SetWindowSize(width=500, height=600)
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        assert niri.action.call_count == 2
        niri.action.assert_any_call("set-window-width", change={"SetFixed": 500})
        niri.action.assert_any_call("set-window-height", change={"SetFixed": 600})

    def test_sets_only_width(self):
        action = SetWindowSize(width=500)
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_called_once_with("set-window-width", change={"SetFixed": 500})

    def test_sets_only_height(self):
        action = SetWindowSize(height=600)
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_called_once_with("set-window-height", change={"SetFixed": 600})

    def test_relative_values(self):
        action = SetWindowSize(width="+50", height=-100)
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_any_call("set-window-width", change={"AdjustFixed": 50})
        niri.action.assert_any_call("set-window-height", change={"AdjustFixed": -100})

    def test_noop_when_both_none(self):
        action = SetWindowSize()
        niri = MagicMock()
        action.execute(VeniriEvent(), niri)
        niri.action.assert_not_called()

    def test_targets_event_window(self):
        event = VnrWindowChangedMonitor(window=make_window(window_id=42), old_output="A", new_output="B")
        for action in (SetWindowSize(width=5), SetWindowSize(width=5, id="{id}")):
            niri = MagicMock()
            action.execute(event, niri)
            niri.action.assert_called_once_with("set-window-width", id=42, change={"SetFixed": 5})
