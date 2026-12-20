from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console


console = Console()

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "veniri" / "config.kdl"

DEFAULT_CONFIG = """\
rules {
    on "VnrWindowChangedMonitor" {
        apply-default-column-width
    }
}
outputs {
    output "DP-1" {
        default-column-width { proportion 1.0; }
    }
}
"""


def init(
    config_path: Annotated[
        Path, typer.Option("--config", "-c", help="Path to config file"),
    ] = DEFAULT_CONFIG_PATH,
    force: Annotated[  # noqa: FBT002
        bool, typer.Option("--force", "-f", help="Overwrite existing config"),
    ] = False,
) -> None:
    """Create a default config file."""
    if config_path.exists() and not force:
        console.print(f"[yellow]Already exists:[/] {config_path}  (--force to overwrite)")
        raise typer.Exit(1)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(DEFAULT_CONFIG)
    console.print(f"[green]✓[/] Created: [cyan]{config_path}[/]")
