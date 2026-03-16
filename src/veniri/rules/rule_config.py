from niripy.events import NiriEvent
from pydantic import BaseModel

from veniri.rules.filter import Filter
from veniri.veniri_events import VeniriEvent
from veniri.rules.actions import Action


EVENT_NAME_TO_TYPE = {cls.__name__: cls for cls in NiriEvent.__subclasses__() + VeniriEvent.__subclasses__()}


class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filters: list[Filter]


