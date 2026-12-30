from niripy.events import (
    NiriEvent,
    WindowClosed,
    WindowFocusChanged,
    WindowFocusTimestampChanged,
    WindowUrgencyChanged,
)
from niripy.models import Window
from pydantic import BaseModel


def _fmt_window(w: Window) -> str:
    return f"id={w.id} app-id={w.app_id or '?'}"


class VeniriEvent(BaseModel):
    def __str__(self) -> str:
        parts = [type(self).__name__]
        window: Window | None = getattr(self, "window", None)
        if window is not None:
            parts.append(_fmt_window(window))
        output: str | None = getattr(self, "output", None)
        if output is not None:
            parts.append(f"output={output}")
        return " ".join(parts)


AnyEvent = NiriEvent | VeniriEvent

# niri events whose id field is a window id. Other events use id for workspaces.
_WINDOW_ID_EVENTS = (WindowClosed, WindowFocusChanged, WindowFocusTimestampChanged, WindowUrgencyChanged)


def has_window(event_type: type[AnyEvent]) -> bool:
    """Whether events of this type belong to a single window."""
    return issubclass(event_type, _WINDOW_ID_EVENTS) or "window" in event_type.model_fields


def get_window_id(event: AnyEvent) -> int | None:
    if isinstance(event, _WINDOW_ID_EVENTS):
        return event.id
    window = getattr(event, "window", None)
    return None if window is None else window.id


class VnrWindowOpened(VeniriEvent):
    window: Window


class VnrWindowFocused(VeniriEvent):
    window: Window
    output: str
    previous_window: Window | None = None


class VnrWindowChangedMonitor(VeniriEvent):
    window: Window
    old_output: str
    new_output: str

    def __str__(self) -> str:
        return f"VnrWindowChangedMonitor {_fmt_window(self.window)} [{self.old_output}] → [{self.new_output}]"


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

    def __str__(self) -> str:
        return f"VnrColumnStackFormed output={self.output}"

    def fmt_neighbors(self) -> str:
        return ", ".join(_fmt_window(w) for w in self.windows)


class VnrWindowExpelledFromColumnStack(VeniriEvent):
    window: Window
    former_neighbors: list[Window]
    output: str


class VnrWindowExpelledToFullscreen(VeniriEvent):
    window: Window
    former_neighbors: list[Window]
    column_position: int
    output: str
