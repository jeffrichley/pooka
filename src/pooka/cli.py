"""The `pooka` command line."""

import os
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import anyio
import typer

from pooka.cli_secret import auth_app, secret_app
from pooka.clock import SystemClock
from pooka.config import Config, ConfigError, detect_timezone, load_config
from pooka.core.team import TeamExistsError, TeamNotFoundError
from pooka.db.migrate import DatabaseNewerError
from pooka.home import Home, resolve_home
from pooka.init import HomeExistsError, init_home
from pooka.install_teams import export_team_yaml, import_team_file
from pooka.installs import (
    HostRegistry,
    InstallConflictError,
    default_registry_path,
    require_free,
)
from pooka.logging import configure_logging
from pooka.login import NoInstallDatabaseError, reset_login
from pooka.serve import serve as run_serve
from pooka.service_cli import service_app
from pooka.shape import ShapeError
from pooka.startup import AlreadyServingError

app = typer.Typer(
    help="A small team of AI agents you own.",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)
app.add_typer(service_app, name="service")
app.add_typer(secret_app, name="secret")
app.add_typer(auth_app, name="auth")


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
    registry = HostRegistry(default_registry_path(Path.home()))
    try:
        require_free(config, Home(root), registry)
        init_home(Home(root), config)
        registry.register(Home(root))
    except (HomeExistsError, InstallConflictError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"Created Pooka home at {root}")


login_app = typer.Typer(help="Who this install signs in.", no_args_is_help=True)
app.add_typer(login_app, name="login")


@login_app.command("reset")
def login_reset(
    home: Annotated[
        Path | None,
        typer.Option(
            "--home",
            help="The install to reset. Default: $POOKA_HOME, else ~/.pooka.",
        ),
    ] = None,
) -> None:
    """Unbind the Person, so the next sign-in binds again."""
    installed = Home(resolve_home(home, os.environ, Path.home()))
    try:
        was_bound = anyio.run(reset_login, installed)
    except NoInstallDatabaseError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("Unbound the Person." if was_bound else "No Person was bound.")


@app.command()
def serve(
    home: Annotated[
        Path | None,
        typer.Option(
            "--home",
            help="The install to serve. Default: $POOKA_HOME, else ~/.pooka.",
        ),
    ] = None,
) -> None:
    """Back up, migrate and serve this install's web API on 127.0.0.1."""
    installed = Home(resolve_home(home, os.environ, Path.home()))
    configure_logging()
    try:
        config = load_config(installed)
        anyio.run(run_serve, installed, config, SystemClock())
    except (ConfigError, AlreadyServingError, DatabaseNewerError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error


team_app = typer.Typer(
    help="Teams: import and export their shape.", no_args_is_help=True
)
app.add_typer(team_app, name="team")

_HOME_OPTION = typer.Option(
    "--home", help="The install to use. Default: $POOKA_HOME, else ~/.pooka."
)


@team_app.command("import")
def team_import(
    file: Annotated[Path, typer.Argument(help="The Team's YAML shape.")],
    home: Annotated[Path | None, _HOME_OPTION] = None,
) -> None:
    """Validate a YAML shape and create its Team (version 1) with its directory."""
    installed = Home(resolve_home(home, os.environ, Path.home()))
    try:
        team = anyio.run(import_team_file, installed, file)
    except (ShapeError, TeamExistsError, NoInstallDatabaseError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"Imported Team {team.name} (version {team.version})")


@team_app.command("export")
def team_export(
    team: Annotated[str, typer.Argument(help="The Team's name.")],
    home: Annotated[Path | None, _HOME_OPTION] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write here instead of to the screen."),
    ] = None,
) -> None:
    """Write a Team's current shape as YAML."""
    installed = Home(resolve_home(home, os.environ, Path.home()))
    try:
        document = anyio.run(export_team_yaml, installed, team)
    except (TeamNotFoundError, NoInstallDatabaseError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error
    if output is None:
        typer.echo(document, nl=False)
    else:
        output.write_text(document)
