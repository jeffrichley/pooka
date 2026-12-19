"""The sandbox pre-flight: the probe seam, the real probe's mapping, and Runs refused."""

import stat
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from helpers import FakeClock
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.sandbox import SANDBOX_PREFLIGHT_FAILED, SeatbeltProbe, sandbox_preflight
from pooka.serve import PREFLIGHTS
from pooka.startup import prepare
from pooka.web import create_app

pytestmark = pytest.mark.anyio

CONFIG = Config.defaults(dev=True, timezone="UTC")


class FakeProbe:
    def __init__(self, *, works: bool) -> None:
        self.works = works

    async def works_here(self) -> bool:
        return self.works


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, CONFIG)
    return installed


def client(web: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=web), base_url="http://test"
    )


async def health_runs(install: Home, probe: FakeProbe) -> dict[str, object]:
    state = await prepare(
        install, CONFIG, FakeClock(), preflights=[sandbox_preflight(probe)]
    )
    async with client(create_app(state)) as http:
        response = await http.get("/api/health")
    await state.close()
    return response.json()["runs"]


async def test_a_failing_probe_refuses_runs_and_health_says_why(
    install: Home,
) -> None:
    runs = await health_runs(install, FakeProbe(works=False))

    assert runs == {"allowed": False, "reason": SANDBOX_PREFLIGHT_FAILED}


async def test_the_reason_is_sandbox_pre_flight_failed() -> None:
    assert SANDBOX_PREFLIGHT_FAILED == "sandbox pre-flight failed"


async def test_a_passing_probe_allows_runs(install: Home) -> None:
    runs = await health_runs(install, FakeProbe(works=True))

    assert runs == {"allowed": True, "reason": None}


async def test_serve_wires_the_sandbox_pre_flight_into_start_up() -> None:
    assert len(PREFLIGHTS) >= 1


def script(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "sandbox-exec"
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


async def test_probe_passes_when_the_command_exits_zero(tmp_path: Path) -> None:
    probe = SeatbeltProbe(executable=script(tmp_path, "exit 0"))

    assert await probe.works_here() is True


@pytest.mark.parametrize("code", [1, 71])
async def test_probe_fails_on_any_nonzero_exit(tmp_path: Path, code: int) -> None:
    probe = SeatbeltProbe(executable=script(tmp_path, f"exit {code}"))

    assert await probe.works_here() is False


async def test_probe_fails_when_the_binary_is_missing(tmp_path: Path) -> None:
    probe = SeatbeltProbe(executable=tmp_path / "absent")

    assert await probe.works_here() is False


async def test_probe_fails_on_timeout(tmp_path: Path) -> None:
    probe = SeatbeltProbe(executable=script(tmp_path, "sleep 5"), timeout=0.2)

    assert await probe.works_here() is False


async def test_probe_hands_the_executable_the_allow_default_profile(
    tmp_path: Path,
) -> None:
    probe = SeatbeltProbe(
        executable=script(
            tmp_path,
            '[ "$1" = "-p" ] && [ "$2" = "(version 1)(allow default)" ] '
            '&& [ "$3" = "/usr/bin/true" ]',
        )
    )

    assert await probe.works_here() is True
