from abc import ABC, abstractmethod

from niripy import Instance
from pydantic import BaseModel, computed_field

from veniri.StateTracker import StateTracker
from veniri.config.config_loader import OutputsConfig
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
    def execute(self, event: AnyEvent, niri: Instance, config: OutputsConfig) -> None:
        pass

class Filter(EventSupportMixin, ABC):
    @abstractmethod
    def predicate(self, event: AnyEvent, state: StateTracker) -> bool:
        pass