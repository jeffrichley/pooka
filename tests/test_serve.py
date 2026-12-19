"""`pooka serve`: the health endpoint, the loopback listener and the CLI's refusals."""

from pathlib import Path

import anyio
import httpx
import pytest
from fastapi import FastAPI
from typer.testing import CliRunner

from helpers import FakeClock, stamp_database
from pooka.cli import app
from pooka.config import Config
from pooka.db.migrate import upgrade
from pooka.home import Home
from pooka.init import init_home
from pooka.serve import build_server
from pooka.startup import ServeLock, prepare
from pooka.web import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, Config.defaults(dev=True, timezone="UTC"))
    return installed


def client(web: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=web), base_url="http://test"
    )


async def test_health_needs_no_sign_in_and_reports_runs_allowed(install: Home) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )

    async with client(create_app(state)) as http:
        response = await http.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "up": True,
        "migrated": True,
        "runs": {"allowed": True, "reason": None},
        "auth_mode": "api_key",
    }
    await state.close()


async def test_health_says_why_runs_are_refused(install: Home) -> None:
    async def sandbox(_home: Home, _config: Config) -> str | None:
        return "sandbox pre-flight failed"

    state = await prepare(
        install,
        Config.defaults(dev=True, timezone="UTC"),
        FakeClock(),
        preflights=[sandbox],
    )

    async with client(create_app(state)) as http:
        response = await http.get("/api/health")

    assert response.json()["runs"] == {
        "allowed": False,
        "reason": "sandbox pre-flight failed",
    }
    await state.close()


async def test_the_listener_binds_loopback_only_and_answers_health(
    install: Home,
) -> None:
    state = await prepare(
        install, Config.defaults(dev=True, timezone="UTC"), FakeClock()
    )
    server = build_server(state, port=0)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(server.serve)
        with anyio.fail_after(10):
            while not server.started:
                await anyio.sleep(0.01)
        host, port = server.servers[0].sockets[0].getsockname()[:2]
        async with httpx.AsyncClient() as http:
            response = await http.get(f"http://127.0.0.1:{port}/api/health")
        server.should_exit = True

    assert host == "127.0.0.1"
    assert response.json()["up"] is True
    await state.close()


def make_install(cli: CliRunner, home: Path) -> None:
    assert cli.invoke(app, ["init", "--home", str(home), "--dev"]).exit_code == 0


def test_serve_refuses_a_home_with_no_install(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(app, ["serve", "--home", str(home)])

    assert result.exit_code == 1


def test_a_second_serve_on_the_same_home_refuses_to_start(
    cli: CliRunner, home: Path
) -> None:
    make_install(cli, home)

    with ServeLock(Home(home)):
        result = cli.invoke(app, ["serve", "--home", str(home)])

    assert result.exit_code == 1


def test_serve_refuses_a_database_newer_than_the_code(
    cli: CliRunner, home: Path
) -> None:
    make_install(cli, home)
    upgrade(Home(home).db_file)
    stamp_database(Home(home).db_file, "9999")

    result = cli.invoke(app, ["serve", "--home", str(home)])

    assert result.exit_code == 1
