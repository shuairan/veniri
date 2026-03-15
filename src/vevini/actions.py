from abc import abstractmethod
from typing import Literal, Callable, TypeVar

from pydantic import BaseModel

from src.vevini.EventProcessor import VvnWindowChangedOutput, VeviniEvent
from src.vevini.niri.events import NiriEvent

AnyEvent = NiriEvent | VeviniEvent
T = TypeVar('T', bound=AnyEvent)

class Action(BaseModel):
    @abstractmethod
    def bind(self, niri, outputs_config) -> Callable[[AnyEvent], None]:
        pass

class ApplyDefaultColumnWidthAction(BaseModel):
    type: Literal["apply-default-column-width"]

    @staticmethod
    def bind(niri, outputs_config) -> Callable[[T], None]:
        def execute(event: VvnWindowChangedOutput) -> None:
            output_name = event.new_output
            config = outputs_config.get(output_name)
            if config is None:
                return
            size_change = {"SetProportion": config.default_column_width*100}
            niri.action("set-column-width", change=size_change)

        return execute

