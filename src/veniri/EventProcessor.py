from dataclasses import dataclass

from niripy import Instance
from reactivex import Subject, operators as ops, Observable
from datetime import timedelta
from typing import Optional, Callable, cast, Any

from veniri.config.rule_config import RuleConfig, SequenceRuleConfig, SequenceStep
from veniri.logger import logger
from veniri.StateTracker import StateTracker
from niripy.events import (
    WindowOpenedOrChanged,
    WorkspaceActivated,
    NiriEvent,
    WindowFocusChanged,
    WindowLayoutsChanged,
    WindowsChanged,
    WindowClosed,
)
from veniri.veniri_events import (
    AnyEvent,
    VnrWindowChangedMonitor,
    VnrWindowFullscreenOpened,
    VnrWindowFullscreenClosed,
)


# Helper Functions
def of_type(*event_types: type[AnyEvent]):
    return ops.filter(lambda e: isinstance(e, event_types))


def with_app_id(app_id: str):
    return ops.filter(lambda e: hasattr(e, "window") and e.window.app_id == app_id)


def with_title_containing(text: str):
    return ops.filter(lambda e: hasattr(e, "window") and text in e.window.title)


def is_focused():
    return ops.filter(lambda e: hasattr(e, "window") and e.window.is_focused)


def on_workspace(workspace_id: int):
    return ops.filter(lambda e: hasattr(e, "window") and e.window.workspace_id == workspace_id)


@dataclass
class WindowState:
    output: str
    is_fullscreen: bool


class EventProcessor:
    def __init__(self, niri: Instance):
        self.niri = niri
        self.state = StateTracker()
        self.events: Subject = Subject()

        # State tracking
        self.window_state: dict[int, WindowState] = {}
        self._init_state()

        self._setup_state_pipelines()
        self._setup_pipelines()

    def _init_state(self):
        self.state.active_window = self.niri.get_focused_window()
        self.state.active_output = self.niri.get_focused_output()
        # all outputs
        self.state.outputs = self.niri.get_outputs()
        # active window state (with output)
        output = self.state.active_output.name
        if self.state.active_window is not None:
            self.state.update_window_output(self.state.active_window.id, output)

    def _setup_state_pipelines(self):
        # Pipeline Windows*: update state
        self.events.pipe(
            of_type(WindowsChanged, WindowOpenedOrChanged, WindowClosed),
            ops.map(lambda e: self.state.update_windows(e)),
        ).subscribe(
            on_next=lambda window_ids: logger.info(f"State updated for windows: {window_ids}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Pipeline: Workspace activated -> active window tracking
        self.events.pipe(
            of_type(WindowFocusChanged),
            ops.map(lambda e: self._track_active_window(cast(WindowFocusChanged, e))),
        ).subscribe(
            on_next=lambda window: logger.info(f"Active window: {window}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Pipeline: Workspace activated -> active output tracking
        self.events.pipe(
            of_type(WorkspaceActivated),
            ops.map(lambda e: self._track_active_output(cast(WorkspaceActivated, e))),
        ).subscribe(
            on_next=lambda monitor: logger.info(f"Active monitor: {monitor}"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

    def _setup_pipelines(self):
        # Pipeline: window events -> output changed detection
        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.map(lambda e: self._detect_monitor_switch(cast(WindowOpenedOrChanged, e))),
            ops.filter(lambda e: e is not None),
        ).subscribe(
            on_next=lambda e: self.events.on_next(e),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Pipeline: window events -> fullscreen detection
        self.events.pipe(
            of_type(WindowLayoutsChanged),
            ops.debounce(
                0.1
            ),
            # debounce, WindowLayoutsChanged will be triggered multiple times for fullscreen window switch to other monitor
            ops.map(lambda e: self._detect_fullscreen_switch(cast(WindowLayoutsChanged, e))),
            ops.filter(lambda e: e is not None),
        ).subscribe(
            on_next=lambda e: self.events.on_next(e),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Print infos
        self.events.pipe(
            ops.filter(lambda e: isinstance(e, VnrWindowChangedMonitor)),
        ).subscribe(
            on_next=lambda e: logger.info(f"Output switched from {e.old_output} to {e.new_output}"),
        )
        self.events.pipe(
            ops.filter(lambda e: isinstance(e, VnrWindowFullscreenOpened) | isinstance(e, VnrWindowFullscreenClosed)),
        ).subscribe(
            on_next=lambda e: logger.info(f"{e.__class__.__name__} = {e.window.id} in {e.output}"),
        )

        # Burst detection test
        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.buffer_with_time(timespan=timedelta(seconds=1)),
            ops.filter(lambda events: len(events) > 3),
        ).subscribe(
            on_next=lambda events: logger.warning(f"Burst detected: {len(events)} windows in 1 sec"),
            on_error=lambda e: logger.error(f"Error: {e}"),
        )

        # Pipeline 4: Debounce - nur letzte Änderung innerhalb 500ms
        # self.events.pipe(
        #    ops.filter(lambda e: isinstance(e, WindowOpenedOrChanged)),
        #    ops.debounce(0.5),  # 500ms debounce
        # ).subscribe(
        #    on_next=lambda e: logger.info(f"Stable window state: {e.window.title}"),
        #    on_error=lambda e: logger.error(f"Error: {e}")
        # )

    def register_rule(self, rule: RuleConfig) -> None:
        filter_ops: list[Callable[[Observable[Any]], Observable[Any]]] = [
            ops.filter(lambda e, f=f: f.predicate(e, self.state)) for f in rule.filters
        ]

        def execute_all(event: AnyEvent) -> None:
            for action in rule.actions:
                action.execute(event, self.niri)

        self.events.pipe(of_type(rule.event_type), *filter_ops).subscribe(
            on_next=execute_all, on_error=lambda e: logger.error(f"Rule error: {e}")
        )

    def register_sequence_rule(self, rule: SequenceRuleConfig):
        def execute_all(buf):
            for a in rule.actions:
                a.execute(buf[-1].value, self.niri)

        self.events.pipe(
            of_type(rule.steps[0].event_type),
            ops.timestamp(),
            ops.buffer_with_count(count=len(rule.steps), skip=1),
            ops.filter(self._make_matcher(rule.steps, rule.within_seconds)),
        ).subscribe(
            on_next=execute_all,
            on_error=lambda e: logger.error(f"Sequence rule error: {e}")
        )

    def register_loose_sequence(self, rule: SequenceRuleConfig) -> None:
        from dataclasses import dataclass, field as dc_field
        from datetime import datetime

        @dataclass
        class MatchState:
            step: int = 0
            start_time: Optional[datetime] = None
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
                new_collected = current_collected + [stamped]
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
                else:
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

    def process_niri_event(self, event: NiriEvent):
        """Process NiriEvents"""
        try:
            logger.debug(f"Event: {event.name}")
            self.events.on_next(event)
        except Exception as e:
            logger.error(f"Error processing event: {e}")

    def _make_matcher(self, steps: list[SequenceStep], within: float):
        def _match(buf: list) -> bool:
            events = [e.value for e in buf]
            elapsed = (buf[-1].timestamp - buf[0].timestamp).total_seconds()
            if elapsed > within:
                return False
            for e, step in zip(events, steps):
                if not isinstance(e, step.event_type):
                    return False
                if not all(f.predicate(e, self.state) for f in step.filters):
                    return False
                for action in step.actions:
                    action.execute(e, self.niri)
            return True

        return _match

    def _track_active_window(self, event: WindowFocusChanged):
        """Track active window and safe to state"""
        try:
            if event.id is not None:
                self.state.active_window = self.niri.get_focused_window()
                output = self.niri.get_focused_output().name
                self.state.update_window_output(event.id, output)
            else:
                self.state.active_window = None
        except Exception as e:
            logger.error(f"Error tracking window: {e}")
        return event.id

    def _track_active_output(self, event: WorkspaceActivated) -> str:
        """Workspace activated -> get output"""
        try:
            output = self.niri.get_focused_output()
            self.state.active_output = output
            return output.name
        except Exception as e:
            logger.error(f"Error tracking monitor: {e}")

        return "unknown"

    def _detect_monitor_switch(self, event: WindowOpenedOrChanged) -> Optional[VnrWindowChangedMonitor]:
        """Detect if window has changed output"""
        window_id = event.window.id
        current_output = self.niri.get_focused_output().name

        old_output = self.state.get_window_state(window_id).output
        self.state.update_window_output(window_id, current_output)

        if old_output and old_output != current_output:
            return VnrWindowChangedMonitor(window_id=window_id, old_output=old_output, new_output=current_output)
        return None

    def _detect_fullscreen_switch(
            self, event: WindowLayoutsChanged
    ) -> Optional[VnrWindowFullscreenOpened | VnrWindowFullscreenClosed]:
        """Detect if window has switched to fullscreen (or left fullscreen)"""
        active_window = self.state.active_window
        active_output = self.state.active_output
        if not active_window or not active_output or not active_output.logical:
            return None
        layout = next((layout for wid, layout in event.changes if wid == active_window.id), None)
        output_size = (active_output.logical.width, active_output.logical.height)
        if layout:
            if layout.window_size == output_size:
                self.state.update_window_fullscreen(active_window.id, True)
                return VnrWindowFullscreenOpened(window=active_window, output=active_output.name)
            elif self.state.get_window_state(active_window.id).is_fullscreen:
                self.state.update_window_fullscreen(active_window.id, False)
                return VnrWindowFullscreenClosed(window=active_window, output=active_output.name)
        return None
