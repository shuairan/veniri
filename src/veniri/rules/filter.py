import re
import typing
from types import UnionType
from typing import Any

from niripy.events import NiriEvent
from pydantic import BaseModel

from veniri.logger import logger
from veniri.rules.types import Filter
from veniri.state_tracker import StateTracker
from veniri.veniri_events import AnyEvent, VeniriEvent


if typing.TYPE_CHECKING:
    from pydantic.fields import FieldInfo


def _is_string_annotation(annotation: type | None) -> bool:
    """Detects str, Optional[str] and str | None correctly."""
    if annotation is str:
        return True
    origin = typing.get_origin(annotation)
    if origin is UnionType or origin is typing.Union:
        return str in typing.get_args(annotation)
    return False


class ParamMatcher(Filter):
    params: dict[str, Any] = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def _match(self, obj: BaseModel, key: str, value: Any) -> bool:
        field_name = key.replace("-", "_")
        obj_type = type(obj)

        if field_name not in obj_type.model_fields:
            logger.warning(f"unknown field '{key}' in {obj_type.__name__}")
            return False

        field: FieldInfo = obj_type.model_fields[field_name]
        actual = getattr(obj, field_name, None)

        if _is_string_annotation(field.annotation):
            return bool(re.search(str(value), str(actual or "")))

        return actual == value

    def match_all_params(self, obj: BaseModel) -> bool:
        return all(self._match(obj, key, value) for key, value in self.params.items())

    def predicate(self, event: AnyEvent, _: StateTracker) -> bool:
        # If the event has a window and we are matching against window-specific fields
        # (like title, app_id), we should match against the window object.
        if hasattr(event, "window"):
            # Check if any param is NOT in the event but IS in the window
            event_fields = type(event).model_fields if isinstance(event, BaseModel) else {}
            window_fields = type(event.window).model_fields if isinstance(event.window, BaseModel) else {}

            # If we have params that only exist on the window, we match against the window.
            # Otherwise, if params exist on the event (like 'output' on Vnr events), we match the event.
            for key in self.params:
                field_name = key.replace("-", "_")
                if field_name not in event_fields and field_name in window_fields:
                    return self.match_all_params(event.window)

        return self.match_all_params(event)
