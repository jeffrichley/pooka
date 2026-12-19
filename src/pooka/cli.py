"""The `pooka` command line."""

from importlib.metadata import version
from typing import Annotated

import typer

app = typer.Typer(
    help="A small team of AI agents you own.",
    no_args_is_help=True,
)


def _show_version(show: bool) -> None:
    if show:
        typer.echo(version("pooka"))
        raise typer.Exit


@app.callback()
def main(
    *,
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Print the installed version and exit.",
        ),
    ] = False,
) -> None:
    """A small team of AI agents you own."""
