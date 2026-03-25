from datetime import timedelta

from niripy import Instance
from niripy.events import (
    NiriEvent,
    WindowOpenedOrChanged,
)
from reactivex import Subject
from reactivex import operators as ops

from veniri.eventstream.event_enricher import EventEnricher
from veniri.eventstream.functions import of_type
from veniri.eventstream.rule_engine import RuleEngine
from veniri.logger import logger
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    VnrColumnStackFormed,
    VnrWindowChangedMonitor,
    VnrWindowFullscreenClosed,
    VnrWindowFullscreenOpened,
    VnrWindowExpelledFromColumnStack,
    VnrWindowExpelledToFullscreen,
)


class EventProcessor:
    def __init__(self, niri: Instance):
        self.niri = niri
        self.state = StateTracker()
        self.events: Subject = Subject()

        self._init_state()
        self.enricher = EventEnricher(niri, self.events, self.state)
        self.rules = RuleEngine(niri, self.events, self.state)

        self._setup_logging_pipelines()

    def _init_state(self) -> None:
        try:
            self.state.outputs = self.niri.get_outputs()
            # TODO: Init state from events!
            #window = self.niri.get_focused_window()
            #output = self.niri.get_focused_output()
            #self.state.track_focused_window(window, output)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not initialize state (niri not ready yet?): {e}")

    # --- Logging / diagnostic pipelines ---

    def _setup_logging_pipelines(self) -> None:
        self.events.pipe(
            of_type(VnrWindowChangedMonitor),
        ).subscribe(
            on_next=lambda e: logger.info(f"Window {e.window.id}: "
                                          f"output switched from {e.old_output} to {e.new_output}"),
        )

        self.events.pipe(
            of_type(VnrWindowFullscreenOpened, VnrWindowFullscreenClosed),
        ).subscribe(
            on_next=lambda e: logger.info(f"{e.__class__.__name__} = {e.window.id} in {e.output}"),
        )

        self.events.pipe(
            of_type(VnrColumnStackFormed),
        ).subscribe(
            on_next=lambda e: logger.info(f"{e.__class__.__name__} = {e.column_index} in {e.output}"),
        )

        self.events.pipe(
            of_type(VnrWindowExpelledFromColumnStack),
        ).subscribe(
            on_next=lambda e: logger.info(
                f"{e.__class__.__name__}: window {e.window.id} "
                f"left column (neighbors: {[w.id for w in e.former_neighbors]})",
            ),
        )

        self.events.pipe(
            of_type(VnrWindowExpelledToFullscreen),
        ).subscribe(
            on_next=lambda e: logger.info(
                f"{e.__class__.__name__}: window {e.window.id} "
                f"left column to fullscreen (position: {e.column_position})",
            ),
        )

        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.buffer_with_time(timespan=timedelta(seconds=1)),
            ops.filter(lambda events: len(events) > 3),
        ).subscribe(
            on_next=lambda events: logger.warning(f"Burst detected: {len(events)} windows in 1 sec"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    # --- Public API ---

    def process_niri_event(self, event: NiriEvent) -> None:
        try:
            logger.debug(f"Event: {event.name}")
            self.events.on_next(event)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error processing event: {e}")
