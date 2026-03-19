import os
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

from veniri.EventProcessor import EventProcessor
from veniri.config.config_loader import ConfigLoader
from veniri.logger import logger
from niripy import Instance

app = typer.Typer(
    name="veniri",
    help="niri window manager automation daemon",
    pretty_exceptions_enable=False,  # eigenes Logging statt Typer-Traceback
)
console = Console()

DEFAULT_CONFIG = """\
outputs {
    output "DP-1" {
        default-column-width { proportion 0.5; }
    }
}

rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
"""

CONFIG_OPTION = Annotated[
    Path,
    typer.Option("--config", "-c", help="Path to the config file", show_default=True),
]


@app.command()
def run(
    config_path: CONFIG_OPTION = Path("config.kdl"),
):
    """Start the veniri daemon and process niri events."""
    try:
        config = ConfigLoader(config_path)
    except FileNotFoundError:
        console.print(f"[bold red]Config file not found:[/] {config_path}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[bold red]Failed to load config:[/] {e}")
        raise typer.Exit(1)

    console.print(Panel(f"Starting veniri — config: [cyan]{config_path}[/]", expand=False))

    niripy = Instance()
    processor = EventProcessor(niripy)

    for rule in config.rules_config:
        processor.register_rule(rule)

    for sequence_rule in config.sequence_rules_config:
        processor.register_sequence_rule(sequence_rule)

    try:
        for event in niripy.subscribe():
            processor.process_niri_event(event)
    except KeyboardInterrupt:
        logger.info("Shutting down...")


@app.command()
def init(
    config_path: CONFIG_OPTION = Path("config.kdl"),
    force: Annotated[bool, typer.Option("--force", "-f", help="Overwrite existing config")] = False,
):
    """Create a default config file."""
    if config_path.exists() and not force:
        console.print(f"[yellow]Config already exists:[/] {config_path}  (use --force to overwrite)")
        raise typer.Exit(1)

    config_path.write_text(DEFAULT_CONFIG)
    console.print(f"[green]✓[/] Created default config: [cyan]{config_path}[/]")


def main():
    app()


if __name__ == "__main__":
    main()