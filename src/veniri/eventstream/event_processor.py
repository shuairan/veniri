import logging
from datetime import timedelta

from niripy import Instance
from niripy.events import (
    NiriEvent,
    WindowOpenedOrChanged,
)
from reactivex import Subject
from reactivex import operators as ops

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

        self._init_state()
        self.enricher = EventEnricher(niri, self.events, self.state)
        self.rules = RuleEngine(niri, self.events, self.state)

        self._setup_logging_pipelines()

    def dispose(self) -> None:
        self.enricher.dispose()
        self.rules.dispose()
        for sub in self._subscriptions:
            sub.dispose()
        self._subscriptions.clear()
        self.events.dispose()

    def _init_state(self) -> None:
        try:
            self.state.outputs = self.niri.get_outputs()
            output = self.niri.get_focused_output()
            self.state.track_focused_output(output.name)
            window = self.niri.get_focused_window()
            self.state.track_focused_window(window, output.name)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not initialize state (niri not ready yet?): {e}")

    # --- Logging / diagnostic pipelines ---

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

        self._subscriptions.append(self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.buffer_with_time(timespan=timedelta(seconds=1)),
            ops.filter(lambda events: len(events) > 5),
        ).subscribe(
            on_next=lambda events: logger.warning(f"Burst detected: {len(events)} windows in 1 sec"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        ))

    # --- Public API ---

    def process_niri_event(self, event: NiriEvent) -> None:
        try:
            logger.debug(f"niri event: {event.name}={event.model_dump()}")
            self.events.on_next(event)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error processing event: {e}")

    def init_rules(self, config: VeniriConfig):
        for rule in config.rules_config:
            self.rules.register_rule(rule)
        for sequence_rule in config.sequence_rules_config:
            self.rules.register_sequence_rule(sequence_rule)
