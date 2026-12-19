"""Sign-in: the identity header, the Person binding, `/api/me` and `pooka login reset`."""

from collections.abc import AsyncIterator
from pathlib import Path

import anyio
import httpx
import pytest
from click.testing import Result
from typer.testing import CliRunner

from helpers import FakeClock
from pooka.cli import app
from pooka.config import Config
from pooka.core.person import SubjectRefusedError, sign_in, unbind_person
from pooka.home import Home
from pooka.identity import DEV_SUBJECT
from pooka.init import init_home
from pooka.startup import ServerState, prepare
from pooka.web import create_app

pytestmark = pytest.mark.anyio

TAILSCALE_HEADER = "Tailscale-User-Login"


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, Config.defaults(dev=False, timezone="UTC"))
    return installed


@pytest.fixture
async def state(install: Home) -> AsyncIterator[ServerState]:
    started = await prepare(
        install, Config.defaults(dev=False, timezone="UTC"), FakeClock()
    )
    yield started
    await started.close()


def client(state: ServerState) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(state)), base_url="http://test"
    )


async def test_no_identity_header_is_refused_with_401(state: ServerState) -> None:
    async with client(state) as http:
        response = await http.get("/api/me")

    assert response.status_code == 401


async def test_an_empty_identity_header_is_refused_with_401(state: ServerState) -> None:
    async with client(state) as http:
        response = await http.get("/api/me", headers={TAILSCALE_HEADER: ""})

    assert response.status_code == 401


async def test_the_first_subject_binds_and_is_shown_by_me(state: ServerState) -> None:
    async with client(state) as http:
        response = await http.get("/api/me", headers={TAILSCALE_HEADER: "ada@example"})

    assert response.status_code == 200
    assert response.json()["subject"] == "ada@example"
    assert response.json()["workspace_id"] == state.workspace_id


async def test_the_same_subject_again_gets_me(state: ServerState) -> None:
    headers = {TAILSCALE_HEADER: "ada@example"}
    async with client(state) as http:
        first = await http.get("/api/me", headers=headers)
        second = await http.get("/api/me", headers=headers)

    assert second.status_code == 200
    assert second.json() == first.json()


async def test_a_different_subject_is_refused_with_403(state: ServerState) -> None:
    async with client(state) as http:
        await http.get("/api/me", headers={TAILSCALE_HEADER: "ada@example"})
        response = await http.get("/api/me", headers={TAILSCALE_HEADER: "eve@example"})

    assert response.status_code == 403


async def test_a_refused_subject_does_not_unseat_the_person(state: ServerState) -> None:
    async with client(state) as http:
        await http.get("/api/me", headers={TAILSCALE_HEADER: "ada@example"})
        await http.get("/api/me", headers={TAILSCALE_HEADER: "eve@example"})
        response = await http.get("/api/me", headers={TAILSCALE_HEADER: "ada@example"})

    assert response.status_code == 200


async def test_health_still_needs_no_sign_in(state: ServerState) -> None:
    async with client(state) as http:
        response = await http.get("/api/health")

    assert response.status_code == 200


async def test_the_dev_adapter_signs_in_with_its_fixed_subject(install: Home) -> None:
    dev = Config.defaults(dev=True, timezone="UTC")
    state = await prepare(install, dev, FakeClock())

    async with client(state) as http:
        response = await http.get("/api/me")

    assert response.status_code == 200
    assert response.json()["subject"] == DEV_SUBJECT
    await state.close()


def test_serve_refuses_the_dev_adapter_on_an_install_without_dev_install(
    cli: CliRunner, install: Home
) -> None:
    text = install.config_file.read_text().replace(
        'login_adapter = "tailscale"', 'login_adapter = "dev"'
    )
    install.config_file.write_text(text)

    result = cli.invoke(app, ["serve", "--home", str(install.root)])

    assert result.exit_code == 1


async def test_login_reset_unbinds_and_the_next_sign_in_binds_again(
    cli: CliRunner, install: Home, state: ServerState
) -> None:
    async with client(state) as http:
        await http.get("/api/me", headers={TAILSCALE_HEADER: "ada@example"})
        gone = await anyio_run_reset(cli, install)
        other = await http.get("/api/me", headers={TAILSCALE_HEADER: "eve@example"})

    assert gone.exit_code == 0
    assert other.status_code == 200
    assert other.json()["subject"] == "eve@example"


async def anyio_run_reset(cli: CliRunner, install: Home) -> Result:
    return await anyio.to_thread.run_sync(
        lambda: cli.invoke(app, ["login", "reset", "--home", str(install.root)])
    )


def test_login_reset_with_no_install_refuses(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(app, ["login", "reset", "--home", str(home)])

    assert result.exit_code == 1


async def test_login_reset_with_nobody_bound_succeeds(
    cli: CliRunner, install: Home, state: ServerState
) -> None:
    result = await anyio_run_reset(cli, install)

    assert result.exit_code == 0


async def test_two_first_sign_ins_at_once_bind_exactly_one_person(
    state: ServerState,
) -> None:
    codes: list[int] = []

    async def visit(who: str) -> None:
        async with client(state) as http:
            response = await http.get("/api/me", headers={TAILSCALE_HEADER: who})
        codes.append(response.status_code)

    async with anyio.create_task_group() as tasks:
        for who in ("ada@example", "eve@example"):
            tasks.start_soon(visit, who)

    assert sorted(codes) == [200, 403]


async def test_many_first_sign_ins_at_once_never_fail_and_bind_one_subject(
    state: ServerState,
) -> None:
    """The losers of the race read the winner's Person: no error, only a refusal."""
    outcomes: dict[str, str] = {}

    async def visit(who: str) -> None:
        try:
            async with state.db.begin() as session:
                person = await sign_in(session, state.workspace_id, who)
            outcomes[who] = person.subject
        except SubjectRefusedError:
            outcomes[who] = "refused"

    for round_ in range(10):
        outcomes.clear()
        async with anyio.create_task_group() as tasks:
            for number in range(12):
                tasks.start_soon(visit, f"person-{round_}-{number}@example")

        accepted = [who for who, result in outcomes.items() if result == who]
        assert len(outcomes) == 12
        assert len(accepted) == 1
        assert set(outcomes.values()) == {accepted[0], "refused"}
        async with state.db.begin() as session:
            assert await unbind_person(session, state.workspace_id)
