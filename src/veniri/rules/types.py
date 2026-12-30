from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict


if TYPE_CHECKING:
    from niripy import Instance

    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


class Action(ABC, BaseModel):
    model_config = ConfigDict(extra="forbid")

    @property
    def name(self) -> str:
        return type(self).__name__

    def __str__(self) -> str:
        return self.name

    @abstractmethod
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        pass

    def supports_event_type(self, event_type: type[AnyEvent]) -> bool:
        return issubclass(event_type, self.supported_events())

    def validate_for_event(self, event_type: type[AnyEvent]) -> None:
        """Raise ValueError at config load time if the action can't work with this event."""
        if not self.supports_event_type(event_type):
            supported = ", ".join(t.__name__ for t in self.supported_events())
            raise ValueError(
                f"Action '{self.name}' does not support event '{event_type.__name__}'. Supported: {supported}",
            )

    @abstractmethod
    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        pass


class Matcher(ABC):
    """Checks whether a single param=value pair matches an event."""

    @abstractmethod
    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        """Return True if the event satisfies param=value."""

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        """Raise ValueError at config load time if param=value makes no sense for event_type."""
