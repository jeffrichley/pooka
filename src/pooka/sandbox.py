"""The sandbox pre-flight (spec #55, Start-up sequence step 4).

On macOS the Claude CLI does not refuse to start when `sandbox-exec` is unusable: every
shell command just fails. So Pooka asks first, with the probe the CLI itself uses, and
refuses every Run when the answer is no.
"""

import asyncio
import contextlib
from pathlib import Path
from typing import Protocol

from pooka.config import Config
from pooka.home import Home
from pooka.startup import Preflight

SANDBOX_PREFLIGHT_FAILED = "sandbox pre-flight failed"
"""The reason health gives while Runs are refused for want of a sandbox."""

SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")
_PROFILE = "(version 1)(allow default)"
_PROBE_TIMEOUT_SECONDS = 10.0


class SandboxProbe(Protocol):
    """Asks whether a process can be put in the sandbox on this machine."""

    async def works_here(self) -> bool:
        """Say whether the sandbox can be applied.

        Returns:
            True if it can; False for any failure.
        """
        ...


class SeatbeltProbe:
    """Runs `/usr/bin/true` under `sandbox-exec` with an allow-everything profile.

    Exit 0 is a working sandbox. Any other exit (the CLI's own check watches for 71,
    sandbox_apply refused), a missing binary or a timeout is a failure.
    """

    def __init__(
        self,
        *,
        executable: Path = SANDBOX_EXEC,
        timeout: float = _PROBE_TIMEOUT_SECONDS,
    ) -> None:
        """Name the probe's command.

        Args:
            executable: The `sandbox-exec` binary.
            timeout: Seconds to wait before calling it a failure.
        """
        self._executable = executable
        self._timeout = timeout

    async def works_here(self) -> bool:
        """Run the probe.

        Returns:
            True if the command exited 0 in time.
        """
        try:
            process = await asyncio.create_subprocess_exec(
                str(self._executable),
                "-p",
                _PROFILE,
                "/usr/bin/true",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except OSError:
            return False
        try:
            return await asyncio.wait_for(process.wait(), self._timeout) == 0
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()
            return False


def sandbox_preflight(probe: SandboxProbe) -> Preflight:
    """Make the start-up check for step 4.

    Args:
        probe: How to ask whether the sandbox works.

    Returns:
        A pre-flight that refuses Runs when the probe fails.
    """

    async def preflight(_home: Home, _config: Config) -> str | None:
        return None if await probe.works_here() else SANDBOX_PREFLIGHT_FAILED

    return preflight
