from niripy.events import NiriEvent
from pydantic import BaseModel, RootModel

from veniri.filter import Filter
from veniri.veniri_events import VeniriEvent
from veniri.actions import Action


EVENT_NAME_TO_TYPE = {cls.__name__: cls for cls in NiriEvent.__subclasses__() + VeniriEvent.__subclasses__()}


class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filters: list[Filter]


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
