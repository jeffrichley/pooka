"""`pooka service`: install, uninstall, restart and status of this Install's service."""

import os
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from pooka.config import Config, ConfigError, load_config
from pooka.home import Home, resolve_home
from pooka.service import (
    LaunchdServiceManager,
    ServiceError,
    ServiceManager,
    tailscale_serve_command,
)
from pooka.startup import Health

_HEALTH_TIMEOUT_SECONDS = 2

HealthProbe = Callable[[Config], Health | None]
"""Asks an Install's server for its health. `None` when it can't be reached."""


def http_health(config: Config) -> Health | None:
    """Fetch `/api/health` from this Install's server on loopback.

    Args:
        config: The Install's settings.

    Returns:
        Its health, or `None` if nothing answered.
    """
    url = f"http://127.0.0.1:{config.web_port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=_HEALTH_TIMEOUT_SECONDS) as reply:
            return Health.model_validate_json(reply.read())
    except (OSError, ValidationError):
        return None


def default_manager() -> ServiceManager:
    """Build the launchd manager for this user.

    Returns:
        A manager writing to `~/Library/LaunchAgents`.
    """
    return LaunchdServiceManager(
        agents_dir=Path.home() / "Library" / "LaunchAgents",
        uid=os.getuid(),
        program=[str(Path(sys.argv[0]).resolve())],
    )


@dataclass
class ServiceDeps:
    """What the service commands act through. Tests hand in fakes."""

    manager: ServiceManager = field(default_factory=default_manager)
    health: HealthProbe = http_health


service_app = typer.Typer(
    help="Run this install under launchd, so it starts at login.",
    no_args_is_help=True,
)

HomeOption = Annotated[
    Path | None,
    typer.Option(
        "--home",
        help="The install to manage. Default: $POOKA_HOME, else ~/.pooka.",
    ),
]


def _load(ctx: typer.Context, home: Path | None) -> tuple[ServiceDeps, Home, Config]:
    deps = ctx.obj if isinstance(ctx.obj, ServiceDeps) else ServiceDeps()
    installed = Home(resolve_home(home, os.environ, Path.home()))
    try:
        return deps, installed, load_config(installed)
    except ConfigError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=1) from error


def _fail(error: ServiceError) -> typer.Exit:
    typer.echo(f"error: {error}", err=True)
    return typer.Exit(code=1)


@service_app.command("install")
def install(ctx: typer.Context, home: HomeOption = None) -> None:
    """Write and load the launchd agent for this install."""
    deps, installed, config = _load(ctx, home)
    try:
        deps.manager.install(installed, config)
    except ServiceError as error:
        raise _fail(error) from error
    typer.echo(f"Installed {config.launchd_label}. To put it on your tailnet, run:")
    typer.echo(f"  {tailscale_serve_command(config)}")


@service_app.command("uninstall")
def uninstall(ctx: typer.Context, home: HomeOption = None) -> None:
    """Stop and remove the launchd agent. The home is left untouched."""
    deps, _, config = _load(ctx, home)
    try:
        deps.manager.uninstall(config)
    except ServiceError as error:
        raise _fail(error) from error
    typer.echo(f"Removed {config.launchd_label}. Your data is untouched.")


@service_app.command("restart")
def restart(ctx: typer.Context, home: HomeOption = None) -> None:
    """Restart the service, for example to apply an upgrade."""
    deps, _, config = _load(ctx, home)
    try:
        deps.manager.restart(config)
    except ServiceError as error:
        raise _fail(error) from error
    typer.echo(f"Restarted {config.launchd_label}.")


@service_app.command("status")
def status(ctx: typer.Context, home: HomeOption = None) -> None:
    """Show whether the service is running, and whether Runs are allowed and why."""
    deps, installed, config = _load(ctx, home)
    state = deps.manager.status(config)
    typer.echo(f"service: {config.launchd_label}")
    typer.echo(f"installed: {'yes' if state.installed else 'no'}")
    typer.echo(f"running: {'yes' if state.running else 'no'}")
    health = deps.health(config) if state.running else None
    if health is None:
        typer.echo("runs: unknown (the server is not answering)")
    elif health.runs.allowed:
        typer.echo("runs: allowed")
    else:
        typer.echo(f"runs: refused ({health.runs.reason})")
    typer.echo(f"home: {installed.root}")
