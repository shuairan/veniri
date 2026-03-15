from niripy.events import NiriEvent
from niripy.models import Timestamp, Window
from pydantic import BaseModel

class VeviniEvent(BaseModel):
    pass

AnyEvent = NiriEvent | VeviniEvent

class VvnWindowChangedMonitor(VeviniEvent):
    window_id: int
    old_output: str
    new_output: str
    timestamp: Timestamp

class VvnWindowFullscreenOpened(VeviniEvent):
    window: Window
    output: str

class VvnWindowFullscreenClosed(VeviniEvent):
    window: Window
    output: str