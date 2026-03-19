import typer
from veniri.cli import run, init

app = typer.Typer(name="veniri", help="niri automation daemon")
app.command()(run.run)
app.command()(init.init)

def main():
    app()