"""`pooka service`, driven through the CLI with a fake service manager."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from typer.testing import CliRunner

from helpers import FakeServiceManager
from pooka.cli import app
from pooka.config import Config
from pooka.service import ServiceError, ServiceStatus
from pooka.service_cli import ServiceDeps, http_health
from pooka.startup import Health, RunsStatus

LABEL = "pooka.dev.serve"


@pytest.fixture
def installed(cli: CliRunner, home: Path) -> Path:
    cli.invoke(app, ["init", "--home", str(home), "--dev"])
    return home


def run(
    cli: CliRunner,
    home: Path,
    verb: str,
    manager: FakeServiceManager,
    health: Health | None = None,
):
    deps = ServiceDeps(manager=manager, health=lambda _config: health)
    return cli.invoke(app, ["service", verb, "--home", str(home)], obj=deps)


def test_install_installs_the_agent_and_prints_the_tailscale_command(
    cli: CliRunner, installed: Path
) -> None:
    manager = FakeServiceManager()

    result = run(cli, installed, "install", manager)

    assert result.exit_code == 0
    assert manager.calls == [("install", LABEL)]
    assert "tailscale serve --bg --https=8443 http://127.0.0.1:8430" in result.output


def test_uninstall_removes_the_agent_and_says_the_data_stays(
    cli: CliRunner, installed: Path
) -> None:
    manager = FakeServiceManager()
    before = sorted(installed.rglob("*"))

    result = run(cli, installed, "uninstall", manager)

    assert result.exit_code == 0
    assert manager.calls == [("uninstall", LABEL)]
    assert sorted(installed.rglob("*")) == before


def test_restart_restarts_the_agent(cli: CliRunner, installed: Path) -> None:
    manager = FakeServiceManager()

    result = run(cli, installed, "restart", manager)

    assert result.exit_code == 0
    assert manager.calls == [("restart", LABEL)]


def test_a_service_failure_is_an_error_exit(cli: CliRunner, installed: Path) -> None:
    class Failing(FakeServiceManager):
        def restart(self, config: Config) -> None:
            raise ServiceError("launchctl kickstart failed")

    result = run(cli, installed, "restart", Failing())

    assert result.exit_code == 1


def test_a_command_on_a_missing_install_is_an_error_exit(
    cli: CliRunner, home: Path
) -> None:
    result = run(cli, home, "status", FakeServiceManager())

    assert result.exit_code == 1


def test_status_says_running_and_runs_allowed(cli: CliRunner, installed: Path) -> None:
    health = Health(up=True, migrated=True, runs=RunsStatus(allowed=True))

    result = run(cli, installed, "status", FakeServiceManager(), health)

    assert "running: yes" in result.output
    assert "runs: allowed" in result.output


def test_status_shows_why_runs_are_refused(cli: CliRunner, installed: Path) -> None:
    refused = RunsStatus(allowed=False, reason="the canary failed")
    health = Health(up=True, migrated=True, runs=refused)

    result = run(cli, installed, "status", FakeServiceManager(), health)

    assert "runs: refused" in result.output
    assert "the canary failed" in result.output


def test_status_of_a_stopped_service_says_so_and_does_not_ask_it(
    cli: CliRunner, installed: Path
) -> None:
    stopped = FakeServiceManager(ServiceStatus(installed=True, running=False))
    health = Health(up=True, migrated=True, runs=RunsStatus(allowed=True))

    result = run(cli, installed, "status", stopped, health)

    assert "running: no" in result.output
    assert "runs: allowed" not in result.output


@contextmanager
def health_server(body: bytes) -> Iterator[int]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_http_health_reads_the_servers_health() -> None:
    body = json.dumps(
        {"up": True, "migrated": True, "runs": {"allowed": False, "reason": "why"}}
    ).encode()
    with health_server(body) as port:
        config = Config.defaults(dev=True, timezone="UTC").model_copy(
            update={"web_port": port}
        )

        health = http_health(config)

    assert health is not None
    assert health.runs.reason == "why"


def test_http_health_is_none_when_nothing_answers() -> None:
    with health_server(b"not json") as port:
        config = Config.defaults(dev=True, timezone="UTC").model_copy(
            update={"web_port": port}
        )

        assert http_health(config) is None
    assert http_health(config) is None
