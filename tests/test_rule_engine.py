"""Tests for veniri.eventstream.rule_engine — simple (non-sequence) rules."""

from conftest import make_action, make_engine, make_window

from veniri.config.rule_config import RuleConfig
from veniri.rules.filter import FilterDirective, FilterSet
from veniri.veniri_events import VnrWindowChangedMonitor, VnrWindowFullscreenOpened


class TestRegisterRule:
    def test_action_fires_on_matching_event(self):
        engine, events, _ = make_engine()
        action = make_action("matched")

        rule = RuleConfig(event_type=VnrWindowChangedMonitor, actions=[action])
        engine.register_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert action.calls[0].new_output == "DP-2"

    def test_action_does_not_fire_on_wrong_event_type(self):
        engine, events, _ = make_engine()
        action = make_action()

        rule = RuleConfig(event_type=VnrWindowChangedMonitor, actions=[action])
        engine.register_rule(rule)

        events.on_next(VnrWindowFullscreenOpened(window=make_window(), output="DP-1"))
        assert len(action.calls) == 0

    def test_match_blocks_non_matching_event(self):
        engine, events, _ = make_engine()
        action = make_action()

        rule = RuleConfig(
            event_type=VnrWindowChangedMonitor,
            actions=[action],
            filter=FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})]),
        )
        engine.register_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-2", new_output="DP-1"))
        assert len(action.calls) == 0

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(action.calls) == 1

    def test_multiple_actions_all_fire(self):
        engine, events, _ = make_engine()
        a1, a2 = make_action("first"), make_action("second")

        rule = RuleConfig(event_type=VnrWindowChangedMonitor, actions=[a1, a2])
        engine.register_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B"))
        assert len(a1.calls) == 1
        assert len(a2.calls) == 1

    def test_multiple_match_directives_are_or_combined(self):
        """Any match directive matching is enough (OR semantics)."""
        engine, events, _ = make_engine()
        action = make_action()

        rule = RuleConfig(
            event_type=VnrWindowChangedMonitor,
            actions=[action],
            filter=FilterSet(matches=[
                FilterDirective(params={"new_output": "DP-1"}),
                FilterDirective(params={"new_output": "DP-2"}),
            ]),
        )
        engine.register_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(action.calls) == 1

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-2"))
        assert len(action.calls) == 2

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-3"))
        assert len(action.calls) == 2  # no match

    def test_exclude_blocks_matching_event(self):
        engine, events, _ = make_engine()
        action = make_action()

        rule = RuleConfig(
            event_type=VnrWindowChangedMonitor,
            actions=[action],
            filter=FilterSet(excludes=[FilterDirective(params={"new_output": "DP-1"})]),
        )
        engine.register_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(action.calls) == 0  # excluded

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-2"))
        assert len(action.calls) == 1  # not excluded

    def test_exclude_takes_priority_over_match(self):
        engine, events, _ = make_engine()
        action = make_action()

        rule = RuleConfig(
            event_type=VnrWindowChangedMonitor,
            actions=[action],
            filter=FilterSet(
                matches=[FilterDirective(params={"old_output": "X"})],
                excludes=[FilterDirective(params={"new_output": "DP-1"})],
            ),
        )
        engine.register_rule(rule)

        # Matches the match directive, but also matches the exclude
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(action.calls) == 0

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-2"))
        assert len(action.calls) == 1
