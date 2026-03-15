import re
from typing import Annotated

from pydantic import BaseModel, RootModel, Field, model_validator

from src.vevini.vvn_events import VeviniEvent
from src.vevini.actions import ApplyDefaultColumnWidthAction, Action
from src.vevini.niri.events import NiriEvent


def pascal_to_kebab(name: str) -> str:
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()

EVENT_NAME_TO_TYPE = {
    pascal_to_kebab(cls.__name__): cls
    for cls in NiriEvent.__subclasses__() + VeviniEvent.__subclasses__()
}

class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeviniEvent]
    actions: list[Action]

class OutputConfig(BaseModel):
    default_column_width: float

class OutputsConfig(RootModel[dict[str, OutputConfig]]):

    def __getitem__(self, output_name: str) -> OutputConfig:
        return self.root[output_name]

    def get(self, output_name: str) -> OutputConfig | None:
        return self.root.get(output_name)

    def __iter__(self):
        return iter(self.root)

    def items(self):
        return self.root.items()
