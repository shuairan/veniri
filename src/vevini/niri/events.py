from datetime import datetime, timezone
from typing import Optional, Any

from niripy.models import Workspace, Window, WindowLayout, KeyboardLayouts
from pydantic import BaseModel, Field, computed_field


###
class NiriTimestamp(BaseModel):
    secs: int
    nanos: int

    @property
    def as_datetime(self) -> datetime:
        return datetime.fromtimestamp(self.secs, tz=timezone.utc)

###

class NiriEvent(BaseModel):
    @computed_field
    @property
    def name(self) -> str:
        return self.__class__.__name__

###

class WorkspacesChanged(NiriEvent):
    workspaces: list[Workspace]

class WorkspaceUrgencyChanged(NiriEvent):
    id: int
    urgent: bool

class WorkspaceActivated(NiriEvent):
    id: int
    focused: bool

class WorkspaceActiveWindowChanged(NiriEvent):
    workspace_id: int
    active_window_id: Optional[int]

class WindowsChanged(NiriEvent):
    windows: list[Window]

class WindowOpenedOrChanged(NiriEvent):
    window: Window

class WindowClosed(NiriEvent):
    id: int

class WindowFocusChanged(NiriEvent):
    id: Optional[int]

class WindowFocusTimestampChanged(NiriEvent):
    id: int
    focus_timestamp: Optional[NiriTimestamp]

class WindowUrgencyChanged(NiriEvent):
    id: int
    urgent: bool

class WindowLayoutsChanged(NiriEvent):
    changes: list[tuple[int, WindowLayout]]

class KeyboardLayoutsChanged(NiriEvent):
    keyboard_layouts: KeyboardLayouts

class KeyboardLayoutSwitched(NiriEvent):
    idx: int

class OverviewOpenedOrClosed(NiriEvent):
    is_open: bool

class ConfigLoaded(NiriEvent):
    failed: bool

class ScreenshotCaptured(NiriEvent):
    path: Optional[str]

###

class UnknownEvent(NiriEvent):
    event_type: str
    data: Any

_EVENT_REGISTRY: dict[str, type[NiriEvent]] = {
    cls.__name__: cls
    for cls in NiriEvent.__subclasses__()
    if cls is not UnknownEvent
}

class EventError(Exception):
    pass


def parse_event(data: dict) -> NiriEvent:
    if not isinstance(data, dict) or len(data) != 1:
        raise EventError(f"Unknown event format: {data!r}")

    event_type, payload = next(iter(data.items()))

    cls = _EVENT_REGISTRY.get(event_type)
    if cls is None:
        return UnknownEvent(event_type=event_type, data=payload)

    if payload is None:
        payload = {}

    return cls.model_validate(payload, context={'instance': None})
