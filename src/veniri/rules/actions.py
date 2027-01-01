import json
import logging
import os
import re
import subprocess  # noqa: S404
from typing import Any, Self

from niripy import Instance
from niripy.action_params import ACTION_PARAMS
from niripy.events import NiriEvent
from niripy.instances import ActionCmd
from pydantic import BaseModel, field_validator, model_validator

from veniri.config.output_config import OutputsConfig
from veniri.rules.filter import available_fields
from veniri.rules.types import Action
from veniri.state_tracker import StateTracker
from veniri.veniri_events import (
    AnyEvent,
    VeniriEvent,
    VnrWindowChangedMonitor,
    VnrWindowFocused,
    VnrWindowFullscreenClosed,
    VnrWindowOpened,
)


logger = logging.getLogger(__name__)


_PLACEHOLDER = re.compile(r"\{([\w-]+)\}")


def _resolve_placeholder(event: BaseModel, value: Any) -> Any:
    """Replace a value that consists of a single {field} placeholder with the event's field."""
    match = _PLACEHOLDER.fullmatch(value) if isinstance(value, str) else None
    return value if match is None else _get_attr(event, match[1].replace("-", "_"))


def _validate_placeholder(event_type: type[AnyEvent], value: Any) -> None:
    match = _PLACEHOLDER.fullmatch(value) if isinstance(value, str) else None
    fields = available_fields(event_type)
    if match is not None and match[1].replace("-", "_") not in fields:
        raise ValueError(
            f"Event '{event_type.__name__}' has no field '{match[1]}' for the placeholder {value}.\n"
            f"  Valid fields: {', '.join(sorted(fields))}",
        )


def _is_json(value: Any) -> bool:
    """Whether a config value has the form {'Key': value}, as opposed to a {field} placeholder."""
    return isinstance(value, str) and value.startswith("{") and not _PLACEHOLDER.fullmatch(value)


def _parse_json(value: str) -> Any:
    return json.loads(value.replace("'", '"'))


def _get_attr(event: BaseModel, attr: str) -> Any:
    if attr in type(event).model_fields:
        return getattr(event, attr)
    for field_name in type(event).model_fields:
        nested = getattr(event, field_name)
        if isinstance(nested, BaseModel) and attr in type(nested).model_fields:
            return getattr(nested, attr)
    raise AttributeError(f"'{attr}' not found in event '{type(event).__name__}'")


class ApplyDefaultColumnWidthAction(Action):
    outputs_config: OutputsConfig | None = None

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VnrWindowChangedMonitor,)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        if not isinstance(event, VnrWindowChangedMonitor):
            return
        if self.outputs_config is None:
            return
        output_name = event.new_output
        output_config = self.outputs_config.get(output_name)
        if output_config is None:
            return
        size_change = {"SetProportion": output_config.default_column_width * 100}
        # By id: the moved window is not necessarily the focused one.
        niri.action("set-window-width", id=event.window.id, change=size_change)


class NiriCmd(Action):
    cmd: ActionCmd
    params: dict[str, Any] = {}

    @model_validator(mode="after")
    def _validate_params(self) -> Self:
        specs = ACTION_PARAMS[self.cmd]
        known = [spec.removesuffix("?") for spec in specs]
        given = {key.replace("-", "_") for key in self.params}

        unknown = [key for key in self.params if key.replace("-", "_") not in known]
        if unknown:
            raise ValueError(
                f"niri action '{self.cmd}' has no parameter '{unknown[0]}', known are: {', '.join(known) or 'none'}",
            )
        missing = [spec for spec in specs if not spec.endswith("?") and spec not in given]
        if missing:
            raise ValueError(f"niri action '{self.cmd}' needs {', '.join(map(repr, missing))}")
        for key, value in self.params.items():
            if _is_json(value):
                try:
                    _parse_json(value)
                except ValueError as e:
                    raise ValueError(f"'{key}' is not valid JSON: {value}") from e
        return self

    def validate_for_event(self, event_type: type[AnyEvent]) -> None:
        super().validate_for_event(event_type)
        for value in self.params.values():
            _validate_placeholder(event_type, value)

    def __str__(self) -> str:
        return " ".join([f"niri-cmd {self.cmd}", *(f"{k}={v}" for k, v in self.params.items())])

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        params = NiriCmd.resolve_params(event, self.params)
        niri.action(self.cmd, **params)

    @staticmethod
    def resolve_params(event: BaseModel, params: dict[str, Any]) -> dict[str, Any]:
        resolved = {}
        for key, value in params.items():
            resolved[key.replace("-", "_")] = (
                _parse_json(value) if _is_json(value) else _resolve_placeholder(event, value)
            )
        return resolved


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
    """Resizes the event's window, or the focused window if the event has none. id overrides the target."""

    id: int | str | None = None
    width: int | str | None = None
    height: int | str | None = None

    def __str__(self) -> str:
        return f"set-window-size width={self.width} height={self.height}"

    @field_validator("width", "height")
    @classmethod
    def _validate_size(cls, v: int | str | None) -> int | str | None:
        if v is not None:
            _parse_size_change(v)
        return v

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def validate_for_event(self, event_type: type[AnyEvent]) -> None:
        super().validate_for_event(event_type)
        _validate_placeholder(event_type, self.id)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        window = getattr(event, "window", None)
        target = {}
        if self.id is not None:
            target["id"] = _resolve_placeholder(event, self.id)
        elif window is not None:
            target["id"] = window.id
        if self.width is not None:
            niri.action("set-window-width", **target, change=_parse_size_change(self.width))
        if self.height is not None:
            niri.action("set-window-height", **target, change=_parse_size_change(self.height))


def _event_env(event: BaseModel) -> dict[str, str]:
    """Event fields as VENIRI_* environment variables.

    Titles and app ids are chosen by applications. Passing them through the environment instead of
    pasting them into the command keeps a crafted window title from being executed by the shell.
    """
    env: dict[str, str] = {}

    def add(model: BaseModel, prefix: str) -> None:
        for field_name in type(model).model_fields:
            value = getattr(model, field_name)
            if value is None or isinstance(value, str | int | float):
                text = str(value).lower() if isinstance(value, bool) else str("" if value is None else value)
                env.setdefault(f"VENIRI_{prefix}{field_name.upper()}", text.replace("\0", ""))

    add(event, "")
    for field_name in type(event).model_fields:
        nested = getattr(event, field_name)
        if isinstance(nested, BaseModel):
            add(nested, "PREVIOUS_" if field_name == "previous_window" else "")
    return env


class SpawnSh(Action):
    cmd: str
    cwd: str | None = None

    def __str__(self) -> str:
        return f"spawn-sh {self.cmd!r}"

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (NiriEvent, VeniriEvent)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        env = {**os.environ, **_event_env(event)}
        subprocess.Popen(["/bin/sh", "-c", self.cmd], cwd=self.cwd, env=env)  # noqa: S603


def _insert_into_left_column(niri: Instance, window_id: int, moves_up: int) -> None:
    """Move the focused window to the bottom of the column on its left, then up."""
    niri.action("consume-or-expel-window-left", id=window_id)
    for _ in range(moves_up):
        niri.action("move-window-up")


class ReplacePreviousWindow(Action):
    """Put the event's window in the place of the previous one and close that one.

    Only acts if the window is directly right of the previous one, where niri opens new windows.
    """

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VnrWindowOpened, VnrWindowFocused)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        if not isinstance(event, VnrWindowOpened | VnrWindowFocused) or event.previous_window is None or state is None:
            return

        window_id, previous_id = event.window.id, event.previous_window.id

        # move-window-up has no window id parameter, it moves the active window of the focused workspace.
        # No window has the focus while the overview is open, so state.active_window does not help here.
        window = state.windows.get(window_id)
        if (
            window is None
            or window.workspace_id != state.focused_workspace_id
            or not state.is_active_on_workspace(window)
        ):
            logger.info(f"replace-previous-window: window {window_id} is no longer active, skipping")
            return

        column = state.get_column(window_id)
        previous_column = state.get_column(previous_id)
        if column is None or previous_column is None or column[0] != (previous_column[0][0], previous_column[0][1] + 1):
            logger.info(f"replace-previous-window: window {window_id} is not directly right of {previous_id}, skipping")
            return

        members = previous_column[1]
        # Ends up directly below the previous window, which then closes.
        _insert_into_left_column(niri, window_id, len(members) - 1 - members.index(previous_id))
        niri.action("close-window", id=previous_id)


class RestoreToColumn(Action):
    """Restore a window to its former column stack after leaving fullscreen.

    Only acts on the focused window, because move-window-up has no window id parameter.
    """

    def supported_events(self) -> tuple[type[AnyEvent], ...]:
        return (VnrWindowFullscreenClosed,)

    def execute(self, event: AnyEvent, niri: Instance, state: StateTracker | None = None) -> None:
        if not isinstance(event, VnrWindowFullscreenClosed) or state is None:
            return

        window_id = event.window.id

        if window_id not in state.windows:
            return  # closed while fullscreen

        if state.active_window is None or state.active_window.id != window_id:
            logger.info(
                f"restore-to-column: window {window_id} is no longer active, skipping "
                f"(active_window={state.active_window.id if state.active_window else None})",
            )
            return

        ws = state.get_window_state(window_id)
        members = [wid for wid in ws.previous_column_members or [] if wid in state.windows]
        if not members:
            return

        position = ws.previous_column_position or 0
        moves_up = max(len(members) - position, 0)

        logger.info(
            f"restore-to-column: restoring window {window_id} "
            f"to column with {members} at position {position}",
        )
        _insert_into_left_column(niri, window_id, moves_up)

        ws.previous_column_members = None
        ws.previous_column_position = None
