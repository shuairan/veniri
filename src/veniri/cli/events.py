"""CLI command: veniri events. Shows which events exist and what rules can match on."""

import difflib
import re
import typing
from typing import Annotated

import typer
from niripy.events import NiriEvent
from pydantic.fields import FieldInfo
from rich.console import Console
from rich.table import Table

from veniri.config.rule_config import EVENT_NAME_TO_TYPE
from veniri.rules.filter import available_fields
from veniri.rules.registry import MATCHER_REGISTRY
from veniri.veniri_events import AnyEvent


console = Console()

_TYPE_LABELS: dict[object, str] = {str: "text", int: "number", float: "number", bool: "true/false"}


def _kebab(name: str) -> str:
    return name.replace("_", "-")


def describe(event_type: type[AnyEvent]) -> str:
    """The first line of the event's docstring, without markdown links."""
    first_line = (event_type.__doc__ or "").strip().partition("\n")[0]
    return re.sub(r"\[([^\]]+)\]\[\d+\]", r"\1", first_line)


def _type_label(field: FieldInfo) -> str | None:
    """How a value of this field is written in the config. None if it can't be matched."""
    types = [t for t in typing.get_args(field.annotation) or (field.annotation,) if t is not type(None)]
    return _TYPE_LABELS.get(types[0]) if len(types) == 1 else None


def _special_params(event_type: type[AnyEvent]) -> list[str]:
    params = []
    for param, matcher in MATCHER_REGISTRY.items():
        try:
            matcher.validate_param(param, True, event_type)  # noqa: FBT003
        except ValueError:
            continue
        params.append(param)
    if "previous_window" in event_type.model_fields:
        params.append("previous-*")
    return params


def _print_list() -> None:
    groups: dict[str, list[type[AnyEvent]]] = {
        "veniri events": [t for t in EVENT_NAME_TO_TYPE.values() if not issubclass(t, NiriEvent)],
        "niri events": [t for t in EVENT_NAME_TO_TYPE.values() if issubclass(t, NiriEvent)],
    }
    for title, event_types in groups.items():
        table = Table(title=title, title_justify="left", title_style="bold", box=None, header_style="dim")
        table.add_column("Event", style="cyan", no_wrap=True)
        table.add_column("Description")
        table.add_column("Fields")
        for event_type in event_types:
            table.add_row(event_type.__name__, describe(event_type), ", ".join(map(_kebab, event_type.model_fields)))
        console.print(table)
        console.print()
    console.print("[dim]Run [bold]veniri events <name>[/] to see everything a rule can match on.[/]")


def _print_details(event_type: type[AnyEvent]) -> None:
    console.print(f"[bold cyan]{event_type.__name__}[/]: {describe(event_type)}\n")

    all_fields = available_fields(event_type)
    names = [*event_type.model_fields, *(name for name in all_fields if name not in event_type.model_fields)]
    labels = {name: _type_label(all_fields[name]) for name in names}

    table = Table(box=None, header_style="dim")
    table.add_column("Field", style="cyan")
    table.add_column("Type")
    for name, label in labels.items():
        if label is not None:
            table.add_row(_kebab(name), label)
    if table.row_count:
        console.print(table)
        console.print()

    if special := _special_params(event_type):
        console.print(f"Special params: [cyan]{', '.join(special)}[/]")
    if unmatchable := [_kebab(name) for name, label in labels.items() if label is None]:
        console.print(f"Not usable in match: {', '.join(unmatchable)}")


def events(
    name: Annotated[str | None, typer.Argument(help="Show the details of this event")] = None,
) -> None:
    """List all events, or show what a rule can match on for one event."""
    if name is None:
        _print_list()
        return
    event_type = EVENT_NAME_TO_TYPE.get(name)
    if event_type is None:
        console.print(f"[bold red]Unknown event '{name}'[/]", highlight=False)
        if similar := difflib.get_close_matches(name, EVENT_NAME_TO_TYPE):
            console.print(f"Similar: {', '.join(similar)}")
        raise typer.Exit(1)
    _print_details(event_type)
