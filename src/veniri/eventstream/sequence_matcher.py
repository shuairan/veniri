"""Matches multi-event patterns with a scan-based state machine.

strict=true resets when a relevant event does not match the next step. The default mode
ignores such events and keeps its position.
"""
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from niripy import Instance
from niripy.events import WindowClosed

from veniri.config.rule_config import SequenceRuleConfig
from veniri.rules.filter import evaluate_filter
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, get_window_id


logger = logging.getLogger(__name__)


@dataclass
class SequenceState:
    step_index: int = 0
    start_time: datetime | None = None
    sequence_id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass
class CompletedSequenceState:
    last_event: AnyEvent
    sequence_id: str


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
    rule_label = rule.name or "<unnamed>"

    def reducer(seq: SequenceState | CompletedSequenceState, stamped) -> SequenceState | CompletedSequenceState:
        if isinstance(seq, CompletedSequenceState):
            seq = SequenceState()
        event = stamped.value
        now: datetime = stamped.timestamp

        # Break → reset if sequence is in progress
        if break_types and seq.step_index > 0 and isinstance(event, break_types):
            logger.info(
                f"Sequence broken by {type(event).__name__} "
                f"rule={rule_label} id={seq.sequence_id}",
            )
            return SequenceState()

        # Timeout → reset (skip when within_seconds is None)
        if (
            seq.step_index > 0
            and seq.start_time is not None
            and rule.within_seconds is not None
        ):
            elapsed = (now - seq.start_time).total_seconds()
            if elapsed > rule.within_seconds:
                logger.debug(
                    f"sequence timeout rule={rule_label} id={seq.sequence_id} "
                    f"elapsed={elapsed:.2f}s limit={rule.within_seconds}s",
                )
                seq = SequenceState()

        # Ignore events that aren't part of any step
        if not isinstance(event, relevant_types):
            return seq

        current_step = rule.steps[seq.step_index]

        if not _matches_step(event, current_step, state) and seq.step_index > 0:
            # Without a reset here, an early false start would block or time out the real sequence.
            restart = seq.step_index == 1 and rule.within_seconds is not None
            if rule.strict or (restart and _matches_step(event, rule.steps[0], state)):
                logger.debug(f"sequence reset rule={rule_label} id={seq.sequence_id} event={type(event).__name__}")
                seq = SequenceState()
                current_step = rule.steps[0]

        if _matches_step(event, current_step, state):
            for action in current_step.actions:
                try:
                    action.execute(event, niri, state)
                except Exception as e:  # noqa: BLE001
                    logger.error(f"Step action '{action.name}' failed: {e}")

            next_index = seq.step_index + 1
            start = now if seq.step_index == 0 else seq.start_time

            if seq.step_index == 0:
                logger.info(
                    f"sequence started rule={rule_label} id={seq.sequence_id} "
                    f"step=1/{len(rule.steps)} event={type(event).__name__}",
                )

            # All steps completed
            if next_index == len(rule.steps):
                elapsed = (now - start).total_seconds() if start else 0
                logger.info(
                    f"sequence completed rule={rule_label} id={seq.sequence_id} "
                    f"steps={len(rule.steps)}, elapsed={elapsed}",
                )
                return CompletedSequenceState(last_event=event, sequence_id=seq.sequence_id)

            logger.info(
                f"sequence step matched rule={rule_label} id={seq.sequence_id} "
                f"step={next_index}/{len(rule.steps)} event={type(event).__name__}",
            )
            return SequenceState(step_index=next_index, start_time=start, sequence_id=seq.sequence_id)

        return seq

    return reducer


def make_same_window_reducer(
    rule: SequenceRuleConfig,
    state: StateTracker,
    niri: Instance,
):
    """Like make_sequence_reducer, but with separate progress for each window.

    Events of other windows neither advance, reset nor break a window's sequence.
    """
    advance = make_sequence_reducer(rule, state, niri)
    progress: dict[int, SequenceState] = {}

    def reducer(_seq: SequenceState | CompletedSequenceState, stamped) -> SequenceState | CompletedSequenceState:
        event = stamped.value
        window_id = get_window_id(event)
        # An event without a window can't match a step, but it can break every sequence.
        affected = list(progress) if window_id is None else [window_id]

        result: SequenceState | CompletedSequenceState = SequenceState()
        for wid in affected:
            result = advance(progress.pop(wid, SequenceState()), stamped)
            if isinstance(result, SequenceState) and result.step_index > 0:
                progress[wid] = result

        if isinstance(event, WindowClosed):
            # Keep the closing window: VnrWindowFullscreenClosed may still follow for it.
            for wid in [wid for wid in progress if wid not in state.windows and wid != window_id]:
                del progress[wid]
        return result

    return reducer


def _matches_step(event: AnyEvent, step, state: StateTracker) -> bool:
    """Check if an event matches a sequence step (type + filter)."""
    if not isinstance(event, step.event_type):
        return False
    return evaluate_filter(event, step.filter, state)
