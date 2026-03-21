from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from niripy import Instance
from reactivex import Observable, Subject
from reactivex import operators as ops

from veniri.config.rule_config import RuleConfig, SequenceRuleConfig, SequenceStep
from veniri.eventstream.functions import of_type
from veniri.logger import logger
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    AnyEvent,
)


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
        if rule.allow_gaps:
            self._register_loose_sequence(rule)
        else:
            self._register_strict_sequence(rule)

    def _register_strict_sequence(self, rule: SequenceRuleConfig) -> None:
        def execute_all(buf: list[Any]) -> None:
            for a in rule.actions:
                a.execute(buf[-1].value, self.niri)

        self.events.pipe(
            of_type(rule.steps[0].event_type),
            ops.timestamp(),
            ops.buffer_with_count(count=len(rule.steps), skip=1),
            ops.filter(self._make_matcher(rule.steps, rule.within_seconds)),
        ).subscribe(
            on_next=execute_all,
            on_error=lambda e: logger.error(f"Sequence rule error: {e}"),
        )

    def _make_matcher(self, steps: list[SequenceStep], within: float) -> Callable[[list[Any]], bool]:
        def _match(buf: list) -> bool:
            events = [e.value for e in buf]
            elapsed = (buf[-1].timestamp - buf[0].timestamp).total_seconds()
            if elapsed > within:
                return False
            for e, step in zip(events, steps, strict=False):
                if not isinstance(e, step.event_type):
                    return False
                if not all(f.predicate(e, self.state) for f in step.filters):
                    return False
                for action in step.actions:
                    action.execute(e, self.niri)
            return True

        return _match

    def _register_loose_sequence(self, rule: SequenceRuleConfig) -> None:
        from dataclasses import field as dc_field
        from datetime import datetime

        @dataclass
        class MatchState:
            step: int = 0
            start_time: datetime | None = None
            collected: list = dc_field(default_factory=list)
            last_completed: list = dc_field(default_factory=list)
            completed: bool = False

        def reducer(state: MatchState, stamped) -> MatchState:
            event = stamped.value
            now: datetime = stamped.timestamp

            current_step_idx = state.step
            current_start_time = state.start_time
            current_collected = state.collected

            # Timeout: Sequenz zurücksetzen
            if current_step_idx > 0 and current_start_time is not None:
                elapsed = (now - current_start_time).total_seconds()
                if elapsed > rule.within_seconds:
                    current_step_idx = 0
                    current_start_time = None
                    current_collected = []

            current_step = rule.steps[current_step_idx]

            # Passt das Event auf den aktuellen Schritt?
            if (isinstance(event, current_step.event_type) and
                    all(f.predicate(event, self.state) for f in current_step.filters)):

                for action in current_step.actions:
                    action.execute(event, self.niri)

                new_step = current_step_idx + 1
                new_collected = [*current_collected, stamped]
                new_start_time = now if current_step_idx == 0 else current_start_time
                is_done = new_step == len(rule.steps)

                if is_done:
                    # Sequenz abgeschlossen: collected in last_completed retten,
                    # State für nächste Sequenz sofort resetten
                    return MatchState(
                        step=0,
                        start_time=None,
                        collected=[],
                        last_completed=new_collected,  # hier liegen die Daten für execute_all
                        completed=True,
                    )
                # Zwischenschritt: weiter sammeln
                return MatchState(
                    step=new_step,
                    start_time=new_start_time,
                    collected=new_collected,
                    last_completed=[],
                    completed=False,
                )

            # Kein Match → State unverändert (evtl. nach Timeout-Reset)
            return MatchState(
                step=current_step_idx,
                start_time=current_start_time,
                collected=current_collected,
                last_completed=[],
                completed=False,
            )

        def execute_all(state: MatchState) -> None:
            last_event = state.last_completed[-1].value  # nie leer, da is_done-Pfad befüllt
            for action in rule.actions:
                action.execute(last_event, self.niri)

        self.events.pipe(
            ops.timestamp(),
            ops.scan(reducer, MatchState()),
            ops.filter(lambda s: s.completed),
        ).subscribe(
            on_next=execute_all,
            on_error=lambda e: logger.error(f"Loose sequence rule error: {e}"),
        )
