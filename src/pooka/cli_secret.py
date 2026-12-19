"""`pooka secret` and `pooka auth`: the Person's credential commands.

Nothing here prints a Secret value, in output or in an error. Typer's pretty tracebacks
show local variables, so they are off for these commands.
"""

import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, get_args

import anyio
import structlog
import typer
from sqlalchemy.exc import SQLAlchemyError

from pooka.config import Config, ConfigError, load_config
from pooka.core.secrets import SqliteSecretStore
from pooka.core.workspace import AuthMode, set_auth_mode
from pooka.db.engine import Database
from pooka.db.migrate import DatabaseNewerError, require_not_newer, upgrade
from pooka.home import Home, resolve_home
from pooka.keystore import (
    KeychainKeyStore,
    KeyStore,
    KeyStoreError,
    keychain_service,
)
from pooka.startup import ensure_workspace

log = structlog.get_logger()

HomeOption = Annotated[
    Path | None,
    typer.Option(
        "--home",
        help="The install to use. Default: $POOKA_HOME, else ~/.pooka.",
    ),
]

secret_app = typer.Typer(
    help="Set the Workspace's Secrets.",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)
auth_app = typer.Typer(
    help="Choose how Runs reach the model.",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)


@dataclass
class Services:
    """What the commands reach outside the process through; tests pass fakes."""

    key_store: KeyStore


def _key_store(context: typer.Context) -> KeyStore:
    services = context.obj
    if isinstance(services, Services):
        return services.key_store
    return KeychainKeyStore()


def _fail(message: str) -> typer.Exit:
    typer.echo(f"error: {message}", err=True)
    return typer.Exit(code=1)


async def _open(home: Home) -> tuple[Database, str, Config]:
    """Migrate if need be, open the database and find the install's Workspace."""
    config = load_config(home)
    require_not_newer(home.db_file)
    upgrade(home.db_file)
    db = Database(home.db_file)
    workspace_id = await ensure_workspace(db, config, lambda: uuid.uuid4().hex)
    return db, workspace_id, config


@secret_app.command("set")
def secret_set(context: typer.Context, name: str, home: HomeOption = None) -> None:
    """Store a Secret read from standard input. Its value is never shown again."""
    installed = Home(resolve_home(home, os.environ, Path.home()))
    value = sys.stdin.read().removesuffix("\n")
    if not value:
        raise _fail("no value on standard input")

    async def store() -> None:
        db, workspace_id, config = await _open(installed)
        try:
            secrets = SqliteSecretStore(
                _key_store(context),
                service=keychain_service(config.install_name, installed),
            )
            async with db.begin() as session:
                await secrets.set(session, workspace_id, name, value)
        finally:
            await db.close()

    try:
        anyio.run(store)
    except (ConfigError, DatabaseNewerError, KeyStoreError, SQLAlchemyError) as error:
        raise _fail(_safe(error)) from None
    log.info("secret.set", name=name)
    typer.echo(f"Stored secret {name}")


@auth_app.command("mode")
def auth_mode(mode: str, home: HomeOption = None) -> None:
    """Set the Workspace's auth mode: `api_key` or `plan`."""
    if mode not in get_args(AuthMode):
        raise typer.BadParameter(
            f"expected one of {', '.join(get_args(AuthMode))}", param_hint="MODE"
        )
    chosen: AuthMode = "api_key" if mode == "api_key" else "plan"
    installed = Home(resolve_home(home, os.environ, Path.home()))

    async def change() -> None:
        db, workspace_id, _config = await _open(installed)
        try:
            async with db.begin() as session:
                await set_auth_mode(session, workspace_id, chosen)
        finally:
            await db.close()

    try:
        anyio.run(change)
    except (ConfigError, DatabaseNewerError, SQLAlchemyError) as error:
        raise _fail(_safe(error)) from None
    log.info("auth.mode", mode=chosen)
    typer.echo(f"Auth mode is {chosen}")


def _safe(error: Exception) -> str:
    """Describe a failure by its kind, because a database error can quote the value."""
    if isinstance(error, SQLAlchemyError):
        return "the database refused the write"
    return str(error)
