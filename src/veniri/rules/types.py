from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, computed_field


if TYPE_CHECKING:
    from niripy import Instance

    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


class EventSupportMixin(ABC, BaseModel):
    @computed_field
    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        pass

    def supports_event_type(self, event_type: type[AnyEvent]) -> bool:
        return any(issubclass(event_type, supported) for supported in self.supported_events())


class Action(EventSupportMixin, ABC):
    @abstractmethod
    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        pass


class Matcher(ABC):
    """Checks whether a single param=value pair matches an event."""

    @abstractmethod
    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        """Return True if the event satisfies param=value."""

    def validate_param(self, param: str, event_type: type[AnyEvent]) -> None:
        """Validate at config load time that param is valid for event_type.

        Override to perform validation. Default: no-op (accepts everything).
        """
