import logging
import re
import typing
from types import UnionType
from typing import Any, Union, Optional

from niripy.events import WindowOpenedOrChanged, NiriEvent, ConfigLoaded
from pydantic import BaseModel
from pydantic.fields import FieldInfo, Field

from veniri.StateTracker import StateTracker
from veniri.rules.types import Filter
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrWindowFullscreenOpened, VnrWindowFullscreenClosed


def _is_string_annotation(annotation) -> bool:
    """Erkennt str, Optional[str] und str | None korrekt."""
    if annotation is str:
        return True
    if typing.get_origin(annotation) is UnionType:
        return str in typing.get_args(annotation)
    return False


class ParamMatcher(Filter):
    params: dict[str, Any] = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def _match(self, obj: BaseModel, key: str, value: Any) -> bool:
        field_name = key.replace("-", "_")

        if field_name not in obj.model_fields:
            logging.warning(f"Unbekanntes Feld '{key}' auf {type(obj).__name__}")
            return False

        field: FieldInfo = obj.model_fields[field_name]
        actual = getattr(obj, field_name, None)

        if _is_string_annotation(field.annotation):
            return bool(re.search(str(value), str(actual or "")))

        return actual == value

    def match_all_params(self, obj: BaseModel) -> bool:
        return all(self._match(obj, key, value) for key, value in self.params.items())

    def predicate(self, event: AnyEvent, state: StateTracker) -> bool:
        if isinstance(event, WindowOpenedOrChanged):
            target = event.window
        elif isinstance(event, VnrWindowFullscreenOpened) or isinstance(event, VnrWindowFullscreenClosed):
            if self.params.get("output") is not None:
                target = event
            else:
                target = event.window
        else:
            target = event
        return self.match_all_params(target)