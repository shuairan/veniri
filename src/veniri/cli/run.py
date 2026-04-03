from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import typer
import watchfiles
from niripy import Instance
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel

from veniri.cli.init import init
from veniri.config.config_loader import ConfigLoader
from veniri.eventstream.event_processor import EventProcessor
from veniri.logger import logger


console = Console()


def _format_validation_error(err: ValidationError) -> str:
    """Extract human-readable messages from a Pydantic ValidationError."""
    lines = []
    for e in err.errors():
        loc = " → ".join(str(part) for part in e["loc"] if part != "__root__")
        msg = e["msg"].removeprefix("Value error, ")
        if loc:
            lines.append(f"  {loc}: {msg}")
        else:
            lines.append(f"  {msg}")
    return "\n".join(lines)


_DEFAULT_CONFIG = Path.home() / ".config" / "veniri" / "config.kdl"


def _build_processor(niripy: Instance, config_path: Path) -> EventProcessor | None:
    """Load config and build a fresh EventProcessor. Returns None on config error."""
    try:
        config = ConfigLoader(config_path)
    except ValidationError as e:
        logger.error(f"config: reload failed — {_format_validation_error(e)} (keeping current config)")
        return None
    except Exception as e:  # noqa: BLE001
        logger.error(f"config: reload failed — {e} (keeping current config)")
        return None
    processor = EventProcessor(niripy)
    for rule in config.rules_config:
        processor.rules.register_rule(rule)
    for sequence_rule in config.sequence_rules_config:
        processor.rules.register_sequence_rule(sequence_rule)
    return processor


async def _event_loop(niripy: Instance, processor: EventProcessor) -> None:
    async for event in niripy.asubscribe():
        processor.process_niri_event(event)


async def _run_loop(config_path: Path, niripy: Instance) -> None:
    # Config was already validated in _run(); loading it again is safe.
    config = ConfigLoader(config_path)
    processor = EventProcessor(niripy)
    for rule in config.rules_config:
        processor.rules.register_rule(rule)
    for sequence_rule in config.sequence_rules_config:
        processor.rules.register_sequence_rule(sequence_rule)

    event_task: asyncio.Task[None] = asyncio.create_task(_event_loop(niripy, processor))

    async for _ in watchfiles.awatch(config_path):
        logger.info(f"config: reloading '{config_path}'")
        new_processor = _build_processor(niripy, config_path)
        if new_processor is not None:
            event_task.cancel()
            await asyncio.wait({event_task})
            processor = new_processor
            event_task = asyncio.create_task(_event_loop(niripy, processor))
            logger.info("config: reloaded successfully")


def _run(config_path: Path = _DEFAULT_CONFIG) -> None:
    """Start the veniri daemon."""
    try:
        ConfigLoader(config_path)  # validate at startup; errors exit with a clear message
    except FileNotFoundError:
        console.print(f"[bold red]Config not found:[/] {config_path}")
        console.print("[dim]Run [bold]veniri init[/] to create a default config.[/]")
        raise typer.Exit(1)
    except ValidationError as e:
        console.print(f"[bold red]Config error:[/]\n{_format_validation_error(e)}")
        raise typer.Exit(1)
    except Exception as e:  # noqa: BLE001
        console.print(f"[bold red]Failed to load config:[/] {e}")
        raise typer.Exit(1)

    console.print(Panel(f"Starting veniri | config: [cyan]{config_path}[/]", expand=False))

    niripy = Instance()

    try:
        asyncio.run(_run_loop(config_path, niripy))
    except KeyboardInterrupt:
        logger.info("Shutting down...")


_CONFIG_OPTION = typer.Option("--config", "-c", help="Path to config file")

app = typer.Typer(name="veniri", help="niri automation daemon")


@app.callback(invoke_without_command=True)
def _default(
    ctx: typer.Context,
    config_path: Annotated[Path, _CONFIG_OPTION] = _DEFAULT_CONFIG,
) -> None:
    if ctx.invoked_subcommand is None:
        _run(config_path)


@app.command()
def run(
    config_path: Annotated[Path, _CONFIG_OPTION] = _DEFAULT_CONFIG,
) -> None:
    """Start the veniri daemon."""
    _run(config_path)


app.command()(init)

if __name__ == "__main__":
    app()
