from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from reactivex import operators as ops

from veniri.eventstream.functions import of_type
from veniri.eventstream.sequence_matcher import CompletedSequenceState, SequenceState, make_sequence_reducer
from veniri.rules.filter import evaluate_filter


if TYPE_CHECKING:
    from niripy import Instance
    from reactivex import Subject

    from veniri.config.rule_config import RuleConfig, SequenceRuleConfig
    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


logger = logging.getLogger(__name__)


class RuleEngine:
    def __init__(self, niri: Instance, events: Subject, state: StateTracker):
        self.niri = niri
        self.events = events
        self.state = state
        self._subscriptions: list = []

    def dispose(self) -> None:
        for sub in self._subscriptions:
            sub.dispose()
        self._subscriptions.clear()

    def register_rule(self, rule: RuleConfig) -> None:
        def execute_all(event: AnyEvent) -> None:
            if not evaluate_filter(event, rule.filter, self.state):
                return
            for action in rule.actions:
                window = getattr(event, "window", None)
                event_desc = f" (app-id={window.app_id})" if window else ""
                logger.info(f"rule: {rule.event_type.__name__}{event_desc} → action: {action.name}")
                try:
                    action.execute(event, self.niri, self.state)
                except Exception as e:  # noqa: BLE001
                    logger.error(f"Action '{action.name}' failed: {e}")

        self._subscriptions.append(self.events.pipe(of_type(rule.event_type)).subscribe(
            on_next=execute_all, on_error=lambda e: logger.error(f"Rule error: {e}"),
        ))

    def register_sequence_rule(self, rule: SequenceRuleConfig) -> None:
        reducer = make_sequence_reducer(rule, self.state, self.niri)

        def execute_final(seq: CompletedSequenceState) -> None:
            for action in rule.actions:
                try:
                    action.execute(seq.last_event, self.niri, self.state)
                except Exception as e:  # noqa: BLE001
                    logger.error(f"Sequence action '{action.name}' failed: {e}")

        self._subscriptions.append(self.events.pipe(
            ops.timestamp(),
            ops.scan(reducer, SequenceState()),
            ops.filter(lambda s: isinstance(s, CompletedSequenceState)),
        ).subscribe(
            on_next=execute_final,
            on_error=lambda e: logger.error(f"Sequence error: {e}"),
        ))
