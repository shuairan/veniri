import typer

from veniri.cli import init, run


app = typer.Typer(name="veniri", help="niri automation daemon")
app.command()(run.run)
app.command()(init.init)


def main() -> None:
    app()
