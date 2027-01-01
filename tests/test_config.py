"""Tests for config loading pipeline: KDL transformer, resolution helpers, Pydantic models."""

import re
from pathlib import Path

import kdl
import pytest

from veniri.config.config_loader import ConfigError, ConfigLoader
from veniri.config.kdl_transformer import transform_kdl_document
from veniri.config.output_config import OutputsConfig
from veniri.config.rule_config import (
    RuleConfig,
    SequenceRuleConfig,
    _resolve_action,
    _resolve_event_type,
)
from veniri.rules.actions import ApplyDefaultColumnWidthAction, SpawnSh
from veniri.rules.filter import FilterDirective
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
        assert rules[0]["matches"] == []
        assert rules[0]["excludes"] == []

    def test_parses_rule_with_match(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        spawn-sh "notify-send hi"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert rules[0]["matches"] == [{"output": "DP-1"}]
        assert rules[0]["excludes"] == []
        assert rules[0]["actions"][0]["name"] == "spawn-sh"

    def test_parses_rule_with_exclude(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" {
        exclude output="HDMI-1"
        spawn-sh "echo"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert rules[0]["matches"] == []
        assert rules[0]["excludes"] == [{"output": "HDMI-1"}]

    def test_parses_multiple_match_directives(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        match output="DP-2"
        spawn-sh "echo"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert len(rules[0]["matches"]) == 2
        assert rules[0]["matches"][0] == {"output": "DP-1"}
        assert rules[0]["matches"][1] == {"output": "DP-2"}

    def test_inline_match_shorthand(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" output="DP-1" {
        spawn-sh "echo"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert rules[0]["matches"] == [{"output": "DP-1"}]

    def test_inline_match_multiple_props_are_and_combined(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" output="DP-1" app-id="foo" {
        spawn-sh "echo"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        # All inline props become ONE FilterDirective → AND semantics
        assert rules[0]["matches"] == [{"output": "DP-1", "app-id": "foo"}]

    def test_inline_match_combined_with_match_child(self):
        doc = kdl.parse("""\
rules {
    on "VnrWindowFullscreenOpened" output="DP-1" {
        match output="DP-2"
        spawn-sh "echo"
    }
}
""")
        rules = transform_kdl_document(doc)["rules"]
        assert rules[0]["matches"] == [{"output": "DP-1"}, {"output": "DP-2"}]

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
    sequence within=5.0 {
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
        assert seq["strict"] is False
        assert len(seq["steps"]) == 2
        assert seq["steps"][0]["event_type"] == "VnrWindowFullscreenOpened"
        assert seq["steps"][0]["matches"] == [{"app_id": "vivaldi"}]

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

    def test_default_within_and_strict(self):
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
        assert seq["within_seconds"] is None
        assert seq["strict"] is False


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


# ===========================================================================
# Pydantic models with dict input (validators)
# ===========================================================================

class TestRuleConfigFromDict:
    def test_creates_rule_from_dict(self):
        rule = RuleConfig.model_validate({
            "event_type": "VnrWindowChangedMonitor",
            "actions": [{"name": "apply-default-column-width", "args": [], "props": {}}],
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
            })

    def test_with_match(self):
        rule = RuleConfig.model_validate({
            "event_type": "VnrWindowFullscreenOpened",
            "actions": [{"name": "spawn-sh", "args": ["echo"], "props": {}}],
            "matches": [{"output": "DP-1"}],
        })
        assert len(rule.filter.matches) == 1
        assert isinstance(rule.filter.matches[0], FilterDirective)
        assert rule.filter.matches[0].params == {"output": "DP-1"}

    def test_with_exclude(self):
        rule = RuleConfig.model_validate({
            "event_type": "VnrWindowFullscreenOpened",
            "actions": [{"name": "spawn-sh", "args": ["echo"], "props": {}}],
            "excludes": [{"output": "HDMI-1"}],
        })
        assert len(rule.filter.excludes) == 1
        assert rule.filter.excludes[0].params == {"output": "HDMI-1"}

    def test_rejects_invalid_match_param(self):
        with pytest.raises(ValueError, match="has no field"):
            RuleConfig.model_validate({
                "event_type": "VnrWindowChangedMonitor",
                "actions": [{"name": "spawn-sh", "args": ["echo"], "props": {}}],
                "matches": [{"nonexistent_field": "value"}],
            })

    def test_rejects_invalid_exclude_param(self):
        with pytest.raises(ValueError, match="has no field"):
            RuleConfig.model_validate({
                "event_type": "VnrWindowChangedMonitor",
                "actions": [{"name": "spawn-sh", "args": ["echo"], "props": {}}],
                "excludes": [{"nonexistent_field": "value"}],
            })


class TestSequenceRuleConfigFromDict:
    def test_creates_sequence_from_dict(self):
        seq = SequenceRuleConfig.model_validate({
            "steps": [
                {
                    "event_type": "VnrWindowFullscreenOpened",
                    "actions": [{"name": "spawn-sh", "args": ["step1"], "props": {}}],
                },
                {
                    "event_type": "VnrWindowFullscreenClosed",
                    "actions": [],
                },
            ],
            "within_seconds": 5.0,
            "strict": True,
            "actions": [{"name": "spawn-sh", "args": ["done"], "props": {}}],
        })
        assert len(seq.steps) == 2
        assert seq.steps[0].event_type is VnrWindowFullscreenOpened
        assert isinstance(seq.steps[0].actions[0], SpawnSh)
        assert seq.steps[0].actions[0].cmd == "step1"
        assert isinstance(seq.actions[0], SpawnSh)
        assert seq.actions[0].cmd == "done"
        assert seq.within_seconds == 5.0
        assert seq.strict is True

    def test_step_rejects_invalid_match_param(self):
        with pytest.raises(ValueError, match="has no field"):
            SequenceRuleConfig.model_validate({
                "steps": [
                    {
                        "event_type": "VnrWindowChangedMonitor",
                        "matches": [{"nonexistent": "val"}],
                        "actions": [],
                    },
                ],
                "within_seconds": 1.0,
                "actions": [],
            })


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
    sequence within=5 strict=true {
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
        config = ConfigLoader(cfg).load()

        assert config.outputs_config is not None
        assert config.outputs_config["DP-1"].default_column_width == 0.5

        assert len(config.rules_config) == 2
        assert config.rules_config[0].event_type is VnrWindowChangedMonitor
        assert isinstance(config.rules_config[0].actions[0], ApplyDefaultColumnWidthAction)
        # outputs_config was injected into the action
        assert config.rules_config[0].actions[0].outputs_config is config.outputs_config
        assert len(config.rules_config[1].filter.matches) == 1
        assert config.rules_config[1].filter.matches[0].params == {"output": "DP-1"}

        assert len(config.sequence_rules_config) == 1
        seq = config.sequence_rules_config[0]
        assert seq.within_seconds == 5.0
        assert seq.strict is True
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
        config = ConfigLoader(cfg).load()
        assert config.outputs_config is None
        assert len(config.rules_config) == 1
        assert config.sequence_rules_config == []

    def test_empty_config(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("\n")
        config = ConfigLoader(cfg).load()
        assert config.outputs_config is None
        assert config.rules_config == []
        assert config.sequence_rules_config == []

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ConfigLoader(tmp_path / "nonexistent.kdl").load()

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
        config = ConfigLoader(cfg).load()
        action = config.rules_config[0].actions[0]
        assert isinstance(action, ApplyDefaultColumnWidthAction)
        assert action.outputs_config is not None
        assert action.outputs_config["DP-2"].default_column_width == 0.7

    def test_match_exclude_in_config(self, tmp_path):
        cfg = tmp_path / "config.kdl"
        cfg.write_text("""\
rules {
    on "VnrWindowFullscreenOpened" {
        match output="DP-1"
        match output="DP-2"
        exclude output="HDMI-1"
        spawn-sh "echo"
    }
}
""")
        config = ConfigLoader(cfg).load()
        rule = config.rules_config[0]
        assert len(rule.filter.matches) == 2
        assert len(rule.filter.excludes) == 1
        assert rule.filter.excludes[0].params == {"output": "HDMI-1"}


class TestConfigErrors:
    @pytest.mark.parametrize(("config", "message"), [
        ('rulez { }', "unknown entry 'rulez'"),
        ('rules { on "WindowClosed" { spwan-sh "x"; }; }', "unknown entry 'spwan-sh'"),
        ('rules { on { spawn-sh "x"; }; }', "exactly one event name"),
        ('rules { on "VnrWindowOpened" { match app-id="["; spawn-sh "x"; }; }', "invalid regex"),
        ('rules { on "VnrWindowOpened" { match pid="1"; spawn-sh "x"; }; }', "without quotes"),
        ('rules { on "VnrWindowOpened" { match new-process="false"; spawn-sh "x"; }; }', "true or false"),
        ('rules { on "VnrWindowOpened" { set-window-size widht=5; }; }', "widht"),
        ('rules { on "VnrWindowOpened" { set-window-size width="big"; }; }', "width"),
        ('sequences { sequence witihn=1 { on "WindowClosed"; }; }', "unknown property witihn"),
        ('sequences { sequence { spawn-sh "x"; }; }', "at least one 'on' step"),
        ('sequences { sequence { on "WindowClosed"; restore-to-column; }; }', "does not support event"),
        ('rules { on "WindowClosed" { replace-previous-window; }; }', "does not support event"),
        ('sequences { sequence same-window=true { on "WorkspaceActivated"; }; }', "does not belong to a single window"),
        ("rules {", None),
    ])
    def test_invalid_config_is_rejected(self, tmp_path, config, message):
        path = tmp_path / "config.kdl"
        path.write_text(config)
        with pytest.raises(ConfigError, match=message):
            ConfigLoader(path).load()

    def test_repeated_blocks_names_and_integers(self, tmp_path):
        path = tmp_path / "config.kdl"
        path.write_text("""\
rules { on "WindowClosed" { niri-cmd "focus-column" index=1; }; }
rules { on "WindowClosed" { spawn-sh "b"; }; }
sequences { sequence name="foo" same-window=true { on "WindowClosed"; }; }
""")
        config = ConfigLoader(path).load()
        assert len(config.rules_config) == 2
        assert str(config.rules_config[0].actions[0]) == "niri-cmd focus-column index=1"
        assert config.sequence_rules_config[0].name == "foo"
        assert config.sequence_rules_config[0].same_window is True

    def test_example_configs_are_valid(self):
        root = Path(__file__).parent.parent
        assert ConfigLoader(root / "docs" / "config-example.kdl").load().rules_config
        blocks = [
            block.split("```")[0]
            for doc in [root / "README.md", *(root / "docs").glob("*.md")]
            for block in doc.read_text().split("```kdl\n")[1:]
        ]
        full_configs = [b for b in blocks if re.match(r"(rules|sequences|outputs) \{", b)]
        assert len(full_configs) > 5
        for block in full_configs:
            transformed = transform_kdl_document(kdl.parse(block))
            for rule in transformed["rules"]:
                RuleConfig.model_validate(rule)
            for sequence in transformed["sequences"]:
                SequenceRuleConfig.model_validate(sequence)


class TestActionParamsAreCheckedOnLoad:
    def _load(self, tmp_path, event, action):
        path = tmp_path / "config.kdl"
        path.write_text(f'rules {{ on "{event}" {{ {action}; }}; }}\n')
        return ConfigLoader(path).load()

    @pytest.mark.parametrize(("event", "action", "message"), [
        ("VnrWindowOpened", 'niri-cmd "close-window" di="{id}"', "'close-window' has no parameter 'di', known are: id"),
        ("VnrWindowOpened", 'niri-cmd "toggle-overview" id=1', "'toggle-overview' has no parameter 'id', known are: none"),
        ("VnrWindowOpened", 'niri-cmd "set-window-width" id="{id}"', "'set-window-width' needs 'change'"),
        ("VnrWindowOpened", 'niri-cmd "close-window" id="{idd}"', "'VnrWindowOpened' has no field 'idd'"),
        ("VnrColumnStackFormed", 'niri-cmd "close-window" id="{id}"', "'VnrColumnStackFormed' has no field 'id'"),
        ("VnrColumnStackFormed", 'set-window-size id="{id}" width=5', "'VnrColumnStackFormed' has no field 'id'"),
        ("WindowClosed", """niri-cmd "set-window-width" change="{'SetFixed': }\"""", "'change' is not valid JSON"),
    ])
    def test_rejected(self, tmp_path, event, action, message):
        with pytest.raises(ConfigError, match=re.escape(message)):
            self._load(tmp_path, event, action)

    @pytest.mark.parametrize(("event", "action"), [
        ("VnrWindowOpened", 'niri-cmd "close-window" id="{id}"'),
        ("VnrWindowChangedMonitor", 'niri-cmd "focus-monitor" output="{new-output}"'),
        ("WindowClosed", """niri-cmd "set-window-width" change="{'SetProportion': 50}\""""),
        # Older niri versions require 'focus', niripy fills it in.
        ("WindowClosed", 'niri-cmd "move-window-to-workspace-down"'),
        ("WindowClosed", 'niri-cmd "screenshot" show-pointer=false'),
    ])
    def test_accepted(self, tmp_path, event, action):
        self._load(tmp_path, event, action)

    def test_final_actions_of_a_sequence_use_the_last_event(self, tmp_path):
        path = tmp_path / "config.kdl"
        path.write_text(
            'sequences { sequence { on "VnrWindowOpened"; on "VnrColumnStackFormed"; '
            'niri-cmd "close-window" id="{id}"; }; }\n',
        )
        with pytest.raises(ConfigError, match="'VnrColumnStackFormed' has no field 'id'"):
            ConfigLoader(path).load()
