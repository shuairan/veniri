from niripy.models import Timestamp
from pydantic import BaseModel
from reactivex import Subject, operators as ops
from datetime import timedelta
from typing import Optional, Callable

from src.vevini.niri.events import WindowOpenedOrChanged, WorkspaceActivated, NiriEvent, WindowFocusChanged

class VeviniEvent(BaseModel):
    pass

class VvnWindowChangedOutput(VeviniEvent):
    window_id: int
    old_output: str
    new_output: str
    timestamp: Timestamp

AnyEvent = NiriEvent | VeviniEvent

# Helper Functions
def of_type(*event_types: type[AnyEvent]):
    return ops.filter(lambda e: isinstance(e, event_types))

def with_app_id(app_id: str):
    return ops.filter(lambda e: hasattr(e, 'window') and e.window.app_id == app_id)

def with_title_containing(text: str):
    return ops.filter(lambda e: hasattr(e, 'window') and text in e.window.title)

def is_focused():
    return ops.filter(lambda e: hasattr(e, 'window') and e.window.is_focused)

def on_workspace(workspace_id: int):
    return ops.filter(lambda e: hasattr(e, 'window') and e.window.workspace_id == workspace_id)


class EventProcessor:
    def __init__(self, niri):
        self.niri = niri
        self.events = Subject()

        # State tracking
        self.window_monitors: dict[int, str] = {}  # window_id -> monitor
        self._init_state()

        self._setup_pipelines()

    def _init_state(self):
        output = self.niri.get_focused_output().name
        active_window = self.niri.get_focused_window().id
        self.window_monitors[active_window] = output

    def _setup_pipelines(self):
        self.events.pipe(
            of_type(WindowFocusChanged),
            ops.map(lambda e: self._track_active_window(e)),
        ).subscribe(
            on_next=lambda window: print(f"Active window: {window}"),
            on_error=lambda e: print(f"Error: {e}")
        )

        # Pipeline 1: Workspace activated -> output tracking
        self.events.pipe(
            of_type(WorkspaceActivated),
            ops.map(lambda e: self._track_active_output(e)),
        ).subscribe(
            on_next=lambda monitor: print(f"Active monitor: {monitor}"),
            on_error=lambda e: print(f"Error: {e}")
        )

        # Pipeline 2: window events -> output changed detection
        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.map(lambda e: self._detect_output_switch(e)),
            ops.filter(lambda e: e is not None),
        ).subscribe(
            on_next=lambda e: self.events.on_next(e),
            on_error=lambda e: print(f"Error: {e}")
        )

        self.events.pipe(
            ops.filter(lambda e: isinstance(e, VvnWindowChangedOutput)),
        ).subscribe(
            on_next=lambda e: print(f"Output switched from {e.old_output} to {e.new_output}"),
        )

        self.events.pipe(
            of_type(WindowOpenedOrChanged),
            ops.buffer_with_time(timespan=timedelta(seconds=1)),
            ops.filter(lambda events: len(events) > 3),
        ).subscribe(
            on_next=lambda events: print(f"Burst detected: {len(events)} windows in 1 sec"),
            on_error=lambda e: print(f"Error: {e}")
        )

        # Pipeline 4: Debounce - nur letzte Änderung innerhalb 500ms
        #self.events.pipe(
        #    ops.filter(lambda e: isinstance(e, WindowOpenedOrChanged)),
        #    ops.debounce(0.5),  # 500ms debounce
        #).subscribe(
        #    on_next=lambda e: print(f"Stable window state: {e.window.title}"),
        #    on_error=lambda e: print(f"Error: {e}")
        #)

    def register_rule(self, event: type[AnyEvent], callback: Callable[[AnyEvent], None]) -> None:
        self.events.pipe(
            of_type(event),
        ).subscribe(
            on_next=callback,
            on_error=lambda e: print(f"Rule error: {e}")
        )

    def _track_active_window(self, event: WindowFocusChanged):
        try:
            output = self.niri.get_focused_output().name
            self.window_monitors[event.id] = output
        except Exception as e:
            print(f"Error tracking window: {e}")
        return event.id

    def _track_active_output(self, event: WorkspaceActivated) -> str:
        """Workspace activated -> get output"""
        try:
            output = self.niri.get_focused_output().name
            self.active_output = output
            return output
        except Exception as e:
            print(f"Error tracking monitor: {e}")

        return "unknown"

    def _detect_output_switch(self, event: WindowOpenedOrChanged) -> Optional[VvnWindowChangedOutput]:
        """Detect if window has changed output"""
        window_id = event.window.id
        current_output = self.niri.get_focused_output().name

        old_output = self.window_monitors.get(window_id)
        self.window_monitors[window_id] = current_output

        if old_output and old_output != current_output:
            return VvnWindowChangedOutput(
                window_id=window_id,
                old_output=old_output,
                new_output=current_output,
                timestamp=event.window.focus_timestamp
            )
        return None

    def process_niri_event(self, event: NiriEvent):
        """Process NiriEvents"""
        try:
            #print(f"{event.name} - {event}")
            print(f"{event.name}")
            self.events.on_next(event)
        except Exception as e:
            print(f"Error processing event: {e}")
