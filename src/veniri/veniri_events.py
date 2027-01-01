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


class VnrConfigLoaded(VeniriEvent):
    """veniri reloaded its own config after a change, or rejected it."""

    failed: bool
    error: str | None = None

    def __str__(self) -> str:
        return f"VnrConfigLoaded failed={str(self.failed).lower()}"


class VnrWindowOpened(VeniriEvent):
    """A window was opened for the first time.

    previous_window is the window that was active on the workspace before. None if the new window did
    not become the active one. Unlike focus, this also works while the overview is open.
    """

    window: Window
    output: str
    previous_window: Window | None = None


class VnrWindowFocused(VeniriEvent):
    """A window received focus, also right after it was opened."""

    window: Window
    output: str
    previous_window: Window | None = None


class VnrWindowChangedMonitor(VeniriEvent):
    """A window moved to a different output."""

    window: Window
    old_output: str
    new_output: str

    def __str__(self) -> str:
        return f"VnrWindowChangedMonitor {_fmt_window(self.window)} [{self.old_output}] → [{self.new_output}]"


class VnrWindowFullscreenOpened(VeniriEvent):
    """A window entered fullscreen."""

    window: Window
    output: str


class VnrWindowFullscreenClosed(VeniriEvent):
    """A window left fullscreen or was closed while fullscreen."""

    window: Window
    output: str


class VnrColumnStackFormed(VeniriEvent):
    """A column stack of two or more windows was formed, or a window joined one."""

    column_index: int
    windows: list[Window]
    output: str

    def __str__(self) -> str:
        return f"VnrColumnStackFormed output={self.output}"

    def fmt_neighbors(self) -> str:
        return ", ".join(_fmt_window(w) for w in self.windows)


class VnrWindowExpelledFromColumnStack(VeniriEvent):
    """A window left its column stack."""

    window: Window
    former_neighbors: list[Window]
    output: str


class VnrWindowExpelledToFullscreen(VeniriEvent):
    """A window left a column stack and entered fullscreen."""

    window: Window
    former_neighbors: list[Window]
    column_position: int
    output: str
