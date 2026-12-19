"""The Run supervisor: starts each Run as a `pooka-run` worker and records what happens.

One `RunSupervisor.start` call is one Run, start to finish:

1. It refuses if the server's Runs are refused (a failed sandbox pre-flight or canary),
   with no Run record at all: nothing started, so there is nothing to record, and the
   scheduler keeps the wake pending.
2. It writes the `run` row, issues the Run's placeholder token, and launches the worker
   in an environment built from nothing (`run_contract.worker_environment`).
3. It writes the RunSpec to the worker's stdin and reads its JSON-line events, appending
   each to the transcript at `runs/<team>/<run>.jsonl`.
4. It enforces the wall-clock cap: SIGINT, a grace period, SIGTERM, a short second grace,
   and SIGKILL as the last resort. A Run stopped this way ends `capped`.
5. It maps the exit code to the outcome (`run_contract`), records usage and cost, and
   revokes the token.

The scheduler (#80) calls `start`; the key-injecting proxy (#82) implements `RunTokens`.
The wire format is in `pooka.run_contract`.
"""

import asyncio
import contextlib
import os
import secrets
import signal
import uuid
from asyncio.subprocess import Process
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Protocol

import structlog
from pydantic import TypeAdapter, ValidationError

from pooka.clock import Clock
from pooka.core.run import Run, create_run, finish_run, last_session_id, require_run
from pooka.core.team import export_team, find_team_id
from pooka.core.workspace import require_workspace
from pooka.db.engine import Database
from pooka.home import Home
from pooka.run_contract import (
    WORKER_COMMAND,
    Event,
    Outcome,
    ResultEvent,
    RunSpec,
    StartedEvent,
    outcome_for_exit_code,
    temp_dir,
    worker_environment,
)
from pooka.shape import Agent
from pooka.startup import RunsGate

log = structlog.get_logger()

_BASE_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep")
_SHELL_TOOL = "Bash"
_PRIVATE = 0o700
_PRIVATE_FILE = 0o600
_LINE_LIMIT = 32 * 1024 * 1024
_STDERR_TAIL_LINES = 20
_EVENT = TypeAdapter[Event](Event)


class RunsRefusedError(Exception):
    """The server is refusing Runs. The message is why."""


class AgentNotFoundError(Exception):
    """The Team has no Agent of that name."""


class RunTokens(Protocol):
    """Issues each Run its placeholder token. The proxy (#82) is the real adapter."""

    def issue(self, run_id: str) -> str:
        """Make a fresh placeholder token for a Run, valid until revoked.

        Args:
            run_id: The Run it belongs to.

        Returns:
            The token the worker authenticates to the proxy with.
        """
        ...

    def revoke(self, run_id: str) -> None:
        """End a Run's token.

        Args:
            run_id: The Run it belonged to.
        """
        ...


class InMemoryRunTokens:
    """Random tokens kept in memory: what `RunTokens` needs until the proxy exists."""

    def __init__(self) -> None:
        """Start with no tokens."""
        self._by_run: dict[str, str] = {}

    def issue(self, run_id: str) -> str:
        """Make a fresh placeholder token for a Run.

        Args:
            run_id: The Run it belongs to.

        Returns:
            The token.
        """
        token = f"pooka-run-{secrets.token_urlsafe(32)}"
        self._by_run[run_id] = token
        return token

    def revoke(self, run_id: str) -> None:
        """End a Run's token.

        Args:
            run_id: The Run it belonged to.
        """
        self._by_run.pop(run_id, None)

    def run_for(self, token: str) -> str | None:
        """Find the Run a live token belongs to.

        Args:
            token: A placeholder token.

        Returns:
            The Run's id, or `None` for an unknown or revoked token.
        """
        return next((r for r, t in self._by_run.items() if t == token), None)


@dataclass(frozen=True)
class Timings:
    """How long the supervisor waits. Tests inject short ones."""

    interrupt_grace: float = 30.0
    """Seconds between SIGINT and SIGTERM."""
    terminate_grace: float = 5.0
    """Seconds between SIGTERM and SIGKILL."""
    wall_clock_cap: float | None = None
    """Overrides every Agent's cap. `None`: each Agent's own `wall_clock_seconds`."""


@dataclass
class _Seen:
    started: StartedEvent | None = None
    result: ResultEvent | None = None


def _tools_for(agent: Agent) -> list[str]:
    return [*_BASE_TOOLS, _SHELL_TOOL] if agent.shell else list(_BASE_TOOLS)


def _signal(process: Process, which: signal.Signals, *, group: bool) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        if group:
            os.killpg(process.pid, which)
        else:
            process.send_signal(which)


async def _exited_within(waiting: "asyncio.Future[int]", seconds: float) -> bool:
    done, _ = await asyncio.wait({waiting}, timeout=seconds)
    return bool(done)


class RunSupervisor:
    """Starts Runs and records them."""

    def __init__(  # noqa: PLR0913 (the seams the supervisor is wired from)
        self,
        *,
        db: Database,
        home: Home,
        workspace_id: str,
        gate: RunsGate,
        clock: Clock,
        tokens: RunTokens,
        proxy_url: str,
        worker_command: Sequence[str] = WORKER_COMMAND,
        timings: Timings | None = None,
        new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
    ) -> None:
        """Wire the supervisor.

        Args:
            db: The database Run records go in.
            home: The install's home.
            workspace_id: The Workspace whose Teams it runs.
            gate: The server's gate: while it refuses Runs, `start` refuses.
            clock: The clock that stamps starts and ends.
            tokens: Where each Run's placeholder token comes from.
            proxy_url: The key-injecting proxy's URL, handed to every worker.
            worker_command: The worker's command line.
            timings: The grace periods and any cap override.
            new_id: Makes Run ids.
        """
        self._db = db
        self._home = home
        self._workspace_id = workspace_id
        self._gate = gate
        self._clock = clock
        self._tokens = tokens
        self._proxy_url = proxy_url
        self._command = list(worker_command)
        self._timings = timings or Timings()
        self._new_id = new_id

    async def start(self, team: str, agent: str, *, wake_id: str | None = None) -> Run:
        """Run one Agent once, and return the finished record.

        Args:
            team: The Team's name.
            agent: The Agent's name.
            wake_id: The wake this Run answers, if the scheduler started it.

        Returns:
            The Run as recorded when it ended.

        Raises:
            RunsRefusedError: If the server is refusing Runs. No Run is recorded.
            TeamNotFoundError: If the Workspace has no such Team.
            AgentNotFoundError: If the Team has no such Agent.
        """
        status = self._gate.status()
        if not status.allowed:
            message = status.reason or "Runs are refused"
            raise RunsRefusedError(message)
        run_id = self._new_id()
        started_at = self._clock.now()
        spec, agent_id, team_id = await self._prepare(team, agent, run_id, started_at)
        transcript = f"{self._home.runs.name}/{team}/{run_id}.jsonl"
        async with self._db.begin() as session:
            await create_run(
                session,
                self._workspace_id,
                run_id=run_id,
                team_id=team_id,
                agent_id=agent_id,
                wake_id=wake_id,
                started_at=started_at,
                model=spec.model,
                transcript=transcript,
            )
        outcome: Outcome = "failed"
        seen = _Seen()
        error: str | None = None
        try:
            outcome, seen, error = await self._run_worker(
                spec, self._home.root / transcript
            )
        except asyncio.CancelledError:
            outcome, error = "interrupted", "stopped before it finished"
            raise
        finally:
            self._tokens.revoke(run_id)
            async with self._db.begin() as session:
                await finish_run(
                    session,
                    self._workspace_id,
                    run_id,
                    ended_at=self._clock.now(),
                    outcome=outcome,
                    result=self._result_to_record(seen),
                    error=error,
                )
        async with self._db.begin() as session:
            return await require_run(session, self._workspace_id, run_id)

    @staticmethod
    def _result_to_record(seen: _Seen) -> ResultEvent | None:
        if seen.result is not None:
            return seen.result
        if seen.started is not None:
            return ResultEvent(
                outcome="failed",
                model=seen.started.model,
                session_id=seen.started.session_id,
            )
        return None

    async def _prepare(
        self, team: str, agent: str, run_id: str, started_at: datetime
    ) -> tuple[RunSpec, str, str]:
        async with self._db.begin() as session:
            shape = await export_team(session, self._workspace_id, team)
            team_id = await find_team_id(session, self._workspace_id, team)
            assert team_id is not None  # export_team found the Team just above
            workspace = await require_workspace(session, self._workspace_id)
            member = next((a for a in shape.agents if a.name == agent), None)
            if member is None or member.id is None:
                message = f"Team {team!r} has no Agent {agent!r}"
                raise AgentNotFoundError(message)
            session_id = (
                await last_session_id(session, self._workspace_id, member.id)
                if member.continuity == "resume"
                else None
            )
        runtime = self._home.runtime / team / agent
        runtime.mkdir(mode=_PRIVATE, parents=True, exist_ok=True)
        spec = RunSpec(
            run_id=run_id,
            team=team,
            agent=agent,
            instructions=member.instructions,
            model=member.model,
            cwd=str(self._home.teams / team),
            runtime_dir=str(runtime),
            home_root=str(self._home.root),
            owner_home=str(Path.home()),
            auth_mode=workspace.auth_mode,
            allowed_tools=_tools_for(member),
            network_allowlist=member.network_allowlist,
            continuity=member.continuity,
            session_id=session_id,
            caps=member.caps,
            compaction_window=member.compaction_window,
            proxy_url=self._proxy_url,
            proxy_token=self._tokens.issue(run_id),
            started_at=started_at,
            timezone=workspace.timezone,
        )
        Path(temp_dir(spec)).mkdir(mode=_PRIVATE, parents=True, exist_ok=True)
        return spec, member.id, team_id

    def _cap_seconds(self, spec: RunSpec) -> float:
        override = self._timings.wall_clock_cap
        return override if override is not None else spec.caps.wall_clock_seconds

    async def _run_worker(
        self, spec: RunSpec, transcript: Path
    ) -> tuple[Outcome, _Seen, str | None]:
        transcript.parent.mkdir(mode=_PRIVATE, parents=True, exist_ok=True)
        try:
            process = await asyncio.create_subprocess_exec(
                *self._command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=worker_environment(spec),
                cwd=spec.cwd,
                start_new_session=True,
                limit=_LINE_LIMIT,
            )
        except OSError as error:
            return "failed", _Seen(), f"worker did not start: {error}"
        seen = _Seen()
        capped = False
        stderr_tail: deque[str] = deque(maxlen=_STDERR_TAIL_LINES)
        exited = asyncio.ensure_future(process.wait())
        try:
            with transcript.open("a") as sink:
                transcript.chmod(_PRIVATE_FILE)
                readers = asyncio.gather(
                    self._read_events(process, sink, seen),
                    self._read_stderr(process, stderr_tail),
                )
                try:
                    await self._send_spec(process, spec)
                    capped = not await _exited_within(exited, self._cap_seconds(spec))
                    if capped:
                        await self._stop(process, exited)
                    # Anything the worker left behind must not hold its pipes open.
                    _signal(process, signal.SIGKILL, group=True)
                    await readers
                finally:
                    # Cancelled mid-flight: the readers must not outlive the transcript.
                    readers.cancel()
                    await asyncio.gather(readers, return_exceptions=True)
        finally:
            if not exited.done():
                _signal(process, signal.SIGKILL, group=True)
            await exited
        return self._judge(process.returncode, seen, capped=capped, stderr=stderr_tail)

    @staticmethod
    def _judge(
        code: int | None, seen: _Seen, *, capped: bool, stderr: deque[str]
    ) -> tuple[Outcome, _Seen, str | None]:
        outcome = "capped" if capped else outcome_for_exit_code(code)
        error = None
        if outcome == "succeeded" and seen.result is None:
            outcome, error = "failed", "the worker exited 0 without a result"
        elif outcome != "succeeded":
            error = (seen.result.error if seen.result else None) or "\n".join(stderr)
        return outcome, seen, error or None

    @staticmethod
    async def _send_spec(process: Process, spec: RunSpec) -> None:
        assert process.stdin is not None
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            process.stdin.write(spec.model_dump_json().encode())
            await process.stdin.drain()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            process.stdin.close()
            await process.stdin.wait_closed()

    @staticmethod
    async def _read_events(process: Process, sink: IO[str], seen: _Seen) -> None:
        assert process.stdout is not None
        async for raw in process.stdout:
            line = raw.decode(errors="replace").strip()
            try:
                event = _EVENT.validate_json(line)
            except ValidationError:
                log.warning("run.line_ignored")
                continue
            sink.write(line + "\n")
            sink.flush()
            if isinstance(event, StartedEvent):
                seen.started = event
            elif isinstance(event, ResultEvent):
                seen.result = event

    @staticmethod
    async def _read_stderr(process: Process, tail: deque[str]) -> None:
        assert process.stderr is not None
        async for raw in process.stderr:
            tail.append(raw.decode(errors="replace").rstrip())

    async def _stop(self, process: Process, exited: "asyncio.Future[int]") -> None:
        _signal(process, signal.SIGINT, group=False)
        if await _exited_within(exited, self._timings.interrupt_grace):
            return
        _signal(process, signal.SIGTERM, group=True)
        if await _exited_within(exited, self._timings.terminate_grace):
            return
        _signal(process, signal.SIGKILL, group=True)
