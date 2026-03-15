from niripy.models import Timestamp, Window
from pydantic import BaseModel

from src.vevini.niri.events import NiriEvent

class VeviniEvent(BaseModel):
    pass

AnyEvent = NiriEvent | VeviniEvent

class VvnWindowChangedOutput(VeviniEvent):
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