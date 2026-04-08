from __future__ import annotations

import logging
import re
import typing
from dataclasses import dataclass, field
from types import UnionType
from typing import TYPE_CHECKING, Any

from niripy.events import WindowOpenedOrChanged
from pydantic import BaseModel

from veniri.rules.types import Matcher


if TYPE_CHECKING:
    from pydantic.fields import FieldInfo

    from veniri.state_tracker import StateTracker
    from veniri.veniri_events import AnyEvent


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


def _resolve_field_type(event_type: type, field_name: str) -> bool:
    """Check if *field_name* exists on *event_type* or a nested BaseModel field."""
    return field_name in _available_fields(event_type)


def _available_fields(event_type: type) -> set[str]:
    """Collect all matchable field names for an event type (including nested models)."""
    fields: set[str] = set()
    if not issubclass(event_type, BaseModel):
        return fields
    fields.update(event_type.model_fields.keys())
    for finfo in event_type.model_fields.values():
        ann = finfo.annotation
        # Unwrap Optional / Union
        if typing.get_origin(ann) in (UnionType, typing.Union):
            for arg in typing.get_args(ann):
                if isinstance(arg, type) and issubclass(arg, BaseModel):
                    ann = arg
                    break
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            fields.update(ann.model_fields.keys())
    return fields


# ---------------------------------------------------------------------------
# ParamMatcher (default matcher)
# ---------------------------------------------------------------------------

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

    def validate_param(self, param: str, event_type: type[AnyEvent]) -> None:
        field_name = param.replace("-", "_")
        if not _resolve_field_type(event_type, field_name):
            valid = sorted(_available_fields(event_type))
            msg = (
                f"Event '{event_type.__name__}' has no field '{param}'.\n"
                f"  Valid fields: {', '.join(valid)}"
            )
            raise ValueError(msg)


# ---------------------------------------------------------------------------
# NewWindowMatcher
# ---------------------------------------------------------------------------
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

    def validate_param(self, param: str, event_type: type[AnyEvent]) -> None:
        if event_type != WindowOpenedOrChanged:
            msg = (
                f"Event '{event_type.__name__}' is not supported for new-window matching.\n"
                f"  supported event: WindowOpenedOrChanged"
            )
            raise ValueError(msg)


# ---------------------------------------------------------------------------
# NewProcessMatcher
# ---------------------------------------------------------------------------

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

    def validate_param(self, param: str, event_type: type[AnyEvent]) -> None:
        from veniri.veniri_events import VnrWindowOpened
        allowed = (WindowOpenedOrChanged, VnrWindowOpened)
        if not (isinstance(event_type, type) and issubclass(event_type, allowed)):
            names = " or ".join(e.__name__ for e in allowed)
            raise TypeError(
                f"'new-process' is only valid on {names}; "
                f"got '{event_type.__name__}'",
            )


# ---------------------------------------------------------------------------
# IsFullscreenMatcher
# ---------------------------------------------------------------------------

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

    def validate_param(self, param: str, event_type: type[AnyEvent]) -> None:
        if "window" not in _available_fields(event_type):
            raise ValueError(
                f"'is-fullscreen' requires the event to have a 'window' field; "
                f"'{event_type.__name__}' does not."
            )


# ---------------------------------------------------------------------------
# FilterDirective, FilterSet & evaluation
# ---------------------------------------------------------------------------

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
    from veniri.rules.registry import DEFAULT_MATCHER, MATCHER_REGISTRY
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
    if any(_directive_matches(d, event, state) for d in filter_set.excludes):
        return False
    if not filter_set.matches:
        return True
    return any(_directive_matches(d, event, state) for d in filter_set.matches)


def validate_filter_set(
    filter_set: FilterSet,
    event_type: type[AnyEvent],
) -> None:
    """Validate all params in all directives against the event type at config time."""
    for directive in [*filter_set.matches, *filter_set.excludes]:
        for param in directive.params:
            matcher = _get_matcher(param)
            matcher.validate_param(param, event_type)
