import json
import subprocess  # noqa: S404
from typing import Any

from niripy import Instance
from niripy.events import NiriEvent
from niripy.instances import ActionCmd
from pydantic import BaseModel

from veniri.config.output_config import OutputsConfig
from veniri.rules.types import Action
from veniri.veniri_events import AnyEvent, VeniriEvent, VnrWindowChangedMonitor


class ApplyDefaultColumnWidthAction(Action):
    outputs_config: OutputsConfig | None = None

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VnrWindowChangedMonitor,)

    def execute(self, event: AnyEvent, niri: Instance) -> None:
        if not isinstance(event, VnrWindowChangedMonitor):
            return
        if self.outputs_config is None:
            return
        output_name = event.new_output
        output_config = self.outputs_config.get(output_name)
        if output_config is None:
            return
        size_change = {"SetProportion": output_config.default_column_width * 100}
        niri.action("set-column-width", change=size_change)


class NiriCmd(Action):
    cmd: ActionCmd
    params: dict[str, str] = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance) -> None:
        params = NiriCmd.resolve_params(event, self.params)
        niri.action(self.cmd, **params)

    @staticmethod
    def resolve_params(event: BaseModel, params: dict[str, str]) -> dict[str, Any]:
        resolved = {}
        for key, template in params.items():
            if key == "change":
                resolved[key] = json.loads(template.replace("'", '"'))
            elif template.startswith("{") and template.endswith("}"):
                attr = template[1:-1].replace("-", "_")
                resolved[key] = NiriCmd._get_attr(event, attr)
            else:
                resolved[key] = template
        return resolved

    @staticmethod
    def _get_attr(event: BaseModel, attr: str) -> Any:
        if hasattr(event, attr):
            return getattr(event, attr)
        for field_name in type(event).model_fields:
            nested = getattr(event, field_name)
            if isinstance(nested, BaseModel) and hasattr(nested, attr):
                return getattr(nested, attr)
        raise AttributeError(f"'{attr}' not fount in event '{type(event).__name__}'")


def _parse_size_change(value: int | str) -> dict[str, int]:
    """Parse a size value into a niri SizeChange dict.

    - Positive int (500): SetFixed
    - Negative int (-50): AdjustFixed
    - String with '+'/'-' prefix ("+50", "-50"): AdjustFixed
    - Plain string ("500"): SetFixed
    """
    if isinstance(value, int):
        return {"AdjustFixed": value} if value < 0 else {"SetFixed": value}
    s = str(value).strip()
    if s.startswith(("+", "-")):
        return {"AdjustFixed": int(s)}
    return {"SetFixed": int(s)}


class SetWindowSize(Action):
    width: int | str | None = None
    height: int | str | None = None

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance) -> None:
        if self.width is not None:
            niri.action("set-window-width", change=_parse_size_change(self.width))
        if self.height is not None:
            niri.action("set-window-height", change=_parse_size_change(self.height))


class SpawnSh(Action):
    cmd: str
    params: dict = {}

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance) -> None:
        subprocess.run(["/bin/sh", "-c", self.cmd], check=False, **self.params)  # noqa: S603
