"""Tests for veniri.eventstream.sequence_matcher — strict and loose sequences."""

from conftest import make_action, make_engine, make_window

from veniri.config.rule_config import SequenceRuleConfig, SequenceStep
from veniri.rules.filter import ParamMatcher
from veniri.veniri_events import (
    VnrWindowChangedMonitor,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
)


# ===========================================================================
# Strict sequences (allow_gaps=False)
# ===========================================================================

class TestStrictSequence:
    def _same_type_rule(self, *, step_actions=None, final_actions=None):
        """Two VnrWindowChangedMonitor steps, distinguished by new_output filter."""
        if step_actions is None:
            step_actions = [[], []]
        if final_actions is None:
            final_actions = [make_action("final")]

        return SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filters=[ParamMatcher(params={"new_output": "DP-1"})],
                    actions=step_actions[0],
                ),
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filters=[ParamMatcher(params={"new_output": "DP-2"})],
                    actions=step_actions[1],
                ),
            ],
            within_seconds=5.0,
            allow_gaps=False,
            actions=final_actions,
        )

    def test_fires_when_steps_match_in_order(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._same_type_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(final.calls) == 0

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_does_not_fire_when_filter_mismatches(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._same_type_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(final.calls) == 0

    def test_step_actions_fire_immediately(self):
        engine, events, _ = make_engine()
        s1, s2, final = make_action("step1"), make_action("step2"), make_action("final")

        rule = self._same_type_rule(step_actions=[[s1], [s2]], final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        assert len(s1.calls) == 1
        assert len(s2.calls) == 0
        assert len(final.calls) == 0

        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(s2.calls) == 1
        assert len(final.calls) == 1

    def test_with_additional_filter(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filters=[ParamMatcher(params={"new_output": "DP-1", "window_id": 42})],
                    actions=[],
                ),
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filters=[ParamMatcher(params={"new_output": "DP-2"})],
                    actions=[],
                ),
            ],
            within_seconds=5.0,
            allow_gaps=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        # Wrong window_id on step 1
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="X", new_output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 0

        # Correct window_id
        events.on_next(VnrWindowChangedMonitor(window_id=42, old_output="X", new_output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=42, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_different_event_types_work(self):
        """Mixed event types work in strict mode."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
                SequenceStep(event_type=VnrWindowChangedMonitor, filters=[], actions=[]),
            ],
            within_seconds=5.0,
            allow_gaps=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_resets_on_wrong_relevant_event(self):
        """A relevant event that doesn't match the current step resets the sequence."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=[]),
            ],
            within_seconds=5.0,
            allow_gaps=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenOpened(window=make_window(window_id=2), output="DP-2"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 0

    def test_ignores_unrelated_event_types(self):
        """Events not part of any step are ignored even in strict mode."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=[]),
            ],
            within_seconds=5.0,
            allow_gaps=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1


# ===========================================================================
# Loose sequences (allow_gaps=True)
# ===========================================================================

class TestLooseSequence:
    def _two_step_rule(self, *, step_actions=None, final_actions=None):
        if step_actions is None:
            step_actions = [[], []]
        if final_actions is None:
            final_actions = [make_action("final")]

        return SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=step_actions[0]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=step_actions[1]),
            ],
            within_seconds=5.0,
            allow_gaps=True,
            actions=final_actions,
        )

    def test_fires_when_steps_match_in_order(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._two_step_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        assert len(final.calls) == 0

        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

    def test_ignores_unrelated_events_between_steps(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._two_step_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="A", new_output="B"))
        events.on_next(VnrWindowChangedMonitor(window_id=2, old_output="C", new_output="D"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

    def test_does_not_fire_on_wrong_order(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._two_step_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        assert len(final.calls) == 0

    def test_step_actions_fire_immediately(self):
        engine, events, _ = make_engine()
        s1, s2, final = make_action("step1"), make_action("step2"), make_action("final")

        rule = self._two_step_rule(step_actions=[[s1], [s2]], final_actions=[final])
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        assert len(s1.calls) == 1
        assert len(s2.calls) == 0
        assert len(final.calls) == 0

        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(s2.calls) == 1
        assert len(final.calls) == 1

    def test_synchronous_events_within_timeout(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=[]),
            ],
            within_seconds=1.0,
            allow_gaps=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

    def test_resets_after_completion(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._two_step_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 2

    def test_with_filter_on_step(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowFullscreenOpened,
                    filters=[ParamMatcher(params={"output": "DP-1"})],
                    actions=[],
                ),
                SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=[]),
            ],
            within_seconds=5.0,
            allow_gaps=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="HDMI-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="HDMI-1"))
        assert len(final.calls) == 0

        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

    def test_different_event_types_across_steps(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
                SequenceStep(event_type=VnrWindowChangedMonitor, filters=[], actions=[]),
            ],
            within_seconds=5.0,
            allow_gaps=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1


# ===========================================================================
# Strict vs Loose: behavioral comparison
# ===========================================================================

class TestStrictVsLoose:
    def test_both_handle_mixed_event_types(self):
        win = make_window()
        final_s, final_l = make_action("strict"), make_action("loose")

        steps = [
            SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
            SequenceStep(event_type=VnrWindowChangedMonitor, filters=[], actions=[]),
        ]

        engine_s, events_s, _ = make_engine()
        engine_s.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, allow_gaps=False, actions=[final_s],
        ))

        engine_l, events_l, _ = make_engine()
        engine_l.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, allow_gaps=True, actions=[final_l],
        ))

        for subj in [events_s, events_l]:
            subj.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
            subj.on_next(VnrWindowChangedMonitor(window_id=1, old_output="DP-1", new_output="DP-2"))

        assert len(final_s.calls) == 1
        assert len(final_l.calls) == 1

    def test_strict_resets_on_relevant_noise_loose_does_not(self):
        """Key difference: relevant-but-wrong events reset strict, not loose."""
        win = make_window()
        final_s, final_l = make_action("strict"), make_action("loose")

        steps = [
            SequenceStep(event_type=VnrWindowFullscreenOpened, filters=[], actions=[]),
            SequenceStep(event_type=VnrWindowFullscreenClosed, filters=[], actions=[]),
        ]

        engine_s, events_s, _ = make_engine()
        engine_s.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, allow_gaps=False, actions=[final_s],
        ))

        engine_l, events_l, _ = make_engine()
        engine_l.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, allow_gaps=True, actions=[final_l],
        ))

        for subj in [events_s, events_l]:
            subj.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
            subj.on_next(VnrWindowFullscreenOpened(window=make_window(window_id=2), output="DP-2"))
            subj.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))

        assert len(final_s.calls) == 0  # strict: noise resets sequence
        assert len(final_l.calls) == 1  # loose: ignores noise, completes
