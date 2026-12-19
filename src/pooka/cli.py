"""The `pooka` command line."""

import os
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from pooka.config import Config, detect_timezone
from pooka.home import Home, resolve_home
from pooka.init import HomeExistsError, init_home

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


@app.command()
def init(
    home: Annotated[
        Path | None,
        typer.Option(
            "--home",
            help="Where to create the install. Default: $POOKA_HOME, else ~/.pooka.",
        ),
    ] = None,
    *,
    dev: Annotated[
        bool,
        typer.Option("--dev", help="Make a dev install: its own ports and label."),
    ] = False,
    timezone: Annotated[
        str | None,
        typer.Option(help="The Workspace's IANA timezone. Default: this machine's."),
    ] = None,
) -> None:
    """Create a Pooka home with its layout and a config.toml."""
    root = resolve_home(home, os.environ, Path.home())
    try:
        config = Config.defaults(dev=dev, timezone=timezone or detect_timezone())
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="--timezone") from error
    try:
        init_home(Home(root), config)
    except HomeExistsError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"Created Pooka home at {root}")
