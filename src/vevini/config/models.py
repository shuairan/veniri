from typing import Literal, Annotated

from pydantic import BaseModel, RootModel, Field

from src.vevini.actions import ApplyDefaultColumnWidthAction

EventName = Literal[
    "window-output-changed",
    "window-opened",
    "window-focused",
]

Action = Annotated[
    ApplyDefaultColumnWidthAction,
    Field(discriminator="type")
]

class RuleConfig(BaseModel):
    event: EventName
    actions: list[Action]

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
