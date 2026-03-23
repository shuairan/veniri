from __future__ import annotations

from typing import Any

from niripy.events import NiriEvent
from pydantic import BaseModel, ValidationInfo, field_validator, model_validator

from veniri.rules.actions import Action  # noqa: TC001 (Pydantic needs runtime access)
from veniri.rules.filter import FilterDirective, FilterSet, validate_filter_set
from veniri.rules.registry import ACTION_REGISTRY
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
        if "params" in action_cls.model_fields:
            kwargs["params"] = props
        else:
            kwargs.update(props)
    args = raw.get("args", [])
    if args:
        kwargs["cmd"] = args[0]
    if context:
        kwargs |= {k: context[k] for k in action_cls.model_fields if k in context}
    return action_cls.model_validate(kwargs)


def _resolve_filter_directives(v: Any) -> list[FilterDirective]:
    """Accept a list of dicts (from KDL transformer) or already-resolved FilterDirectives."""
    if v is None:
        return []
    return [FilterDirective(params=item) if isinstance(item, dict) else item for item in v]


def _resolve_filter_set(matches: Any, excludes: Any) -> FilterSet:
    return FilterSet(
        matches=_resolve_filter_directives(matches),
        excludes=_resolve_filter_directives(excludes),
    )


# ---------------------------------------------------------------------------
# Reusable validators
# ---------------------------------------------------------------------------

def _validate_event_type(v: Any) -> type[AnyEvent]:
    return _resolve_event_type(v)


def _validate_actions(v: Any, info: ValidationInfo) -> list[Action]:
    context = info.context if info else None
    return [_resolve_action(item, context) for item in (v or [])]


def _validate_filter_directives(v: Any) -> list[FilterDirective]:
    return _resolve_filter_directives(v)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class RuleConfig(BaseModel):
    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filter: FilterSet = FilterSet()

    _validate_event_type = field_validator("event_type", mode="before")(_validate_event_type)
    _validate_actions = field_validator("actions", mode="before")(_validate_actions)

    @model_validator(mode="before")
    @classmethod
    def assemble_filter_set(cls, data: Any) -> Any:
        if isinstance(data, dict) and "filter" not in data:
            data["filter"] = _resolve_filter_set(
                data.pop("matches", None),
                data.pop("excludes", None),
            )
        return data

    @model_validator(mode="after")
    def validate_rule(self) -> RuleConfig:
        for action in self.actions:
            if not action.supports_event_type(self.event_type):
                supported = [t.__name__ for t in action.supported_events()]
                raise ValueError(
                    f"Action '{action.name}' does not support event "
                    f"'{self.event_type.__name__}'. Supported: {supported}",
                )
        validate_filter_set(self.filter, self.event_type)
        return self


class SequenceStep(BaseModel):
    event_type: type[AnyEvent]
    filter: FilterSet = FilterSet()
    actions: list[Action]

    _validate_event_type = field_validator("event_type", mode="before")(_validate_event_type)
    _validate_actions = field_validator("actions", mode="before")(_validate_actions)

    @model_validator(mode="before")
    @classmethod
    def assemble_filter_set(cls, data: Any) -> Any:
        if isinstance(data, dict) and "filter" not in data:
            data["filter"] = _resolve_filter_set(
                data.pop("matches", None),
                data.pop("excludes", None),
            )
        return data

    @model_validator(mode="after")
    def validate_step(self) -> SequenceStep:
        validate_filter_set(self.filter, self.event_type)
        return self


class SequenceRuleConfig(BaseModel):
    name: str | None = None
    steps: list[SequenceStep]
    within_seconds: float | None = None
    strict: bool = False
    actions: list[Action]
    break_on: list[type[AnyEvent]] = []

    _validate_actions = field_validator("actions", mode="before")(_validate_actions)

    @field_validator("break_on", mode="before")
    @classmethod
    def _validate_break_on(cls, v: Any) -> list[type[AnyEvent]]:
        return [_resolve_event_type(item) for item in (v or [])]
