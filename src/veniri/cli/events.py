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


def _groups() -> dict[str, list[type[AnyEvent]]]:
    return {
        "veniri events": [t for t in EVENT_NAME_TO_TYPE.values() if not issubclass(t, NiriEvent)],
        "niri events": [t for t in EVENT_NAME_TO_TYPE.values() if issubclass(t, NiriEvent)],
    }


def _field_labels(event_type: type[AnyEvent]) -> dict[str, str | None]:
    """Config names of all fields with their type label, the event's own fields first."""
    fields = available_fields(event_type)
    names = [*event_type.model_fields, *(name for name in fields if name not in event_type.model_fields)]
    return {_kebab(name): _type_label(fields[name]) for name in names}


def _print_list() -> None:
    for title, event_types in _groups().items():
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

    labels = _field_labels(event_type)
    table = Table(box=None, header_style="dim")
    table.add_column("Field", style="cyan")
    table.add_column("Type")
    for name, label in labels.items():
        if label is not None:
            table.add_row(name, label)
    if table.row_count:
        console.print(table)
        console.print()

    if special := _special_params(event_type):
        console.print(f"Special params: [cyan]{', '.join(special)}[/]")
    if unmatchable := [name for name, label in labels.items() if label is None]:
        console.print(f"Not usable in match: {', '.join(unmatchable)}")


_MARKDOWN_INTRO = """\
<!-- Generated with: veniri events --markdown > docs/Events.md -->

# Event reference

All events and what a rule can match on. For explanations and examples see [Rules](Rules.md#events), \
for the special params see [Filters](Filters.md).
"""


def _markdown_details(event_type: type[AnyEvent]) -> str:
    def code(names: list[str]) -> str:
        return ", ".join(f"`{name}`" for name in names)

    labels = _field_labels(event_type)
    parts = [f"### `{event_type.__name__}`", describe(event_type)]
    if rows := [f"| `{name}` | {label} |" for name, label in labels.items() if label is not None]:
        parts.append("\n".join(["| Field | Type |", "|---|---|", *rows]))
    if special := _special_params(event_type):
        parts.append(f"Special params: {code(special)}")
    if unmatchable := [name for name, label in labels.items() if label is None]:
        parts.append(f"Not usable in `match`: {code(unmatchable)}")
    return "\n\n".join(parts) + "\n"


def render_markdown() -> str:
    """The content of docs/Events.md."""
    sections = [_MARKDOWN_INTRO]
    for title, event_types in _groups().items():
        sections.append(f"## {title}\n")
        sections.extend(_markdown_details(event_type) for event_type in event_types)
    return "\n".join(sections)


def events(
    name: Annotated[str | None, typer.Argument(help="Show the details of this event")] = None,
    *,
    markdown: Annotated[bool, typer.Option("--markdown", help="Print the reference of all events as Markdown")] = False,
) -> None:
    """List all events, or show what a rule can match on for one event."""
    if markdown:
        if name is not None:
            raise typer.BadParameter("--markdown always prints all events, leave out the event name")
        typer.echo(render_markdown(), nl=False)
        return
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
