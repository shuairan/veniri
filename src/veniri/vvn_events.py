from niripy.events import NiriEvent
from niripy.models import Window
from pydantic import BaseModel


class veniriEvent(BaseModel):
    pass


AnyEvent = NiriEvent | veniriEvent


class VvnWindowChangedMonitor(veniriEvent):
    window_id: int
    old_output: str
    new_output: str


class VvnWindowFullscreenOpened(veniriEvent):
    window: Window
    output: str


class VvnWindowFullscreenClosed(veniriEvent):
    window: Window
    output: str
