import kdl
import pytest

from veniri.config.config_loader import ConfigLoader
from veniri.config.kdl_transformer import transform_kdl_document
from veniri.config.output_config import OutputsConfig
from veniri.config.rule_config import (
    RuleConfig,
    SequenceRuleConfig,
    _resolve_action,
    _resolve_event_type,
    _resolve_filter,
)
from veniri.rules.actions import ApplyDefaultColumnWidthAction, SpawnSh
from veniri.rules.filter import ParamMatcher
from veniri.veniri_events import VnrWindowChangedMonitor, VnrWindowFullscreenOpened


# ===========================================================================
# KDL Transformer
# ===========================================================================

class TestTransformOutputs:
    def test_parses_outputs(self):
        doc = kdl.parse("""\
outputs {
    output "DP-1" {
        default-column-width { proportion 0.5; }
    }
    output "HDMI-1" {
        default-column-width { proportion 1.0; }
    }
}
""")
        result = transform_kdl_document(doc)
        assert result["outputs"] == {
            "DP-1": {"default_column_width": 0.5},
            "HDMI-1": {"default_column_width": 1.0},
        }

    def test_no_outputs_returns_none(self):
        doc = kdl.parse("rules {}\n")
        assert transform_kdl_document(doc)["outputs"] is None

    def test_missing_default_column_width_raises(self):
        doc = kdl.parse("""\
outputs {
    output "DP-1" {
    }
}
""")
        with pytest.raises(ValueError, match="missing 'default-column-width'"):
            transform_kdl_document(doc)

    def test_missing_proportion_raises(self):
        doc = kdl.parse("""\
outputs {
    output "DP-1" {
        default-column-width {
        }
    }
}
""")
        with pytest.raises(ValueError, match="missing 'proportion'"):
            transform_kdl_document(doc)


class TestTransformRules:
    def test_parses_simple_rule(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert len(rules) == 1
        assert rules[0]["event_type"] == "VnrWindowChangedMonitor"
        assert rules[0]["actions"] == [{"name": "apply-default-column-width", "args": [], "props": {}}]
        assert rules[0]["filters"] == []

    def test_parses_rule_with_filter(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send hi"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert rules[0]["filters"] == [{"name": "match", "props": {"output": "DP-1"}}]
        assert rules[0]["actions"][0]["name"] == "spawn-sh"
        assert rules[0]["actions"][0]["args"] == ["notify-send hi"]

    def test_no_rules_node_returns_empty(self):
        doc = kdl.parse("""\
outputs {
    output "X" {
        default-column-width { proportion 1.0; }
    }
}
""")
        assert transform_kdl_document(doc)["rules"] == []

    def test_multiple_rules(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
    on "VnrWindowFullscreenOpened" {
        spawn-sh "echo"
    }
}
""")
        assert len(transform_kdl_document(doc)["rules"]) == 2


class TestTransformSequences:
    def test_parses_sequence(self):
        doc = kdl.parse("""\
sequences {
    sequence within=5.0 allow-gaps=true {
        on "VnrWindowFullscreenOpened" {
            match app_id="vivaldi"
            spawn-sh "notify-send step1"
        }
        on "VnrWindowFullscreenClosed" {
            spawn-sh "notify-send step2"
        }
        spawn-sh "notify-send done"
    }
}
""")
        seqs = transform_kdl_document(doc)["sequences"]
        assert len(seqs) == 1
        seq = seqs[0]
        assert seq["within_seconds"] == 5.0
        assert seq["allow_gaps"] is True
        assert len(seq["steps"]) == 2
        assert seq["steps"][0]["event_type"] == "VnrWindowFullscreenOpened"
        assert seq["steps"][0]["filters"] == [{"name": "match", "props": {"app_id": "vivaldi"}}]

    def test_step_actions_separated_from_top_level(self):
        """Regression test: step-level and top-level actions must not be mixed."""
        doc = kdl.parse("""\
sequences {
    sequence within=1 {
        on "VnrWindowFullscreenOpened" {
            spawn-sh "step-action"
        }
        spawn-sh "final-action"
    }
}
""")
        seq = transform_kdl_document(doc)["sequences"][0]
        step_action_names = [a["args"][0] for a in seq["steps"][0]["actions"]]
        top_action_names = [a["args"][0] for a in seq["actions"]]
        assert step_action_names == ["step-action"]
        assert top_action_names == ["final-action"]

    def test_no_sequences_returns_empty(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
""")
        assert transform_kdl_document(doc)["sequences"] == []

    def test_default_within_and_allow_gaps(self):
        doc = kdl.parse("""\
sequences {
    sequence {
        on "VnrWindowFullscreenOpened" {
        }
        spawn-sh "x"
    }
}
""")
        seq = transform_kdl_document(doc)["sequences"][0]
        assert seq["within_seconds"] == 1.0
        assert seq["allow_gaps"] is False


# ===========================================================================
# Resolution helpers
# ===========================================================================

class TestResolveEventType:
    def test_known_event_name(self):
        assert _resolve_event_type("VnrWindowChangedMonitor") is VnrWindowChangedMonitor

    def test_unknown_event_raises(self):
        with pytest.raises(ValueError, match="Unknown event"):
            _resolve_event_type("NoSuchEvent")

    def test_already_resolved_type_passes_through(self):
        assert _resolve_event_type(VnrWindowChangedMonitor) is VnrWindowChangedMonitor


class TestResolveAction:
    def test_spawn_sh_from_dict(self):
        action = _resolve_action({"name": "spawn-sh", "args": ["echo hi"], "props": {}})
        assert isinstance(action, SpawnSh)
        assert action.cmd == "echo hi"

    def test_apply_default_column_width_with_context(self):
        config = OutputsConfig.model_validate({"DP-1": {"default_column_width": 0.5}})
        action = _resolve_action(
            {"name": "apply-default-column-width", "args": [], "props": {}},
            context={"outputs_config": config},
        )
        assert isinstance(action, ApplyDefaultColumnWidthAction)
        assert action.outputs_config is config

    def test_unknown_action_raises(self):
        with pytest.raises(ValueError, match="Unknown action"):
            _resolve_action({"name": "no-such-action", "args": [], "props": {}})

    def test_already_resolved_passes_through(self):
        original = SpawnSh(cmd="echo")
        assert _resolve_action(original) is original


class TestResolveFilter:
    def test_match_filter_from_dict(self):
        f = _resolve_filter({"name": "match", "props": {"output": "DP-1"}})
        assert isinstance(f, ParamMatcher)
        assert f.params == {"output": "DP-1"}

    def test_unknown_filter_raises(self):
        with pytest.raises(ValueError, match="Unknown filter"):
            _resolve_filter({"name": "no-such-filter", "props": {}})


# ===========================================================================
# Pydantic models with dict input (validators)
# ===========================================================================

class TestRuleConfigFromDict:
    def test_creates_rule_from_dict(self):
        rule = RuleConfig.model_validate({
            "event_type": "VnrWindowChangedMonitor",
            "actions": [{"name": "apply-default-column-width", "args": [], "props": {}}],
            "filters": [],
        })
        assert rule.event_type is VnrWindowChangedMonitor
        assert len(rule.actions) == 1
        assert isinstance(rule.actions[0], ApplyDefaultColumnWidthAction)

    def test_rejects_incompatible_action(self):
        # apply-default-column-width only supports VnrWindowChangedMonitor
        with pytest.raises(ValueError, match="does not support event"):
            RuleConfig.model_validate({
                "event_type": "VnrWindowFullscreenOpened",
                "actions": [{"name": "apply-default-column-width", "args": [], "props": {}}],
                "filters": [],
            })

    def test_with_filter(self):
        rule = RuleConfig.model_validate({
            "event_type": "VnrWindowFullscreenOpened",
            "actions": [{"name": "spawn-sh", "args": ["echo"], "props": {}}],
            "filters": [{"name": "match", "props": {"output": "DP-1"}}],
        })
        assert len(rule.filters) == 1
        assert isinstance(rule.filters[0], ParamMatcher)


class TestSequenceRuleConfigFromDict:
    def test_creates_sequence_from_dict(self):
        seq = SequenceRuleConfig.model_validate({
            "steps": [
                {
                    "event_type": "VnrWindowFullscreenOpened",
                    "actions": [{"name": "spawn-sh", "args": ["step1"], "props": {}}],
                    "filters": [],
                },
                {
                    "event_type": "VnrWindowFullscreenClosed",
                    "actions": [],
                    "filters": [],
                },
            ],
            "within_seconds": 5.0,
            "allow_gaps": True,
            "actions": [{"name": "spawn-sh", "args": ["done"], "props": {}}],
        })
        assert len(seq.steps) == 2
        assert seq.steps[0].event_type is VnrWindowFullscreenOpened
        assert seq.steps[0].actions[0].cmd == "step1"
        assert seq.actions[0].cmd == "done"
        assert seq.within_seconds == 5.0
        assert seq.allow_gaps is True


# ===========================================================================
# ConfigLoader  (integration: file → fully resolved config)
# ===========================================================================

class TestConfigLoader:
    def test_loads_full_config(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("""\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send hi"
    }
}
sequences {
    sequence within=5 allow-gaps=true {
        on "VnrWindowFullscreenOpened" {
            spawn-sh "notify-send step"
        }
        spawn-sh "notify-send done"
    }
}
outputs {
    output "DP-1" {
        default-column-width { proportion 0.5; }
    }
}
""")
        config = ConfigLoader(cfg)

        assert config.outputs_config is not None
        assert config.outputs_config["DP-1"].default_column_width == 0.5

        assert len(config.rules_config) == 2
        assert config.rules_config[0].event_type is VnrWindowChangedMonitor
        assert isinstance(config.rules_config[0].actions[0], ApplyDefaultColumnWidthAction)
        # outputs_config was injected into the action
        assert config.rules_config[0].actions[0].outputs_config is config.outputs_config
        assert isinstance(config.rules_config[1].filters[0], ParamMatcher)

        assert len(config.sequence_rules_config) == 1
        seq = config.sequence_rules_config[0]
        assert seq.within_seconds == 5.0
        assert seq.allow_gaps is True
        assert len(seq.steps) == 1
        assert seq.steps[0].event_type is VnrWindowFullscreenOpened
        assert len(seq.actions) == 1

    def test_no_outputs(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("""\
rules {
    on "VnrWindowFullscreenOpened" {
        spawn-sh "echo"
    }
}
""")
        config = ConfigLoader(cfg)
        assert config.outputs_config is None
        assert len(config.rules_config) == 1
        assert config.sequence_rules_config == []

    def test_empty_config(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("\n")
        config = ConfigLoader(cfg)
        assert config.outputs_config is None
        assert config.rules_config == []
        assert config.sequence_rules_config == []

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ConfigLoader(tmp_path / "nonexistent.kdl")

    def test_outputs_config_injected_into_action(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("""\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
outputs {
    output "DP-2" {
        default-column-width { proportion 0.7; }
    }
}
""")
        config = ConfigLoader(cfg)
        action = config.rules_config[0].actions[0]
        assert isinstance(action, ApplyDefaultColumnWidthAction)
        assert action.outputs_config is not None
        assert action.outputs_config["DP-2"].default_column_width == 0.7
