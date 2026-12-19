"""The contract between the Run supervisor and the `pooka-run` worker (spec #55).

The supervisor starts one worker process per Run. Everything the two sides agree on is
in this module, as typed models, so the worker (#83) and the supervisor (#79) cannot
drift apart.

**Launch.** The worker's environment is built from nothing by the supervisor, at launch:
exactly the variables in `WORKER_ENV_VARS` and no others. The working directory is the
Team's directory.

**stdin.** One JSON document, a `RunSpec`, then EOF.

**stdout.** JSON lines, one `Event` each, flushed as they happen:

1. one `started` event, first;
2. any number of `message` events, one per model, tool or system message;
3. one `result` event, last, with the outcome, usage, cost, session id and compactions.

A line that is not a valid event is ignored. stderr is for the worker's own diagnostics;
the supervisor keeps only its tail, and only when a Run does not succeed.

**Exit code.** The worker's exit code says how the Run ended (`ExitCode`). The exit code
decides the outcome; the `result` event supplies the numbers. A worker that exits 0
without a `result` event or exits with an unknown code ends `failed`; one that dies on a
signal was cut off and ends `interrupted` (the scheduler retries it once).
The supervisor overrides all of this with `capped` when it ended the Run for the
wall-clock cap.

**Signals.** On SIGINT the worker interrupts the model turn, emits what it has and exits
(ideally with `ExitCode.CAPPED`). On SIGTERM it may exit at once.
"""

import sys
from datetime import datetime
from enum import IntEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pooka.shape import Caps, Continuity

Outcome = Literal[
    "succeeded", "failed", "interrupted", "capped", "rate-limited", "refused"
]
"""How a Run ended. A Run still going has no outcome. `interrupted` is never sent by a
worker: the supervisor and the scheduler record it when a Run was cut off (a worker that
died on a signal, a server stop or crash)."""

AuthMode = Literal["api_key", "plan"]
"""How the Workspace pays for the model. Same values as `core.workspace.AuthMode`; the
worker must not import the database layer, so the contract spells them itself."""

WORKER_ENV_VARS = (
    "PATH",
    "HOME",
    "TMPDIR",
    "LANG",
    "CLAUDE_CONFIG_DIR",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_AUTH_TOKEN",
)
"""The only variables a worker ever sees (spec #55, Run subprocess contract)."""


class ExitCode(IntEnum):
    """The worker's exit code. Anything else is a crash."""

    SUCCEEDED = 0
    FAILED = 1
    CAPPED = 10
    RATE_LIMITED = 11
    REFUSED = 12


_OUTCOME_OF: dict[int, Outcome] = {
    ExitCode.SUCCEEDED: "succeeded",
    ExitCode.FAILED: "failed",
    ExitCode.CAPPED: "capped",
    ExitCode.RATE_LIMITED: "rate-limited",
    ExitCode.REFUSED: "refused",
}


def outcome_for_exit_code(code: int | None) -> Outcome:
    """Map a worker's exit code to the Run's outcome.

    Args:
        code: The exit code, or `None` if it never exited normally.

    Returns:
        The outcome. An unknown code or `None` is `failed`; a signal death (negative) is `interrupted`.
    """
    if code is None:
        return "failed"
    if code < 0:
        return "interrupted"
    return _OUTCOME_OF.get(code, "failed")


WORKER_COMMAND = (sys.executable, "-m", "pooka.worker")
"""The worker's command line, from this install's own interpreter. The worker's
environment is built from nothing, so its PATH could never find a `pooka-run` command."""

PLAIN_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
PLAIN_LANG = "en_US.UTF-8"


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunSpec(_Contract):
    """Everything one worker needs, written to its stdin as JSON."""

    run_id: str
    team: str
    agent: str
    instructions: str
    model: str
    cwd: str
    """The Team's directory: the working directory, and the only place it writes."""
    runtime_dir: str
    """The Agent's runtime folder, which becomes `CLAUDE_CONFIG_DIR`."""
    home_root: str
    """The Pooka home. Everything under it but `cwd` is out of the worker's reach."""
    owner_home: str
    """The owner's own home folder, whose credential folders are denied. The worker's
    `HOME` is the runtime folder, so it cannot find this itself."""
    auth_mode: AuthMode
    """A budget cap applies only on `api_key`; a plan login has none."""
    allowed_tools: list[str]
    network_allowlist: list[str]
    continuity: Continuity
    session_id: str | None = None
    """The session to resume. `None` starts a new one."""
    caps: Caps
    compaction_window: int
    proxy_url: str
    proxy_token: str = Field(repr=False)
    """The Run's placeholder token. The real credential never reaches the worker."""
    started_at: datetime | None = None
    """When the Run started, from the injected clock. A Run that has it is told the
    time (the Agent may have no shell to read a clock)."""
    timezone: str = "UTC"
    """The Workspace's IANA timezone, in which `started_at` is told to the Agent."""
    prompt: str | None = None
    """What the Agent is woken with. `None`: the worker's usual wake-up prompt."""


class Usage(_Contract):
    """Token counts for a Run."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0


class StartedEvent(_Contract):
    """The worker is up and the session exists."""

    type: Literal["started"] = "started"
    session_id: str | None = None
    model: str | None = None


class MessageEvent(_Contract):
    """One message of the session, in the worker's own words, for the transcript."""

    type: Literal["message"] = "message"
    role: Literal["assistant", "user", "system"]
    data: dict[str, Any] = Field(default_factory=dict)


class ResultEvent(_Contract):
    """The final result. The exit code, not this, decides the outcome."""

    type: Literal["result"] = "result"
    outcome: Outcome
    model: str | None = None
    turns: int = 0
    usage: Usage = Field(default_factory=Usage)
    cost_usd: float = 0.0
    """The worker's estimate. On a plan login it is computed, not billed."""
    session_id: str | None = None
    compactions: int = 0
    reset_at: datetime | None = None
    """When a rate limit lifts, for `rate-limited`."""
    error: str | None = None


Event = Annotated[
    StartedEvent | MessageEvent | ResultEvent, Field(discriminator="type")
]
"""One line of the worker's stdout."""


def temp_dir(spec: RunSpec) -> str:
    """Where the Agent's shell writes scratch files: a folder of the Team's directory.

    Not under the runtime folder: that is denied for writes (the Agent must not edit
    its own sessions or config), and the sandbox cannot let one subfolder back in.

    Args:
        spec: The Run's spec.

    Returns:
        The folder, `<Team directory>/.tmp/<agent>`.
    """
    return f"{spec.cwd}/.tmp/{spec.agent}"


def worker_environment(spec: RunSpec) -> dict[str, str]:
    """Build the worker's whole environment from nothing.

    The SDK always merges its parent's environment, so the minimal environment has to
    exist at the launch of the process (notes/sdk.md). `HOME` is the Agent's runtime
    folder, never the owner's.

    Args:
        spec: The Run's spec.

    Returns:
        Exactly the variables in `WORKER_ENV_VARS`.
    """
    return {
        "PATH": PLAIN_PATH,
        "HOME": spec.runtime_dir,
        "TMPDIR": temp_dir(spec),
        "LANG": PLAIN_LANG,
        "CLAUDE_CONFIG_DIR": spec.runtime_dir,
        "ANTHROPIC_BASE_URL": spec.proxy_url,
        "ANTHROPIC_AUTH_TOKEN": spec.proxy_token,
    }
