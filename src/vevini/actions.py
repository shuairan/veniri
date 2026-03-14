from abc import abstractmethod
from typing import Literal, Callable

from pydantic import BaseModel

from src.vevini.EventProcessor import WindowOutputChanged, VeviniEvent
from src.vevini.niri.events import NiriEvent

AnyEvent = NiriEvent | VeviniEvent

class Action(BaseModel):
    @abstractmethod
    def bind(self, niri, outputs_config) -> Callable[[AnyEvent], None]:
        pass

class ApplyDefaultColumnWidthAction(BaseModel):
    type: Literal["apply-default-column-width"]

    @staticmethod
    def bind(niri, outputs_config) -> Callable[[AnyEvent], None]:
        def execute(event):
            if isinstance(event, WindowOutputChanged):
                output_name = event.new_output
            else:
                output_name = niri.get_focused_output().name

            config = outputs_config.get(output_name)
            if config is None:
                return

            size_change = {"SetProportion": config.default_column_width*100}
            niri.action("set-column-width", change=size_change)

        return execute

