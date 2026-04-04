from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Annotated

import typer
import watchfiles
from kdl import ParseError
from niripy import Instance
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel

from veniri.cli.init import init
from veniri.config.config_loader import ConfigLoader
from veniri.eventstream.event_processor import EventProcessor
from veniri.logger import setup_logging


logger = logging.getLogger(__name__)

console = Console()

_DEFAULT_CONFIG = Path.home() / ".config" / "veniri" / "config.kdl"


def _build_processor(niripy: Instance, config_loader: ConfigLoader) -> EventProcessor | None:
    """Load config and build a fresh EventProcessor. Returns None on config error."""
    try:
        config = config_loader.load()
        processor = EventProcessor(niripy)
        processor.init_rules(config)
        return processor
    except ValidationError as e:
        logger.error(f"config: invalid:\n{ConfigLoader.format_error(e)}")
        return None
    except ParseError as e:
        logger.error(f"config: parse error: {e}")
        return None
    except Exception as e:  # noqa: BLE001
        logger.error(f"config: load failed: {e}")
        return None


async def _event_loop(niripy: Instance, processor: EventProcessor) -> None:
    async for event in niripy.asubscribe():
        processor.process_niri_event(event)


async def _run_loop(config_loader: ConfigLoader, niripy: Instance) -> None:
    # Config was already validated in _run(); loading it again is safe.
    config_path = config_loader.path

    processor = _build_processor(niripy, config_loader)

    if processor is None:
        raise typer.Exit(1)

    event_task: asyncio.Task[None] = asyncio.create_task(_event_loop(niripy, processor))

    async for _ in watchfiles.awatch(config_path):
        logger.info(f"config: reloading '{config_path}'")
        new_processor = _build_processor(niripy, config_loader)
        if new_processor is not None:
            event_task.cancel()
            await asyncio.wait({event_task})
            processor.dispose()
            processor = new_processor
            event_task = asyncio.create_task(_event_loop(niripy, processor))
            logger.info("config: reloaded successfully")


def _run(config_path: Path = _DEFAULT_CONFIG, debug: bool = False) -> None:
    """Start the veniri daemon."""
    setup_logging(level=logging.DEBUG if debug else logging.INFO)
    config_loader = ConfigLoader(config_path)
    try:
        config_loader.load()  # validate at startup; errors exit with a clear message
    except FileNotFoundError:
        console.print(f"[bold red]Config not found:[/] {config_path}")
        console.print("[dim]Run [bold]veniri init[/] to create a default config.[/]")
        raise typer.Exit(1)
    except (ValidationError, ParseError) as e:
        console.print(f"[bold red]Invalid config:[/] {e}")
        raise typer.Exit(1)
    except Exception as e:  # noqa: BLE001
        console.print(f"[bold red]Failed to load config:[/] {e}")
        raise typer.Exit(1)

    console.print(Panel(f"Starting veniri | config: [cyan]{config_path}[/]", expand=False))

    niripy = Instance()

    try:
        asyncio.run(_run_loop(config_loader, niripy))
    except KeyboardInterrupt:
        logger.info("Shutting down...")


_CONFIG_OPTION = typer.Option("--config", "-c", help="Path to config file")

app = typer.Typer(
    name="veniri",
    help="niri automation daemon",
    context_settings={"help_option_names": ["-h", "--help"]},
)


_DEBUG_OPTION = typer.Option("--debug", help="Enable debug logging")


@app.callback(invoke_without_command=True)
def _default(
    ctx: typer.Context,
    config_path: Annotated[Path, _CONFIG_OPTION] = _DEFAULT_CONFIG,
    debug: Annotated[bool, _DEBUG_OPTION] = False,
) -> None:
    if ctx.invoked_subcommand is None:
        _run(config_path, debug=debug)


@app.command()
def run(
    config_path: Annotated[Path, _CONFIG_OPTION] = _DEFAULT_CONFIG,
    debug: Annotated[bool, _DEBUG_OPTION] = False,
) -> None:
    """Start the veniri daemon."""
    _run(config_path, debug=debug)


app.command()(init)

if __name__ == "__main__":
    app()
