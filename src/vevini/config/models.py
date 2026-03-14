import re
from typing import Annotated

from pydantic import BaseModel, RootModel, Field, model_validator

from src.vevini.EventProcessor import VeviniEvent
from src.vevini.actions import ApplyDefaultColumnWidthAction
from src.vevini.niri.events import NiriEvent


def pascal_to_kebab(name: str) -> str:
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()

EVENT_NAME_TO_TYPE = {
    pascal_to_kebab(cls.__name__): cls
    for cls in NiriEvent.__subclasses__() + VeviniEvent.__subclasses__()
}

Action = Annotated[
    ApplyDefaultColumnWidthAction,
    Field(discriminator="type")
]

class RuleConfig(BaseModel):
    event: str
    actions: list[Action]
    event_type: type[NiriEvent | VeviniEvent] = Field(default=None, exclude=True, init=False)

    @model_validator(mode="after")
    def resolve_event_type(self) -> "RuleConfig":
        event_type = EVENT_NAME_TO_TYPE.get(self.event)
        if event_type is None:
            raise ValueError(f"Unknown event '{self.event}', known: {list(EVENT_NAME_TO_TYPE.keys())}")
        self.event_type = event_type
        return self

class OutputConfig(BaseModel):
    default_column_width: float  # proportion, z.B. 0.5

class OutputsConfig(RootModel[dict[str, OutputConfig]]):

    def __getitem__(self, output_name: str) -> OutputConfig:
        return self.root[output_name]

    def get(self, output_name: str) -> OutputConfig | None:
        return self.root.get(output_name)

    def __iter__(self):
        return iter(self.root)

    def items(self):
        return self.root.items()
