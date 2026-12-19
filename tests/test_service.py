"""The launchd adapter, checked as data against a fake `launchctl` and a temp agents dir."""

import plistlib
from pathlib import Path

import pytest

from helpers import FakeLaunchctl
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.scheduler import SHUTDOWN_GRACE_SECONDS
from pooka.service import (
    LaunchdServiceManager,
    ServiceError,
    build_plist,
    tailscale_serve_command,
)

PROGRAM = ["/usr/local/bin/pooka"]
UID = 501


@pytest.fixture
def config() -> Config:
    return Config.defaults(dev=True, timezone="UTC")


@pytest.fixture
def installed(home: Path, config: Config) -> Home:
    root = Home(home)
    init_home(root, config)
    return root


def manager(tmp_path: Path, launchctl: FakeLaunchctl) -> LaunchdServiceManager:
    return LaunchdServiceManager(
        agents_dir=tmp_path / "LaunchAgents", uid=UID, program=PROGRAM, run=launchctl
    )


def test_the_plist_runs_serve_at_load_and_keeps_it_alive(
    installed: Home, config: Config
) -> None:
    plist = build_plist(installed, config, PROGRAM)

    assert plist["Label"] == config.launchd_label
    assert plist["ProgramArguments"] == [*PROGRAM, "serve"]
    assert plist["RunAtLoad"] is True
    assert plist["KeepAlive"] is True


def test_the_plist_waits_for_the_shutdown_grace_before_launchd_kills(
    installed: Home, config: Config
) -> None:
    plist = build_plist(installed, config, PROGRAM)

    assert plist["ExitTimeOut"] > SHUTDOWN_GRACE_SECONDS  # type: ignore[operator]  # object-valued plist dict


def test_the_plist_names_the_home_and_logs_into_it(
    installed: Home, config: Config
) -> None:
    plist = build_plist(installed, config, PROGRAM)

    assert plist["EnvironmentVariables"] == {"POOKA_HOME": str(installed.root)}
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert Path(str(plist[key])).parent == installed.logs


def test_install_writes_the_plist_where_launchd_looks(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    manager(tmp_path, FakeLaunchctl()).install(installed, config)

    written = tmp_path / "LaunchAgents" / f"{config.launchd_label}.plist"
    assert plistlib.loads(written.read_bytes()) == build_plist(
        installed, config, PROGRAM
    )


def test_install_bootstraps_the_agent_into_the_user_domain(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    launchctl = FakeLaunchctl()
    manager(tmp_path, launchctl).install(installed, config)

    plist = str(tmp_path / "LaunchAgents" / f"{config.launchd_label}.plist")
    assert launchctl.calls[-1] == ["launchctl", "bootstrap", f"gui/{UID}", plist]


def test_install_replaces_an_agent_that_is_already_loaded(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    launchctl = FakeLaunchctl()
    manager(tmp_path, launchctl).install(installed, config)

    verbs = [call[1] for call in launchctl.calls]
    assert verbs == ["bootout", "bootstrap"]


def test_a_failed_bootstrap_is_an_error(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    launchctl = FakeLaunchctl(failing=("bootstrap",))

    with pytest.raises(ServiceError):
        manager(tmp_path, launchctl).install(installed, config)


def test_uninstall_removes_the_agent_and_leaves_every_file_in_the_home(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    launchctl = FakeLaunchctl()
    service = manager(tmp_path, launchctl)
    service.install(installed, config)
    before = sorted(installed.root.rglob("*"))

    service.uninstall(config)

    assert launchctl.calls[-1] == [
        "launchctl",
        "bootout",
        f"gui/{UID}/{config.launchd_label}",
    ]
    assert not service.plist_path(config).exists()
    assert sorted(installed.root.rglob("*")) == before


def test_uninstall_with_nothing_installed_is_quiet(
    tmp_path: Path, config: Config
) -> None:
    manager(tmp_path, FakeLaunchctl(failing=("bootout",))).uninstall(config)


def test_restart_kickstarts_the_agent(tmp_path: Path, config: Config) -> None:
    launchctl = FakeLaunchctl()
    manager(tmp_path, launchctl).restart(config)

    assert launchctl.calls == [
        ["launchctl", "kickstart", "-k", f"gui/{UID}/{config.launchd_label}"]
    ]


def test_a_failed_kickstart_is_an_error(tmp_path: Path, config: Config) -> None:
    with pytest.raises(ServiceError):
        manager(tmp_path, FakeLaunchctl(failing=("kickstart",))).restart(config)


def test_status_is_running_when_launchd_says_so(
    tmp_path: Path, installed: Home, config: Config
) -> None:
    service = manager(tmp_path, FakeLaunchctl(print_output="\tstate = running\n"))
    service.install(installed, config)

    assert service.status(config).running is True
    assert service.status(config).installed is True


def test_status_is_not_running_when_launchd_does_not_know_the_agent(
    tmp_path: Path, config: Config
) -> None:
    status = manager(tmp_path, FakeLaunchctl(failing=("print",))).status(config)

    assert status.running is False
    assert status.installed is False


def test_the_tailscale_command_names_this_installs_ports() -> None:
    plain = Config.defaults(dev=False, timezone="UTC")
    dev = Config.defaults(dev=True, timezone="UTC")

    assert tailscale_serve_command(plain) == (
        "tailscale serve --bg --https=443 http://127.0.0.1:8420"
    )
    assert tailscale_serve_command(dev) == (
        "tailscale serve --bg --https=8443 http://127.0.0.1:8430"
    )
