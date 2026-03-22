"""Unified sequence matcher for strict and loose sequences.

Both modes use the same scan-based state machine. The only behavioral
difference: on a non-matching event of a relevant type, strict mode
(strict=true) resets to step 0, while the default mode keeps its
position and ignores irrelevant events between steps.
"""

from dataclasses import dataclass
from datetime import datetime

from niripy import Instance

from veniri.config.rule_config import SequenceRuleConfig
from veniri.logger import logger
from veniri.rules.filter import evaluate_filter
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent


@dataclass
class SequenceState:
    step_index: int = 0
    start_time: datetime | None = None
    last_event: AnyEvent | None = None
    completed: bool = False


def make_sequence_reducer(
    rule: SequenceRuleConfig,
    state: StateTracker,
    niri: Instance,
):
    """Create a reducer function for use with ops.scan().

    The reducer advances through the sequence steps, fires step-level
    actions immediately on match, and signals completion when all steps
    have matched within the timeout.
    """
    relevant_types = tuple({step.event_type for step in rule.steps})
    break_types = tuple(rule.break_on) if rule.break_on else ()

    def reducer(seq: SequenceState, stamped) -> SequenceState:
        event = stamped.value
        now: datetime = stamped.timestamp

        # Break → reset if sequence is in progress
        if break_types and seq.step_index > 0 and isinstance(event, break_types):
            logger.debug(f"Sequence broken by {type(event).__name__}")
            return SequenceState()

        # Timeout → reset (skip when within_seconds is None)
        if (
            seq.step_index > 0
            and seq.start_time is not None
            and rule.within_seconds is not None
        ):
            elapsed = (now - seq.start_time).total_seconds()
            if elapsed > rule.within_seconds:
                logger.debug("Sequence timed out after %.1fs (limit: %.1fs)", elapsed, rule.within_seconds)
                seq = SequenceState()

        # Ignore events that aren't part of any step
        if not isinstance(event, relevant_types):
            return _unchanged(seq)

        current_step = rule.steps[seq.step_index]

        # Does the event match the current step?
        if _matches_step(event, current_step, state):
            # Fire step actions immediately
            for action in current_step.actions:
                try:
                    action.execute(event, niri, state)
                except Exception as e:  # noqa: BLE001
                    logger.error(f"Step action '{action.name}' failed: {e}")

            next_index = seq.step_index + 1
            start = now if seq.step_index == 0 else seq.start_time

            if seq.step_index == 0:
                logger.debug("Sequence started (step 1/%d matched: %s)", len(rule.steps), type(event).__name__)

            # All steps completed
            if next_index == len(rule.steps):
                elapsed = (now - start).total_seconds() if start else 0
                logger.info("Sequence completed (%d steps in %.2fs)", len(rule.steps), elapsed)
                return SequenceState(completed=True, last_event=event)

            # Advance to next step
            logger.debug("Sequence advanced to step %d/%d", next_index + 1, len(rule.steps))
            return SequenceState(step_index=next_index, start_time=start)

        # Non-matching event of a relevant type
        if rule.strict:
            return SequenceState()      # strict: reset
        return _unchanged(seq)          # default: keep position

    return reducer


def _matches_step(event: AnyEvent, step, state: StateTracker) -> bool:
    """Check if an event matches a sequence step (type + filter)."""
    if not isinstance(event, step.event_type):
        return False
    return evaluate_filter(event, step.filter, state)


def _unchanged(seq: SequenceState) -> SequenceState:
    """Return a state that preserves position but clears the completed flag."""
    if not seq.completed:
        return seq
    return SequenceState(
        step_index=seq.step_index,
        start_time=seq.start_time,
        last_event=seq.last_event,
    )
