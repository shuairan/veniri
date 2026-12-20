from __future__ import annotations

import logging
import re
import typing
from dataclasses import dataclass, field
from types import UnionType
from typing import TYPE_CHECKING, Any

from niripy.events import WindowOpenedOrChanged
from niripy.models import Window  # noqa: TC002 (Pydantic needs runtime access)
from pydantic import BaseModel

from veniri.rules.types import Matcher
from veniri.veniri_events import VnrWindowOpened


if TYPE_CHECKING:
    from pydantic.fields import FieldInfo

    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


logger = logging.getLogger(__name__)


def _is_string_annotation(annotation: object) -> bool:
    """Detects str, Optional[str] and str | None correctly."""
    if annotation is str:
        return True
    origin = typing.get_origin(annotation)
    if origin is UnionType or origin is typing.Union:
        return str in typing.get_args(annotation)
    return False


def _resolve_match_target(event: object, field_name: str) -> tuple[BaseModel, str] | None:
    """Find the object where *field_name* lives.

    Checks the event itself first, then nested BaseModel fields (e.g. window).
    """
    if isinstance(event, BaseModel) and field_name in type(event).model_fields:
        return event, field_name
    if isinstance(event, BaseModel):
        for fname in type(event).model_fields:
            nested = getattr(event, fname, None)
            if isinstance(nested, BaseModel) and field_name in type(nested).model_fields:
                return nested, field_name
    return None


def _available_fields(event_type: type) -> dict[str, FieldInfo]:
    """All matchable fields of an event type, including those of nested models."""
    if not issubclass(event_type, BaseModel):
        return {}
    fields: dict[str, FieldInfo] = dict(event_type.model_fields)
    for finfo in event_type.model_fields.values():
        for ann in typing.get_args(finfo.annotation) or (finfo.annotation,):
            if isinstance(ann, type) and issubclass(ann, BaseModel) and typing.get_origin(finfo.annotation) is not list:
                fields = {**ann.model_fields, **fields}
    return fields


class ParamMatcher(Matcher):
    """Default matcher: resolves fields from event (or nested models), regex for strings."""

    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        field_name = param.replace("-", "_")
        target = _resolve_match_target(event, field_name)
        if target is None:
            logger.warning(f"unknown field '{param}' in {type(event).__name__}")
            return False

        obj, fname = target
        field: FieldInfo = type(obj).model_fields[fname]
        actual = getattr(obj, fname, None)

        if _is_string_annotation(field.annotation):
            return bool(re.search(str(value), str(actual or "")))
        return actual == value

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        fields = _available_fields(event_type)
        field_info = fields.get(param.replace("-", "_"))
        if field_info is None:
            msg = (
                f"Event '{event_type.__name__}' has no field '{param}'.\n"
                f"  Valid fields: {', '.join(sorted(fields))}"
            )
            raise ValueError(msg)
        if _is_string_annotation(field_info.annotation):
            try:
                re.compile(str(value))
            except re.error as e:
                raise ValueError(f"'{param}': invalid regex {value!r}: {e}") from e
        elif isinstance(value, str):
            raise ValueError(f"'{param}' is not a text field, write the value without quotes: {param}={value}")


def _require_bool(param: str, value: Any) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"'{param}' must be true or false (without quotes), got {value!r}")


class NewWindowMatcher(Matcher):
    """Matches whether a WindowOpenedOrChanged event is for a newly opened window.

    new-window=true  → window is being seen for the first time (just opened)
    new-window=false → window was already tracked (title/state update)
    """

    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        window = getattr(event, "window", None)
        if window is None:
            return False
        is_new = state.get_window_state(window.id).is_new
        return is_new == bool(value)

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        _require_bool(param, value)
        if event_type != WindowOpenedOrChanged:
            msg = (
                f"Event '{event_type.__name__}' is not supported for new-window matching.\n"
                f"  supported event: WindowOpenedOrChanged"
            )
            raise ValueError(msg)


class NewProcessMatcher(Matcher):
    """Matches whether this window's process is new (no other open window shares its PID).

    new-process=true  → no other window shares this PID (fresh process)
    new-process=false → another window with the same PID already exists
    """

    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        window = getattr(event, "window", None)
        if window is None:
            return False
        if window.pid is None:
            return False
        pid_exists = any(
            w.pid == window.pid and w.id != window.id
            for w in state.windows.values()
        )
        return pid_exists != bool(value)

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        _require_bool(param, value)
        allowed = (WindowOpenedOrChanged, VnrWindowOpened)
        if not (isinstance(event_type, type) and issubclass(event_type, allowed)):
            names = " or ".join(e.__name__ for e in allowed)
            raise ValueError(
                f"'new-process' is only valid on {names}; "
                f"got '{event_type.__name__}'",
            )


class IsFullscreenMatcher(Matcher):
    """Matches whether the event's window is currently fullscreen (per state tracker).

    is-fullscreen=true  → window is fullscreen
    is-fullscreen=false → window is not fullscreen
    """

    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        window = getattr(event, "window", None)
        if window is None:
            return False
        try:
            ws = state.get_window_state(window.id)
        except KeyError:
            return False
        return ws.is_fullscreen == bool(value)

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        _require_bool(param, value)
        if "window" not in _available_fields(event_type):
            raise ValueError(
                f"'is-fullscreen' requires the event to have a 'window' field; "
                f"'{event_type.__name__}' does not.",
            )


class _WindowOnlyEvent(BaseModel):
    """Exposes a previous window as 'window' so the other matchers can be reused on it."""

    window: Window


class PreviousWindowMatcher(Matcher):
    """Matches 'previous-<param>' by applying the matcher for <param> to previous_window."""

    def check(self, param: str, value: Any, event: AnyEvent, state: StateTracker) -> bool:
        previous_window = getattr(event, "previous_window", None)
        if previous_window is None:
            return False
        sub_param = param[len("previous-"):]
        sub_matcher = _get_matcher(sub_param)
        proxy = _WindowOnlyEvent(window=previous_window)
        return sub_matcher.check(sub_param, value, proxy, state)  # type: ignore[arg-type]

    def validate_param(self, param: str, value: Any, event_type: type[AnyEvent]) -> None:
        if not (hasattr(event_type, "model_fields") and "previous_window" in event_type.model_fields):
            raise ValueError(
                f"'previous-*' params require a 'previous_window' field; "
                f"'{event_type.__name__}' does not have one.",
            )
        sub_param = param[len("previous-"):]
        sub_matcher = _get_matcher(sub_param)
        sub_matcher.validate_param(sub_param, value, _WindowOnlyEvent)  # type: ignore[arg-type]


@dataclass
class FilterDirective:
    """A single match or exclude directive — params are AND-combined."""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class FilterSet:
    """A set of match/exclude directives for filtering events."""
    matches: list[FilterDirective] = field(default_factory=list)
    excludes: list[FilterDirective] = field(default_factory=list)


def _get_matcher(param: str) -> Matcher:
    """Look up the matcher for a param name (lazy import to avoid circular deps)."""
    from veniri.rules.registry import DEFAULT_MATCHER, MATCHER_REGISTRY, PREVIOUS_WINDOW_MATCHER
    if param.startswith("previous-"):
        return PREVIOUS_WINDOW_MATCHER
    return MATCHER_REGISTRY.get(param, DEFAULT_MATCHER)


def _directive_matches(directive: FilterDirective, event: AnyEvent, state: StateTracker) -> bool:
    """All params in a directive must match (AND)."""
    return all(
        _get_matcher(p).check(p, v, event, state)
        for p, v in directive.params.items()
    )


def evaluate_filter(
    event: AnyEvent,
    filter_set: FilterSet,
    state: StateTracker,
) -> bool:
    """Evaluate niri-style match/exclude semantics.

    - excludes: OR-combined — if ANY exclude matches, reject
    - matches: OR-combined — if ANY match matches, accept (empty = accept all)
    """
    try:
        if any(_directive_matches(d, event, state) for d in filter_set.excludes):
            return False
        return not filter_set.matches or any(_directive_matches(d, event, state) for d in filter_set.matches)
    except Exception:
        # An exception would make RxPY drop the rule's subscription for good.
        logger.exception(f"Filter failed for {type(event).__name__}")
        return False


def validate_filter_set(
    filter_set: FilterSet,
    event_type: type[AnyEvent],
) -> None:
    """Validate all params in all directives against the event type at config time."""
    for directive in [*filter_set.matches, *filter_set.excludes]:
        for param, value in directive.params.items():
            _get_matcher(param).validate_param(param, value, event_type)
