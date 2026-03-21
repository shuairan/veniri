from niripy.events import NiriEvent
from pydantic import BaseModel, model_validator

from veniri.rules.actions import Action
from veniri.rules.filter import Filter
from veniri.veniri_events import AnyEvent, VeniriEvent


EVENT_NAME_TO_TYPE = {cls.__name__: cls for cls in NiriEvent.__subclasses__() + VeniriEvent.__subclasses__()}


class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filters: list[Filter]

    @model_validator(mode="after")
    def validate_actions_and_filters(self) -> "RuleConfig":
        for action in self.actions:
            if not action.supports_event_type(self.event_type):
                supported = [t.__name__ for t in action.supported_events()]
                raise ValueError(
                    f"Action '{action.name}' does not support event "
                    f"'{self.event_type.__name__}'. Supported: {supported}",
                )

        for f in self.filters:
            if not f.supports_event_type(self.event_type):
                supported = [t.__name__ for t in f.supported_events()]
                raise ValueError(
                    f"Filter '{f.name}' does not support event "
                    f"'{self.event_type.__name__}'. Supported: {supported}",
                )
        return self


class SequenceStep(BaseModel):
    event_type: type[AnyEvent]
    filters: list[Filter]
    actions: list[Action]


class SequenceRuleConfig(BaseModel):
    steps: list[SequenceStep]
    within_seconds: float
    allow_gaps: bool = False
    actions: list[Action]
