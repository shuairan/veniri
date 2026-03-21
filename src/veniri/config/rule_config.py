from typing import Any

from niripy.events import NiriEvent
from pydantic import BaseModel, ValidationInfo, field_validator, model_validator

from veniri.rules.actions import Action
from veniri.rules.filter import Filter
from veniri.rules.registry import ACTION_REGISTRY, FILTER_REGISTRY
from veniri.veniri_events import AnyEvent, VeniriEvent


EVENT_NAME_TO_TYPE: dict[str, type[AnyEvent]] = {
    cls.__name__: cls for cls in NiriEvent.__subclasses__() + VeniriEvent.__subclasses__()
}


# ---------------------------------------------------------------------------
# Shared resolution helpers  (dict → model instance)
# ---------------------------------------------------------------------------

def _resolve_event_type(v: Any) -> type[AnyEvent]:
    """Accept a string event name or an already-resolved type."""
    if isinstance(v, str):
        event_type = EVENT_NAME_TO_TYPE.get(v)
        if event_type is None:
            msg = f"Unknown event '{v}', known: {list(EVENT_NAME_TO_TYPE.keys())}"
            raise ValueError(msg)
        return event_type
    return v


def _resolve_action(raw: Any, context: dict[str, Any] | None = None) -> Action:
    """Accept a raw dict (from KDL transformer) or an already-resolved Action."""
    if not isinstance(raw, dict):
        return raw
    action_cls = ACTION_REGISTRY.get(raw["name"])
    if action_cls is None:
        msg = f"Unknown action '{raw['name']}', known: {list(ACTION_REGISTRY.keys())}"
        raise ValueError(msg)
    kwargs: dict[str, Any] = {}
    props = raw.get("props", {})
    if props:
        kwargs["params"] = props
    args = raw.get("args", [])
    if args:
        kwargs["cmd"] = args[0]
    if context:
        kwargs |= {k: context[k] for k in action_cls.model_fields if k in context}
    return action_cls.model_validate(kwargs)


def _resolve_filter(raw: Any) -> Filter:
    """Accept a raw dict (from KDL transformer) or an already-resolved Filter."""
    if not isinstance(raw, dict):
        return raw
    filter_cls = FILTER_REGISTRY.get(raw["name"])
    if filter_cls is None:
        msg = f"Unknown filter '{raw['name']}', known: {list(FILTER_REGISTRY.keys())}"
        raise ValueError(msg)
    kwargs: dict[str, Any] = {}
    props = raw.get("props", {})
    if props:
        kwargs["params"] = props
    return filter_cls.model_validate(kwargs)


# ---------------------------------------------------------------------------
# Reusable validators
# ---------------------------------------------------------------------------

def _validate_event_type(v: Any) -> type[AnyEvent]:
    return _resolve_event_type(v)


def _validate_actions(v: Any, info: ValidationInfo) -> list[Action]:
    context = info.context if info else None
    return [_resolve_action(item, context) for item in (v or [])]


def _validate_filters(v: Any) -> list[Filter]:
    return [_resolve_filter(item) for item in (v or [])]


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filters: list[Filter]

    _validate_event_type = field_validator("event_type", mode="before")(_validate_event_type)
    _validate_actions = field_validator("actions", mode="before")(_validate_actions)
    _validate_filters = field_validator("filters", mode="before")(_validate_filters)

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

    _validate_event_type = field_validator("event_type", mode="before")(_validate_event_type)
    _validate_actions = field_validator("actions", mode="before")(_validate_actions)
    _validate_filters = field_validator("filters", mode="before")(_validate_filters)


class SequenceRuleConfig(BaseModel):
    steps: list[SequenceStep]
    within_seconds: float
    allow_gaps: bool = False
    actions: list[Action]

    _validate_actions = field_validator("actions", mode="before")(_validate_actions)
