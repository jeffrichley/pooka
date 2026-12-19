"""Running `pooka serve` as a login service: the `ServiceManager` seam and its launchd adapter."""

import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pooka.config import Config
from pooka.home import HOME_ENV_VAR, Home
from pooka.scheduler import SHUTDOWN_GRACE_SECONDS


class ServiceError(Exception):
    """The service manager could not do what was asked."""


@dataclass(frozen=True)
class ServiceStatus:
    """What the service manager knows about one Install's service."""

    installed: bool
    running: bool


class ServiceManager(Protocol):
    """Keeps one Install's `pooka serve` running at login and after a crash."""

    def install(self, home: Home, config: Config) -> None:
        """Write and start the service, replacing any earlier one for this label."""
        ...

    def uninstall(self, config: Config) -> None:
        """Stop and remove the service. The home is left untouched."""
        ...

    def restart(self, config: Config) -> None:
        """Restart the service, for example to apply an upgrade."""
        ...

    def status(self, config: Config) -> ServiceStatus:
        """Say whether the service is installed and running."""
        ...


class CommandRunner(Protocol):
    """Runs one program and reports how it ended."""

    def __call__(self, args: list[str]) -> "CommandResult":
        """Run `args` and wait."""
        ...


@dataclass(frozen=True)
class CommandResult:
    """How a program ended."""

    returncode: int
    output: str


def run_command(args: list[str]) -> CommandResult:
    """Run a program for real.

    Args:
        args: The program and its arguments.

    Returns:
        Its exit code and combined output.
    """
    done = subprocess.run(
        args,
        capture_output=True,
        text=True,
        check=False,
    )
    return CommandResult(done.returncode, done.stdout + done.stderr)


def tailscale_serve_command(config: Config) -> str:
    """Spell the `tailscale serve` command that puts this Install on the tailnet.

    Args:
        config: The Install's settings.

    Returns:
        The exact command to run.
    """
    return (
        f"tailscale serve --bg --https={config.tailscale_https_port} "
        f"http://127.0.0.1:{config.web_port}"
    )


EXIT_TIMEOUT_MARGIN_SECONDS = 30
"""What launchd waits beyond the shutdown grace before it SIGKILLs `pooka serve`."""


def build_plist(home: Home, config: Config, program: list[str]) -> dict[str, object]:
    """Describe the launchd agent for one Install.

    Args:
        home: The Install's home.
        config: The Install's settings.
        program: The command that runs `pooka serve`.

    Returns:
        The plist as data.
    """
    return {
        "Label": config.launchd_label,
        "ProgramArguments": [*program, "serve"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ExitTimeOut": int(SHUTDOWN_GRACE_SECONDS + EXIT_TIMEOUT_MARGIN_SECONDS),
        "EnvironmentVariables": {HOME_ENV_VAR: str(home.root)},
        "StandardOutPath": str(home.logs / "serve.out.log"),
        "StandardErrorPath": str(home.logs / "serve.err.log"),
    }


@dataclass(frozen=True)
class LaunchdServiceManager:
    """The launchd adapter: one agent plist per Install, driven with `launchctl`."""

    agents_dir: Path
    uid: int
    program: list[str]
    run: CommandRunner = run_command

    def plist_path(self, config: Config) -> Path:
        """Where this Install's agent plist lives."""
        return self.agents_dir / f"{config.launchd_label}.plist"

    def _target(self, config: Config) -> str:
        return f"gui/{self.uid}/{config.launchd_label}"

    def _launchctl(self, *args: str) -> CommandResult:
        return self.run(["launchctl", *args])

    def _require(self, result: CommandResult, what: str) -> None:
        if result.returncode != 0:
            message = f"launchctl {what} failed: {result.output.strip()}"
            raise ServiceError(message)

    def install(self, home: Home, config: Config) -> None:
        """Write the plist and `launchctl bootstrap` it, replacing a loaded one."""
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        home.logs.mkdir(parents=True, exist_ok=True)
        path = self.plist_path(config)
        path.write_bytes(plistlib.dumps(build_plist(home, config, self.program)))
        # A loaded agent makes bootstrap fail, so unload first; no agent is fine.
        self._launchctl("bootout", self._target(config))
        self._require(
            self._launchctl("bootstrap", f"gui/{self.uid}", str(path)), "bootstrap"
        )

    def uninstall(self, config: Config) -> None:
        """`launchctl bootout` the agent and delete its plist, nothing else."""
        self._launchctl("bootout", self._target(config))
        self.plist_path(config).unlink(missing_ok=True)

    def restart(self, config: Config) -> None:
        """`launchctl kickstart -k`: kill and start the agent again."""
        self._require(
            self._launchctl("kickstart", "-k", self._target(config)), "kickstart"
        )

    def status(self, config: Config) -> ServiceStatus:
        """Ask `launchctl print` whether the agent is loaded and running."""
        installed = self.plist_path(config).is_file()
        result = self._launchctl("print", self._target(config))
        running = result.returncode == 0 and "state = running" in result.output
        return ServiceStatus(installed=installed, running=running)
