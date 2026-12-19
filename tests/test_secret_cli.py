"""`pooka secret set` and `pooka auth mode`: what a person sees, and what they never do."""

from pathlib import Path

import anyio
import httpx
import pytest
import structlog
import structlog.testing
from sqlalchemy import select
from typer.testing import CliRunner

from helpers import FakeClock
from helpers_secrets import MemoryKeyStore
from pooka.cli import app
from pooka.cli_secret import Services
from pooka.config import Config, load_config
from pooka.core.secrets import SqliteSecretStore
from pooka.db.engine import Database
from pooka.db.models import WorkspaceRow
from pooka.home import Home
from pooka.keystore import KeyStoreError, keychain_service
from pooka.startup import prepare
from pooka.web import create_app

PLAINTEXT = "sk-ant-oat01-do-not-leak"


class BrokenKeyStore:
    def get_or_create(self, service: str) -> bytes:
        message = f"keychain down for {service}"
        raise KeyStoreError(message)


@pytest.fixture
def install(cli: CliRunner, home: Path) -> Home:
    assert cli.invoke(app, ["init", "--home", str(home), "--dev"]).exit_code == 0
    return Home(home)


def set_secret(
    cli: CliRunner, install: Home, keys: object, value: str = PLAINTEXT
) -> object:
    return cli.invoke(
        app,
        ["secret", "set", "model-credential", "--home", str(install.root)],
        input=value + "\n",
        obj=Services(key_store=keys),  # type: ignore[arg-type]
    )


def test_a_secret_set_on_the_cli_is_read_back_through_the_core(
    cli: CliRunner, install: Home
) -> None:
    keys = MemoryKeyStore()
    result = set_secret(cli, install, keys)
    config = load_config(install)

    async def read() -> str:
        db = Database(install.db_file)
        try:
            async with db.begin() as session:
                workspace_id = (
                    await session.execute(select(WorkspaceRow.id))
                ).scalar_one()
                return await SqliteSecretStore(
                    keys, service=keychain_service(config.install_name, install)
                ).get(session, workspace_id, "model-credential")
        finally:
            await db.close()

    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert anyio.run(read) == PLAINTEXT


def test_secret_set_prints_nothing_of_the_value(cli: CliRunner, install: Home) -> None:
    with structlog.testing.capture_logs() as logs:
        result = set_secret(cli, install, MemoryKeyStore())

    assert PLAINTEXT not in result.output  # type: ignore[attr-defined]
    assert PLAINTEXT not in repr(logs)


def test_the_value_is_not_in_the_database_file(cli: CliRunner, install: Home) -> None:
    set_secret(cli, install, MemoryKeyStore())

    assert PLAINTEXT.encode() not in install.db_file.read_bytes()


def test_an_error_does_not_show_the_value(cli: CliRunner, install: Home) -> None:
    result = set_secret(cli, install, BrokenKeyStore())

    assert result.exit_code == 1  # type: ignore[attr-defined]
    assert PLAINTEXT not in result.output  # type: ignore[attr-defined]


def test_an_unexpected_crash_does_not_dump_the_value(
    cli: CliRunner, install: Home
) -> None:
    class Crashing:
        def get_or_create(self, service: str) -> bytes:
            message = "unexpected"
            raise RuntimeError(message)

    result = set_secret(cli, install, Crashing())

    assert result.exit_code != 0  # type: ignore[attr-defined]
    assert PLAINTEXT not in result.output  # type: ignore[attr-defined]
    assert PLAINTEXT not in repr(result.exception)  # type: ignore[attr-defined]


def test_an_empty_stdin_is_refused(cli: CliRunner, install: Home) -> None:
    result = set_secret(cli, install, MemoryKeyStore(), value="")

    assert result.exit_code == 1  # type: ignore[attr-defined]


def test_secret_set_refuses_a_home_with_no_install(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(
        app,
        ["secret", "set", "x", "--home", str(home)],
        input="v\n",
        obj=Services(key_store=MemoryKeyStore()),
    )

    assert result.exit_code == 1


def test_an_unknown_auth_mode_is_refused(cli: CliRunner, install: Home) -> None:
    result = cli.invoke(app, ["auth", "mode", "nope", "--home", str(install.root)])

    assert result.exit_code == 2


@pytest.mark.parametrize("mode", ["api_key", "plan"])
def test_the_auth_mode_persists_and_health_shows_it(
    cli: CliRunner, install: Home, mode: str
) -> None:
    other = "plan" if mode == "api_key" else "api_key"
    cli.invoke(app, ["auth", "mode", other, "--home", str(install.root)])
    result = cli.invoke(app, ["auth", "mode", mode, "--home", str(install.root)])

    async def health() -> dict[str, object]:
        state = await prepare(
            install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
        )
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(state)),
                base_url="http://test",
            ) as http:
                return (await http.get("/api/health")).json()  # type: ignore[no-any-return]
        finally:
            await state.close()

    body = anyio.run(health)
    assert result.exit_code == 0
    assert body["auth_mode"] == mode
