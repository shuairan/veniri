"""Tests for veniri.eventstream.sequence_matcher — strict and loose sequences."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from unittest.mock import MagicMock


if TYPE_CHECKING:
    from veniri.rules.types import Action

from conftest import make_action, make_engine, make_monitor_event, make_window
from reactivex.operators._timestamp import Timestamp

from veniri.config.rule_config import SequenceRuleConfig, SequenceStep
from veniri.eventstream.sequence_matcher import CompletedSequenceState, SequenceState, make_sequence_reducer
from veniri.rules.filter import FilterDirective, FilterSet
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    VnrWindowChangedMonitor,
    VnrWindowExpelledToFullscreen,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
)


class TestLooseTimeout:
    def test_repeated_first_step_restarts_the_timeout(self):
        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=1.0, actions=[],
        )
        reducer = make_sequence_reducer(rule, StateTracker(), MagicMock())
        start = datetime(2026, 1, 1, tzinfo=UTC)
        opened = VnrWindowFullscreenOpened(window=make_window(), output="DP-1")
        closed = VnrWindowFullscreenClosed(window=make_window(), output="DP-1")

        seq = SequenceState()
        for seconds, event in ((0, opened), (0.9, opened), (1.1, closed)):
            seq = reducer(seq, Timestamp(value=event, timestamp=start + timedelta(seconds=seconds)))
        assert isinstance(seq, CompletedSequenceState)


# ===========================================================================
# Strict sequences (strict=True)
# ===========================================================================

class TestStrictSequence:
    def _same_type_rule(self, *, step_actions=None, final_actions=None):
        """Two VnrWindowChangedMonitor steps, distinguished by new_output match."""
        if step_actions is None:
            step_actions = [[], []]
        if final_actions is None:
            final_actions: list[Action] = [make_action("final")]

        return SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filter=FilterSet(matches=[FilterDirective(params={"new_output": "DP-1"})]),
                    actions=step_actions[0],
                ),
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filter=FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})]),
                    actions=step_actions[1],
                ),
            ],
            within_seconds=5.0,
            strict=True,
            actions=final_actions,
        )

    def test_fires_when_steps_match_in_order(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._same_type_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(make_monitor_event(old_output="X", new_output="DP-1"))
        assert len(final.calls) == 0

        events.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_does_not_fire_when_filter_mismatches(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._same_type_rule(final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(make_monitor_event(old_output="X", new_output="DP-1"))
        events.on_next(make_monitor_event(old_output="X", new_output="DP-1"))
        assert len(final.calls) == 0

    def test_step_actions_fire_immediately(self):
        engine, events, _ = make_engine()
        s1, s2, final = make_action("step1"), make_action("step2"), make_action("final")

        rule = self._same_type_rule(step_actions=[[s1], [s2]], final_actions=[final])
        engine.register_sequence_rule(rule)

        events.on_next(make_monitor_event(old_output="X", new_output="DP-1"))
        assert len(s1.calls) == 1
        assert len(s2.calls) == 0
        assert len(final.calls) == 0

        events.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))
        assert len(s2.calls) == 1
        assert len(final.calls) == 1

    def test_with_additional_match_params(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filter=FilterSet(matches=[
                        FilterDirective(params={"new_output": "DP-1", "id": 42}),
                    ]),
                    actions=[],
                ),
                SequenceStep(
                    event_type=VnrWindowChangedMonitor,
                    filter=FilterSet(matches=[FilterDirective(params={"new_output": "DP-2"})]),
                    actions=[],
                ),
            ],
            within_seconds=5.0,
            strict=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        # Wrong window id on step 1
        events.on_next(make_monitor_event(window_id=1, old_output="X", new_output="DP-1"))
        events.on_next(make_monitor_event(window_id=1, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 0

        # Correct window id
        events.on_next(make_monitor_event(window_id=42, old_output="X", new_output="DP-1"))
        events.on_next(make_monitor_event(window_id=42, old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_different_event_types_work(self):
        """Mixed event types work in strict mode."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowChangedMonitor, actions=[]),
            ],
            within_seconds=5.0,
            strict=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1

    def test_resets_on_wrong_relevant_event(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        engine.register_sequence_rule(self._same_type_rule(final_actions=[final]))

        for output in ("DP-1", "DP-3", "DP-2"):
            events.on_next(make_monitor_event(new_output=output))
        assert len(final.calls) == 0

    def test_mismatch_can_start_a_new_sequence(self):
        """DP-1, DP-1, DP-2: the second DP-1 breaks the first attempt but begins the next one."""
        engine, events, _ = make_engine()
        final = make_action("done")
        engine.register_sequence_rule(self._same_type_rule(final_actions=[final]))

        for output in ("DP-1", "DP-1", "DP-2"):
            events.on_next(make_monitor_event(new_output=output))
        assert len(final.calls) == 1

    def test_ignores_unrelated_event_types(self):
        """Events not part of any step are ignored even in strict mode."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=5.0,
            strict=True,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(make_monitor_event(old_output="A", new_output="B"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1


# ===========================================================================
# Loose sequences (strict=False)
# ===========================================================================

class TestLooseSequence:
    def _two_step_rule(self, *, step_actions=None, final_actions=None):
        if step_actions is None:
            step_actions = [[], []]
        if final_actions is None:
            final_actions: list[Action] = [make_action("final")]

        return SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=step_actions[0]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=step_actions[1]),
            ],
            within_seconds=5.0,
            strict=False,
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
        events.on_next(make_monitor_event(old_output="A", new_output="B"))
        events.on_next(make_monitor_event(window_id=2, old_output="C", new_output="D"))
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
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=1.0,
            strict=False,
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

    def test_with_match_on_step(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(
                    event_type=VnrWindowFullscreenOpened,
                    filter=FilterSet(matches=[FilterDirective(params={"output": "DP-1"})]),
                    actions=[],
                ),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=5.0,
            strict=False,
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

    def test_fires_without_timeout(self):
        """Sequences without within_seconds have no timeout."""
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=None,
            strict=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))
        assert len(final.calls) == 1

    def test_different_event_types_across_steps(self):
        engine, events, _ = make_engine()
        final = make_action("done")

        rule = SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
                SequenceStep(event_type=VnrWindowChangedMonitor, actions=[]),
            ],
            within_seconds=5.0,
            strict=False,
            actions=[final],
        )
        engine.register_sequence_rule(rule)

        win = make_window()
        events.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
        events.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))
        assert len(final.calls) == 1


# ===========================================================================
# Strict vs Loose: behavioral comparison
# ===========================================================================

class TestStrictVsLoose:
    def test_both_handle_mixed_event_types(self):
        win = make_window()
        final_s, final_l = make_action("strict"), make_action("loose")

        steps = [
            SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
            SequenceStep(event_type=VnrWindowChangedMonitor, actions=[]),
        ]

        engine_s, events_s, _ = make_engine()
        engine_s.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, strict=True, actions=[final_s],
        ))

        engine_l, events_l, _ = make_engine()
        engine_l.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, strict=False, actions=[final_l],
        ))

        for subj in [events_s, events_l]:
            subj.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
            subj.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))

        assert len(final_s.calls) == 1
        assert len(final_l.calls) == 1

    def test_strict_resets_on_relevant_noise_loose_does_not(self):
        """Key difference: relevant-but-wrong events reset strict, not loose."""
        win = make_window()
        final_s, final_l = make_action("strict"), make_action("loose")

        steps = [
            SequenceStep(event_type=VnrWindowFullscreenOpened, actions=[]),
            SequenceStep(
                event_type=VnrWindowFullscreenClosed, actions=[],
                filter=FilterSet(matches=[FilterDirective(params={"output": "DP-1"})]),
            ),
        ]

        engine_s, events_s, _ = make_engine()
        engine_s.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, strict=True, actions=[final_s],
        ))

        engine_l, events_l, _ = make_engine()
        engine_l.register_sequence_rule(SequenceRuleConfig(
            steps=steps, within_seconds=5.0, strict=False, actions=[final_l],
        ))

        for subj in [events_s, events_l]:
            subj.on_next(VnrWindowFullscreenOpened(window=win, output="DP-1"))
            subj.on_next(VnrWindowFullscreenClosed(window=make_window(window_id=2), output="DP-2"))
            subj.on_next(VnrWindowFullscreenClosed(window=win, output="DP-1"))

        assert len(final_s.calls) == 0  # strict: noise resets sequence
        assert len(final_l.calls) == 1  # loose: ignores noise, completes


# ===========================================================================
# Break mechanism
# ===========================================================================

class TestBreakOn:
    def _restore_rule(self, *, break_on=None, final_actions=None):
        if final_actions is None:
            final_actions: list[Action] = [make_action("final")]
        return SequenceRuleConfig(
            steps=[
                SequenceStep(event_type=VnrWindowExpelledToFullscreen, actions=[]),
                SequenceStep(event_type=VnrWindowFullscreenClosed, actions=[]),
            ],
            within_seconds=5.0,
            actions=final_actions,
            break_on=break_on or [],
        )

    def _column_fullscreen_event(self, window_id=1):
        return VnrWindowExpelledToFullscreen(
            window=make_window(window_id=window_id),
            former_neighbors=[make_window(window_id=20)],
            column_position=0,
            output="DP-1",
        )

    def test_completes_without_break_event(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._restore_rule(
            break_on=[VnrWindowChangedMonitor],
            final_actions=[final],
        )
        engine.register_sequence_rule(rule)

        events.on_next(self._column_fullscreen_event())
        events.on_next(VnrWindowFullscreenClosed(window=make_window(), output="DP-1"))
        assert len(final.calls) == 1

    def test_break_resets_in_progress_sequence(self):
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._restore_rule(
            break_on=[VnrWindowChangedMonitor],
            final_actions=[final],
        )
        engine.register_sequence_rule(rule)

        events.on_next(self._column_fullscreen_event())
        # Break event resets the sequence
        events.on_next(make_monitor_event(old_output="DP-1", new_output="DP-2"))
        events.on_next(VnrWindowFullscreenClosed(window=make_window(), output="DP-1"))
        assert len(final.calls) == 0

    def test_break_does_not_affect_step_zero(self):
        """Break events before the sequence starts should not interfere."""
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._restore_rule(
            break_on=[VnrWindowChangedMonitor],
            final_actions=[final],
        )
        engine.register_sequence_rule(rule)

        # Break event before sequence starts — should be ignored
        events.on_next(make_monitor_event(old_output="A", new_output="B"))
        events.on_next(self._column_fullscreen_event())
        events.on_next(VnrWindowFullscreenClosed(window=make_window(), output="DP-1"))
        assert len(final.calls) == 1

    def test_sequence_restarts_after_break(self):
        """After a break, the sequence can start fresh."""
        engine, events, _ = make_engine()
        final = make_action("done")
        rule = self._restore_rule(
            break_on=[VnrWindowChangedMonitor],
            final_actions=[final],
        )
        engine.register_sequence_rule(rule)

        # First attempt: broken
        events.on_next(self._column_fullscreen_event())
        events.on_next(make_monitor_event(old_output="A", new_output="B"))

        # Second attempt: completes
        events.on_next(self._column_fullscreen_event())
        events.on_next(VnrWindowFullscreenClosed(window=make_window(), output="DP-1"))
        assert len(final.calls) == 1
