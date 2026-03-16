import subprocess
from abc import abstractmethod, ABC

from niripy import Instance
from niripy.instances import ActionCmd
from pydantic import BaseModel, computed_field

from veniri.veniri_events import AnyEvent, VnrWindowChangedMonitor

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from veniri.config_loader import OutputsConfig

class Action(ABC, BaseModel):
    @computed_field
    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        pass

    def supports_event_type(self, event_type: type[AnyEvent]) -> bool:
        return any(issubclass(event_type, supported) for supported in self.supported_events())

    @abstractmethod
    def execute(self, event: AnyEvent, niri: Instance, config: 'OutputsConfig') -> None:
        pass

class ApplyDefaultColumnWidthAction(Action):
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VnrWindowChangedMonitor,)

    def execute(self, event: AnyEvent, niri: Instance, config: 'OutputsConfig') -> None:
        assert isinstance(event, VnrWindowChangedMonitor)
        output_name = event.new_output
        output_config = config.get(output_name)
        if output_config is None:
            return
        size_change = {"SetProportion": output_config.default_column_width * 100}
        niri.action("set-column-width", change=size_change)


class NiriCmd(Action):
    cmd: ActionCmd
    params: dict = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (AnyEvent,)

    def execute(self, event: AnyEvent, niri: Instance, config: 'OutputsConfig') -> None:
        niri.action(self.cmd, **self.params)

class SpawnSh(Action):
    cmd: str
    params: dict = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (AnyEvent,)

    def execute(self, event: AnyEvent, niri: Instance, config: 'OutputsConfig') -> None:
        subprocess.run(["sh", "-c", self.cmd], **self.params)
