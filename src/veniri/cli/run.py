from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
import watchfiles
from niripy import Instance
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from veniri.cli.events import events
from veniri.cli.init import DEFAULT_CONFIG_PATH, init
from veniri.config.config_loader import ConfigError, ConfigLoader, VeniriConfig
from veniri.eventstream.event_processor import EventProcessor
from veniri.logger import setup_logging
from veniri.veniri_events import VnrConfigLoaded


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable


logger = logging.getLogger("main")

console = Console()


def _build_processor(
    niri: Instance, config_loader: ConfigLoader, on_error: Callable[[str], None] | None = None,
) -> EventProcessor | None:
    """Load config and build a fresh EventProcessor. Returns None on config error."""
    try:
        config = config_loader.load()
    except (OSError, ConfigError) as e:
        logger.error(f"config: {e}")
        if on_error is not None:
            on_error(str(e))
        return None
    processor = EventProcessor(niri)
    processor.init_rules(config)
    return processor


async def _event_loop(niri: Instance, processor: EventProcessor) -> None:
    async for event in niri.asubscribe():
        processor.process_niri_event(event)
    raise ConnectionError("niri closed the event stream")


async def _config_changes(path: Path) -> AsyncIterator[None]:
    """Yield whenever the config file changes.

    Watches directories, not the file: editors replace the file on save, which ends a watch on
    the file itself. Includes the link target, as dotfiles are often symlinked.
    """
    files = {path.absolute(), path.resolve()}
    async for _ in watchfiles.awatch(
        *{file.parent for file in files},
        watch_filter=lambda _change, changed: Path(changed) in files,
        recursive=False,
    ):
        yield


async def _run_loop(config_loader: ConfigLoader, niri: Instance) -> None:
    """Process events until niri disconnects (raises), rebuilding the processor on config changes."""
    processor = _build_processor(niri, config_loader)
    if processor is None:
        raise typer.Exit(1)

    event_task = asyncio.create_task(_event_loop(niri, processor))
    changes = _config_changes(config_loader.path)
    while True:
        change = asyncio.ensure_future(anext(changes))
        await asyncio.wait({event_task, change}, return_when=asyncio.FIRST_COMPLETED)
        if event_task.done():
            change.cancel()
            await asyncio.wait({change})
            event_task.result()
        change.result()

        logger.info(f"config: reloading '{config_loader.path}'")
        errors: list[str] = []
        new_processor = _build_processor(niri, config_loader, on_error=errors.append)
        if new_processor is None:
            logger.warning("config: keeping the previous config")
            # The rules of the previous config are still active and can report the error.
            processor.publish(VnrConfigLoaded(failed=True, error=errors[0]))
            continue
        event_task.cancel()
        await asyncio.wait({event_task})
        processor.dispose()
        processor = new_processor
        event_task = asyncio.create_task(_event_loop(niri, processor))
        logger.info("config: reloaded successfully")
        processor.publish(VnrConfigLoaded(failed=False))


def _load_or_exit(config_loader: ConfigLoader) -> VeniriConfig:
    try:
        return config_loader.load()
    except FileNotFoundError as e:
        console.print(f"[bold red]Config not found:[/] {config_loader.path}")
        console.print("[dim]Run [bold]veniri init[/] to create a default config.[/]")
        raise typer.Exit(1) from e
    except (OSError, ConfigError) as e:
        console.print(f"[bold red]Invalid config:[/] {escape(str(e))}")
        raise typer.Exit(1) from e


def _run(config_path: Path, *, debug: bool = False) -> None:
    setup_logging(level=logging.DEBUG if debug else logging.INFO)
    config_loader = ConfigLoader(config_path)
    _load_or_exit(config_loader)
    console.print(Panel(f"Starting veniri | config: [cyan]{config_path}[/]", expand=False))

    try:
        asyncio.run(_run_loop(config_loader, Instance()))
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except typer.Exit:
        raise
    except Exception as e:
        logger.error(f"veniri stopped: {e}")
        raise typer.Exit(1) from e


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
    config_path: Annotated[Path, _CONFIG_OPTION] = DEFAULT_CONFIG_PATH,
    debug: Annotated[bool, _DEBUG_OPTION] = False,
) -> None:
    if ctx.invoked_subcommand is None:
        _run(config_path, debug=debug)


@app.command()
def run(
    config_path: Annotated[Path, _CONFIG_OPTION] = DEFAULT_CONFIG_PATH,
    debug: Annotated[bool, _DEBUG_OPTION] = False,
) -> None:
    """Start the veniri daemon."""
    _run(config_path, debug=debug)


@app.command()
def check(config_path: Annotated[Path, _CONFIG_OPTION] = DEFAULT_CONFIG_PATH) -> None:
    """Check the config file without starting the daemon."""
    config = _load_or_exit(ConfigLoader(config_path))
    rules, sequences = len(config.rules_config), len(config.sequence_rules_config)
    console.print(
        f"[green]✓[/] Config is valid: {rules} rule{'s' * (rules != 1)}, {sequences} sequence{'s' * (sequences != 1)}",
    )


app.command()(events)
app.command()(init)

if __name__ == "__main__":
    app()
