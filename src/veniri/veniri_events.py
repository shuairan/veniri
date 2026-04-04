from niripy.events import NiriEvent
from niripy.models import Window
from pydantic import BaseModel


class VeniriEvent(BaseModel):
    pass


AnyEvent = NiriEvent | VeniriEvent


class VnrWindowOpened(VeniriEvent):
    window: Window


class VnrWindowFocused(VeniriEvent):
    window: Window
    output: str


class VnrWindowChangedMonitor(VeniriEvent):
    window: Window
    old_output: str
    new_output: str


class VnrWindowFullscreenOpened(VeniriEvent):
    window: Window
    output: str


class VnrWindowFullscreenClosed(VeniriEvent):
    window: Window
    output: str


class VnrColumnStackFormed(VeniriEvent):
    column_index: int
    windows: list[Window]
    output: str


class VnrWindowExpelledFromColumnStack(VeniriEvent):
    window: Window
    former_neighbors: list[Window]
    output: str


class VnrWindowExpelledToFullscreen(VeniriEvent):
    window: Window
    former_neighbors: list[Window]
    column_position: int
    output: str
