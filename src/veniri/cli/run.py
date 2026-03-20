from pathlib import Path
from typing import Annotated
import typer
from rich.console import Console
from rich.panel import Panel

from veniri.cli.init import init
from veniri.config.config_loader import ConfigLoader
from veniri.EventProcessor import EventProcessor
from veniri.logger import logger
from niripy import Instance

console = Console()

def run(
    config_path: Annotated[
        Path, typer.Option("--config", "-c", help="Path to config file")
    ] = Path("config.kdl"),
):
    """Start the veniri daemon."""
    try:
        config = ConfigLoader(config_path)
    except FileNotFoundError:
        console.print(f"[bold red]Config not found:[/] {config_path}")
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
        if sequence_rule.allow_gaps:
            processor.register_loose_sequence(sequence_rule)
        else:
            processor.register_sequence_rule(sequence_rule)

    try:
        for event in niripy.subscribe():
            processor.process_niri_event(event)
    except KeyboardInterrupt:
        logger.info("Shutting down...")


app = typer.Typer(name="veniri", help="niri automation daemon")
app.command()(run)
app.command()(init)

if __name__ == "__main__":
    app()