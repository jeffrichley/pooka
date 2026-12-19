"""The scheduler: one asyncio loop in `pooka serve` that writes wakes and claims them.

Each tick, driven by the injected clock:

1. **Writing wakes.** Every Schedule is read in the Workspace timezone (`pooka.slots`).
   Slots missed while the server was down collapse into one catch-up wake; a Schedule
   that says skip-if-late drops a slot more than its grace past due. The Schedule's cursor
   moves in the same transaction as the wake, so a restart neither loses nor doubles a
   slot.
2. **Claiming.** In one transaction it claims the pending wakes whose Agent has no Run
   in flight, up to `max_concurrent_runs` Runs at once (`pooka.core.wake`).
3. **Starting.** Each claimed wake starts a Run through the Run supervisor, and the wake
   finishes when the Run does.

Surviving the server (#81):

- **Start-up** (`recover`): a Run left open by a crash is closed as interrupted, and its
  claimed wake is delivered again, or is dead if it has used `MAX_ATTEMPTS` deliveries.
  A Run cut off by a worker crash is settled the same way.
- **Rate limit**: a rate-limited Run sends its wake back to pending, held until the
  reset time, and the attempt is not counted. No Decision.
- **Shutdown** (`shutdown`): no wake is claimed; Runs in flight get the grace, then are
  killed and marked interrupted.
"""

import asyncio
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.clock import Clock
from pooka.core.run import Run, interrupt_open_runs
from pooka.core.team import TeamNotFoundError
from pooka.core.wake import (
    ScheduleDue,
    Wake,
    WakeSource,
    claim_wakes,
    defer_wake,
    finish_wake,
    interrupt_wake,
    kill_wake,
    list_claimed_ids,
    list_schedules,
    release_wake,
    set_cursor,
    write_wake,
)
from pooka.core.workspace import require_workspace
from pooka.db.engine import Database
from pooka.slots import due_cron, slot_at
from pooka.startup import RunsGate
from pooka.supervisor import AgentNotFoundError, RunsRefusedError

log = structlog.get_logger()

TICK_SECONDS = 1.0
"""How often the loop looks at the clock when nothing else wakes it."""

SCHEDULE_SOURCE: WakeSource = "schedule"

SHUTDOWN_GRACE_SECONDS = 300.0
"""How long stopping the server lets running Runs finish before killing them (5 minutes)."""

RATE_LIMIT_BACKOFF = timedelta(minutes=5)
"""How long a rate-limited wake waits when its Run did not record a reset time."""


class RunStarter(Protocol):
    """What the scheduler needs of the Run supervisor."""

    async def start(self, team: str, agent: str, *, wake_id: str | None = None) -> Run:
        """Run one Agent once, and return the finished record.

        Args:
            team: The Team's name.
            agent: The Agent's name.
            wake_id: The wake the Run answers.

        Returns:
            The Run as recorded when it ended.
        """
        ...


class Scheduler:
    """Writes wakes from Schedules and starts Runs for the ones it claims."""

    def __init__(  # noqa: PLR0913 (the seams the scheduler is wired from)
        self,
        *,
        db: Database,
        workspace_id: str,
        clock: Clock,
        supervisor: RunStarter,
        gate: RunsGate,
        max_concurrent_runs: int,
        tick_seconds: float = TICK_SECONDS,
        new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
        shutdown_grace: float = SHUTDOWN_GRACE_SECONDS,
    ) -> None:
        """Wire the scheduler.

        Args:
            db: The database wakes and Runs are kept in.
            workspace_id: The Workspace whose Schedules it runs.
            clock: The clock slots are read against.
            supervisor: Starts the Runs.
            gate: The server's gate: while it refuses Runs, no wake is claimed.
            max_concurrent_runs: How many Runs may be in flight at once.
            tick_seconds: How long the loop sleeps between ticks.
            new_id: Makes wake ids.
            shutdown_grace: Seconds `shutdown` lets Runs finish before killing them.
        """
        self._db = db
        self._workspace_id = workspace_id
        self._clock = clock
        self._supervisor = supervisor
        self._gate = gate
        self._max = max_concurrent_runs
        self._tick_seconds = tick_seconds
        self._new_id = new_id
        self._tasks: set[asyncio.Task[None]] = set()
        self._woken = asyncio.Event()
        self._shutdown_grace = shutdown_grace
        self._stopping = False
        self._ticking = asyncio.Lock()

    async def recover(self) -> None:
        """Settle what a crash or stop left behind. Call once, before the first tick.

        Every Run still open is closed as interrupted. Every claimed wake is then
        delivered again, or is dead if this was its last delivery.
        """
        now = self._clock.now()
        async with self._db.begin() as session:
            closed = await interrupt_open_runs(
                session,
                self._workspace_id,
                now=now,
                error="the server stopped while it was running",
            )
            for wake_id in await list_claimed_ids(session, self._workspace_id):
                state = await interrupt_wake(
                    session,
                    self._workspace_id,
                    wake_id,
                    now=now,
                    error="its Run was interrupted",
                )
                log.info("wake.interrupted", wake=wake_id, now=state)
        if closed:
            log.warning("run.interrupted_by_restart", runs=closed)
        self._woken.set()

    async def tick(self) -> None:
        """Do one pass: write the wakes that are due, then claim and start what may run."""
        async with self._ticking:
            if self._stopping:
                return
            await self._write_wakes()
            if not self._gate.status().allowed:
                return
            async with self._db.begin() as session:
                claimed = await claim_wakes(
                    session,
                    self._workspace_id,
                    now=self._clock.now(),
                    max_concurrent=self._max,
                )
            for wake in claimed:
                task = asyncio.create_task(self._execute(wake))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def serve(self, stop: asyncio.Event) -> None:
        """Recover, then tick until `stop` is set. Runs already started go on: see `shutdown`.

        Args:
            stop: Set to end the loop; no further wake is written or claimed.
        """
        await self.recover()
        while not stop.is_set():
            try:
                await self.tick()
            except Exception:
                log.exception("scheduler.tick_failed")
            self._woken.clear()
            waiting = {
                asyncio.ensure_future(stop.wait()),
                asyncio.ensure_future(self._woken.wait()),
            }
            await asyncio.wait(
                waiting, timeout=self._tick_seconds, return_when=asyncio.FIRST_COMPLETED
            )
            for pending in waiting:
                pending.cancel()

    async def join(self) -> None:
        """Wait for every Run in flight to end."""
        while self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def shutdown(self) -> None:
        """Stop for good: claim nothing more, give Runs the grace, then kill the rest.

        Runs that outlast the grace are cancelled, which kills their workers and ends
        them `interrupted`; their wakes are then settled as after a crash.
        """
        async with self._ticking:
            self._stopping = True
        tasks = set(self._tasks)
        if tasks:
            _, running = await asyncio.wait(tasks, timeout=self._shutdown_grace)
            for task in running:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await self.recover()

    async def _write_wakes(self) -> None:
        now = self._clock.now()
        async with self._db.begin() as session:
            timezone = ZoneInfo(
                (await require_workspace(session, self._workspace_id)).timezone
            )
            for schedule in await list_schedules(session, self._workspace_id):
                await self._write_for(session, schedule, now, timezone)

    async def _write_for(
        self,
        session: AsyncSession,
        schedule: ScheduleDue,
        now: datetime,
        timezone: ZoneInfo,
    ) -> None:
        if schedule.cron is not None:
            if schedule.cursor is None:
                # First sight: start from now, so a new Team does not fire its past.
                await set_cursor(
                    session, self._workspace_id, schedule.id, slot_at(now, timezone)
                )
                return
            due = due_cron(schedule.cron, now, timezone, schedule.cursor)
            if due is None:
                return
            slot = due.slot
            fire = not due.repeat
        elif schedule.run_at is not None and schedule.cursor is None:
            if schedule.run_at > now:
                return
            slot = slot_at(schedule.run_at, timezone)
            fire = True
        else:
            return
        late = now - slot.utc > timedelta(seconds=schedule.grace_seconds)
        if fire and schedule.skip_if_late and late:
            log.info("schedule.slot_skipped", schedule=schedule.id, slot=slot.utc)
            fire = False
        if fire:
            await write_wake(
                session,
                self._workspace_id,
                wake_id=self._new_id(),
                agent_id=schedule.agent_id,
                source=SCHEDULE_SOURCE,
                schedule_id=schedule.id,
                slot=slot.utc,
                due_at=slot.utc,
                now=now,
            )
        await set_cursor(session, self._workspace_id, schedule.id, slot)

    async def _execute(self, wake: Wake) -> None:
        try:
            run = await self._supervisor.start(wake.team, wake.agent, wake_id=wake.id)
        except RunsRefusedError:
            await self._release(wake)
        except (AgentNotFoundError, TeamNotFoundError) as error:
            await self._kill(wake, str(error))
        except Exception as error:
            log.exception("scheduler.run_crashed", wake=wake.id)
            await self._interrupt(wake, f"the Run could not be supervised: {error}")
        else:
            await self._settle(wake, run)
        self._woken.set()

    async def _settle(self, wake: Wake, run: Run) -> None:
        """Decide a wake's end from how its Run ended."""
        log.info("wake.finished", wake=wake.id, outcome=run.outcome)
        if run.outcome == "interrupted":
            await self._interrupt(wake, "its Run was interrupted")
        elif run.outcome == "rate-limited":
            reset = run.rate_limit_reset_at or self._clock.now() + RATE_LIMIT_BACKOFF
            async with self._db.begin() as session:
                await defer_wake(session, self._workspace_id, wake.id, not_before=reset)
        else:
            async with self._db.begin() as session:
                await finish_wake(
                    session, self._workspace_id, wake.id, now=self._clock.now()
                )

    async def _interrupt(self, wake: Wake, error: str) -> None:
        """Its Run was cut off: deliver the wake again, or kill it on the second time."""
        async with self._db.begin() as session:
            await interrupt_wake(
                session,
                self._workspace_id,
                wake.id,
                now=self._clock.now(),
                error=error,
            )

    async def _release(self, wake: Wake) -> None:
        """No Run started: the wake waits for the next tick, its attempt not counted."""
        async with self._db.begin() as session:
            await release_wake(session, self._workspace_id, wake.id)

    async def _kill(self, wake: Wake, error: str) -> None:
        async with self._db.begin() as session:
            await kill_wake(
                session,
                self._workspace_id,
                wake.id,
                now=self._clock.now(),
                error=error,
            )
