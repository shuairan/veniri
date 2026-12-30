from __future__ import annotations

from typing import Any

from niripy.events import NiriEvent
from pydantic import BaseModel, ValidationInfo, field_validator, model_validator

from veniri.rules.actions import Action  # noqa: TC001 (Pydantic needs runtime access)
from veniri.rules.filter import FilterDirective, FilterSet, validate_filter_set
from veniri.rules.registry import ACTION_REGISTRY
from veniri.veniri_events import AnyEvent, VeniriEvent, has_window


EVENT_NAME_TO_TYPE: dict[str, type[AnyEvent]] = {
    cls.__name__: cls for cls in NiriEvent.__subclasses__() + VeniriEvent.__subclasses__()
}


def _resolve_event_type(v: Any) -> type[AnyEvent]:
    """Accept a string event name or an already-resolved type."""
    if isinstance(v, str):
        event_type = EVENT_NAME_TO_TYPE.get(v)
        if event_type is None:
            raise ValueError(f"Unknown event '{v}', known: {', '.join(EVENT_NAME_TO_TYPE)}")
        return event_type
    return v


def _resolve_action(raw: Any, context: dict[str, Any] | None = None) -> Action:
    """Accept a raw dict (from KDL transformer) or an already-resolved Action."""
    if not isinstance(raw, dict):
        return raw
    action_cls = ACTION_REGISTRY.get(raw["name"])
    if action_cls is None:
        raise ValueError(f"Unknown action '{raw['name']}', known: {', '.join(ACTION_REGISTRY)}")
    props = raw.get("props", {})
    kwargs: dict[str, Any] = {"params": props} if "params" in action_cls.model_fields else dict(props)
    args = raw.get("args", [])
    if len(args) > 1:
        raise ValueError(f"'{raw['name']}' takes at most one argument, got {len(args)}")
    if args:
        kwargs["cmd"] = args[0]
    if context:
        kwargs |= {k: context[k] for k in action_cls.model_fields if k in context}
    return action_cls.model_validate(kwargs)


def _resolve_filter_directives(v: Any) -> list[FilterDirective]:
    return [FilterDirective(params=item) if isinstance(item, dict) else item for item in v or []]


def _resolve_actions(v: Any, info: ValidationInfo) -> list[Action]:
    return [_resolve_action(item, info.context) for item in v or []]


def _check_actions_support(actions: list[Action], event_type: type[AnyEvent]) -> None:
    for action in actions:
        if not action.supports_event_type(event_type):
            supported = ", ".join(t.__name__ for t in action.supported_events())
            raise ValueError(
                f"Action '{action.name}' does not support event '{event_type.__name__}'. Supported: {supported}",
            )


class RuleConfig(BaseModel):
    """An event with filters and actions: a rule, or one step of a sequence."""

    event_type: type[NiriEvent | VeniriEvent]
    actions: list[Action]
    filter: FilterSet = FilterSet()

    _resolve_event_type = field_validator("event_type", mode="before")(_resolve_event_type)
    _resolve_actions = field_validator("actions", mode="before")(_resolve_actions)

    @model_validator(mode="before")
    @classmethod
    def assemble_filter_set(cls, data: Any) -> Any:
        if isinstance(data, dict) and "filter" not in data:
            data["filter"] = FilterSet(
                matches=_resolve_filter_directives(data.pop("matches", None)),
                excludes=_resolve_filter_directives(data.pop("excludes", None)),
            )
        return data

    @model_validator(mode="after")
    def validate_rule(self) -> RuleConfig:
        _check_actions_support(self.actions, self.event_type)
        validate_filter_set(self.filter, self.event_type)
        return self


class SequenceStep(RuleConfig):
    pass


class SequenceRuleConfig(BaseModel):
    name: str | None = None
    steps: list[SequenceStep]
    within_seconds: float | None = None
    strict: bool = False
    same_window: bool = False
    actions: list[Action]
    break_on: list[type[AnyEvent]] = []

    _resolve_actions = field_validator("actions", mode="before")(_resolve_actions)

    @field_validator("break_on", mode="before")
    @classmethod
    def _resolve_break_on(cls, v: Any) -> list[type[AnyEvent]]:
        return [_resolve_event_type(item) for item in v or []]

    @model_validator(mode="after")
    def validate_sequence(self) -> SequenceRuleConfig:
        if not self.steps:
            raise ValueError("sequence needs at least one 'on' step")
        if self.same_window:
            for step in self.steps:
                if not has_window(step.event_type):
                    raise ValueError(
                        f"same-window: event '{step.event_type.__name__}' does not belong to a single window",
                    )
        # Final actions receive the event of the last step.
        _check_actions_support(self.actions, self.steps[-1].event_type)
        return self
