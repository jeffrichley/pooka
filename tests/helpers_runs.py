import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from helpers import FakeClock
from pooka.config import Config
from pooka.core.run import Run
from pooka.core.team import export_team, import_team
from pooka.core.wake import Wake, write_wake
from pooka.home import Home
from pooka.init import init_home
from pooka.shape import load_shape
from pooka.startup import ServerState, prepare
from pooka.supervisor import InMemoryRunTokens, RunSupervisor, RunTokens, Timings

FAKE_WORKER = Path(__file__).parent / "fake_worker.py"

TEAM_YAML = """\
name: hello
agents:
  - name: lead
    lead: true
    instructions: Shape the team.
    model: claude-sonnet-4-5
  - name: scribe
    instructions: Append a line to notes.md.
    model: claude-haiku-4-5
    network_allowlist: [example.com]
    schedules:
      - cron: "*/5 * * * *"
  - name: runner
    instructions: Run the checks.
    model: claude-haiku-4-5
    shell: true
"""

RESULT: dict[str, Any] = {
    "type": "result",
    "outcome": "succeeded",
    "model": "claude-haiku-4-5",
    "turns": 3,
    "usage": {
        "input_tokens": 100,
        "output_tokens": 40,
        "cache_read_tokens": 7,
        "cache_creation_tokens": 5,
    },
    "cost_usd": 0.0123,
    "session_id": "sess-1",
    "compactions": 2,
}

STARTED: dict[str, Any] = {"type": "started", "session_id": "sess-1"}
MESSAGE: dict[str, Any] = {
    "type": "message",
    "role": "assistant",
    "data": {"text": "hello"},
}


def play(tmp_path: Path, **scenario: Any) -> list[str]:
    """Write a scenario for the fake worker and return the command that plays it."""
    path = tmp_path / f"scenario-{len(list(tmp_path.glob('scenario-*.json')))}.json"
    path.write_text(json.dumps(scenario))
    return [sys.executable, str(FAKE_WORKER), str(path)]


def success(**changes: Any) -> dict[str, Any]:
    """A scenario that succeeds with `RESULT`, with `changes` laid over it."""
    return {"events": [STARTED, MESSAGE, {**RESULT, **changes}], "exit_code": 0}


def transcript_lines(home: Home, run: Run) -> list[dict[str, Any]]:
    assert run.transcript is not None
    text = (home.root / run.transcript).read_text()
    return [json.loads(line) for line in text.splitlines()]


class RecordingTokens:
    """A token issuer that records what it issued and revoked."""

    def __init__(self) -> None:
        self.issued: list[tuple[str, str]] = []
        self.revoked: list[str] = []

    def issue(self, run_id: str) -> str:
        token = f"placeholder-{len(self.issued)}"
        self.issued.append((run_id, token))
        return token

    def revoke(self, run_id: str) -> None:
        self.revoked.append(run_id)


PROXY_URL = "http://127.0.0.1:9999"
FAST = Timings(interrupt_grace=0.3, terminate_grace=0.3, wall_clock_cap=None)


async def seed_server(
    install_root: Path, *, timezone: str = "UTC", team_yaml: str = TEAM_YAML
) -> ServerState:
    """A started server whose Workspace has the `hello` Team (or `team_yaml`'s)."""
    config = Config.defaults(dev=True, timezone=timezone)
    install = Home(install_root)
    init_home(install, config)
    state = await prepare(install, config, FakeClock())
    async with state.db.begin() as session:
        await import_team(
            session, state.workspace_id, load_shape(team_yaml), install.teams
        )
    return state


def supervisor_for(
    state: ServerState,
    command: list[str],
    *,
    tokens: RunTokens | None = None,
    clock: FakeClock | None = None,
    timings: Timings = FAST,
) -> RunSupervisor:
    return RunSupervisor(
        db=state.db,
        home=state.home,
        workspace_id=state.workspace_id,
        gate=state.runs,
        clock=clock or FakeClock(),
        tokens=tokens or InMemoryRunTokens(),
        proxy_url=PROXY_URL,
        worker_command=command,
        timings=timings,
    )


async def agent_id(state: ServerState, name: str, team: str = "hello") -> str:
    """The stable id of one of the seeded Team's Agents."""
    async with state.db.begin() as session:
        shape = await export_team(session, state.workspace_id, team)
    found = next(a.id for a in shape.agents if a.name == name)
    assert found is not None
    return found


async def seed_wake(
    state: ServerState, agent: str, wake_id: str, now: datetime
) -> Wake:
    """Write a pending wake for one of the seeded Team's Agents, through the core."""
    async with state.db.begin() as session:
        return await write_wake(
            session,
            state.workspace_id,
            wake_id=wake_id,
            agent_id=await agent_id(state, agent),
            source="schedule",
            schedule_id=None,
            slot=None,
            due_at=now,
            now=now,
        )
