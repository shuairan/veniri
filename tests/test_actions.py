from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from conftest import make_window
from veniri.config.output_config import OutputsConfig
from veniri.rules.actions import ApplyDefaultColumnWidthAction, NiriCmd, SpawnSh
from veniri.veniri_events import VeniriEvent, VnrWindowChangedMonitor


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
        niri.action.assert_called_once_with("set-column-width", change={"SetProportion": 70.0})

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
        assert NiriCmd._get_attr(event, "old_output") == "A"

    def test_field_in_nested_model(self):
        class Inner(BaseModel):
            title: str

        class Outer(BaseModel):
            window: Inner

        assert NiriCmd._get_attr(Outer(window=Inner(title="Firefox")), "title") == "Firefox"

    def test_nested_window_field(self):
        event = VnrWindowChangedMonitor(window=make_window(window_id=5), old_output="A", new_output="B")
        assert NiriCmd._get_attr(event, "id") == 5

    def test_missing_field_raises_attribute_error(self):
        with pytest.raises(AttributeError):
            NiriCmd._get_attr(VeniriEvent(), "nonexistent")


# ---------------------------------------------------------------------------
# SpawnSh
# ---------------------------------------------------------------------------

class TestSpawnSh:
    def test_runs_shell_command(self):
        action = SpawnSh(cmd="echo hello")
        with patch("veniri.rules.actions.subprocess.run") as mock_run:
            action.execute(VeniriEvent(), MagicMock())
        mock_run.assert_called_once_with(["/bin/sh", "-c", "echo hello"], check=False)

    def test_passes_extra_params_to_subprocess(self):
        action = SpawnSh(cmd="echo", params={"timeout": 5})
        with patch("veniri.rules.actions.subprocess.run") as mock_run:
            action.execute(VeniriEvent(), MagicMock())
        mock_run.assert_called_once_with(["/bin/sh", "-c", "echo"], check=False, timeout=5)

    def test_supported_events_includes_niri_and_veniri(self):
        from niripy.events import NiriEvent
        action = SpawnSh(cmd="x")
        supported = action.supported_events()
        assert NiriEvent in supported
        assert VeniriEvent in supported
