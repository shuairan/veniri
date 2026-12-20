import logging
from collections import deque

from niripy import Instance
from niripy.events import NiriEvent
from reactivex import Subject

from veniri.config.config_loader import VeniriConfig
from veniri.eventstream.event_enricher import EventEnricher
from veniri.eventstream.functions import of_type
from veniri.eventstream.rule_engine import RuleEngine
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrColumnStackFormed


logger = logging.getLogger(__name__)


class EventProcessor:
    def __init__(self, niri: Instance):
        self.niri = niri
        self.state = StateTracker()
        self.events: Subject[AnyEvent] = Subject()
        self._subscriptions: list = []

        # Derived events wait here until all subscribers have seen the niri event.
        self._derived: deque[VeniriEvent] = deque()
        self.enricher = EventEnricher(niri, self.events, self.state, emit=self._derived.append)
        self.rules = RuleEngine(niri, self.events, self.state)

        self._setup_logging_pipelines()

    def dispose(self) -> None:
        self.enricher.dispose()
        self.rules.dispose()
        for sub in self._subscriptions:
            sub.dispose()
        self._subscriptions.clear()
        self.events.dispose()

    def _setup_logging_pipelines(self) -> None:
        self._subscriptions.append(self.events.pipe(
            of_type(NiriEvent),
        ).subscribe(
            on_next=lambda e: logger.info(f"niri: {e.name}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        ))

        self._subscriptions.append(self.events.pipe(
            of_type(VeniriEvent),
        ).subscribe(
            on_next=lambda e: logger.info(f"veniri: {e}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        ))

        self._subscriptions.append(self.events.pipe(
            of_type(VnrColumnStackFormed),
        ).subscribe(
            on_next=lambda e: logger.debug(f"veniri: VnrColumnStackFormed neighbors=[{e.fmt_neighbors()}]"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        ))

    def process_niri_event(self, event: NiriEvent) -> None:
        logger.debug(f"niri event: {event.name}={event.model_dump()}")
        self._publish(event)
        while self._derived:
            self._publish(self._derived.popleft())

    def _publish(self, event: AnyEvent) -> None:
        try:
            self.events.on_next(event)
        except Exception:
            logger.exception(f"Error processing {type(event).__name__}")

    def init_rules(self, config: VeniriConfig):
        for rule in config.rules_config:
            self.rules.register_rule(rule)
        for sequence_rule in config.sequence_rules_config:
            self.rules.register_sequence_rule(sequence_rule)
