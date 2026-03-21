from __future__ import annotations

from typing import TYPE_CHECKING, Any

from reactivex import operators as ops

from veniri.eventstream.functions import of_type
from veniri.eventstream.sequence_matcher import SequenceState, make_sequence_reducer
from veniri.logger import logger


if TYPE_CHECKING:
    from collections.abc import Callable

    from niripy import Instance
    from reactivex import Observable, Subject

    from veniri.config.rule_config import RuleConfig, SequenceRuleConfig
    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


class RuleEngine:
    def __init__(self, niri: Instance, events: Subject, state: StateTracker):
        self.niri = niri
        self.events = events
        self.state = state

    def register_rule(self, rule: RuleConfig) -> None:
        filter_ops: list[Callable[[Observable[Any]], Observable[Any]]] = [
            ops.filter(lambda e, f=f: f.predicate(e, self.state)) for f in rule.filters
        ]

        def execute_all(event: AnyEvent) -> None:
            for action in rule.actions:
                action.execute(event, self.niri)

        self.events.pipe(of_type(rule.event_type), *filter_ops).subscribe(
            on_next=execute_all, on_error=lambda e: logger.error(f"Rule error: {e}"),
        )

    def register_sequence_rule(self, rule: SequenceRuleConfig) -> None:
        reducer = make_sequence_reducer(rule, self.state, self.niri)

        def execute_final(seq: SequenceState) -> None:
            for action in rule.actions:
                action.execute(seq.last_event, self.niri)

        self.events.pipe(
            ops.timestamp(),
            ops.scan(reducer, SequenceState()),
            ops.filter(lambda s: s.completed),
        ).subscribe(
            on_next=execute_final,
            on_error=lambda e: logger.error(f"Sequence error: {e}"),
        )
