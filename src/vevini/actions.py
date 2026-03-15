from abc import abstractmethod, ABC
from typing import Literal, Callable, TypeVar

from pydantic import BaseModel, computed_field

from src.vevini.vvn_events import AnyEvent, VvnWindowChangedOutput

T = TypeVar('T', bound=AnyEvent)

class Action(ABC, BaseModel):
    @computed_field
    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        pass

    @abstractmethod
    def bind(self, niri, outputs_config) -> Callable[[AnyEvent], None]:
        pass

class ApplyDefaultColumnWidthAction(Action):
    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VvnWindowChangedOutput,)

    def bind(self, niri, outputs_config) -> Callable[[T], None]:
        def execute(event: VvnWindowChangedOutput) -> None:
            output_name = event.new_output
            config = outputs_config.get(output_name)
            if config is None:
                return
            size_change = {"SetProportion": config.default_column_width*100}
            niri.action("set-column-width", change=size_change)

        return execute

class NiriCmd(Action):
    cmd: str

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (AnyEvent,)

    def bind(self, niri, outputs_config) -> Callable[[T], None]:
        def execute(event: AnyEvent) -> None:
            niri.action(self.cmd)
        return execute