"""The scheduler under random ticks, finishes and restarts: no wake doubled, none lost."""

import asyncio
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from helpers import FakeClock
from helpers_runs import seed_server
from helpers_scheduler import FakeStarter, team_yaml
from pooka.core.wake import MAX_ATTEMPTS, Wake, list_wakes
from pooka.scheduler import Scheduler

CAP = 2
EVERY_FIVE = 'cron: "*/5 * * * *"'
EVERY_LATE_DROPPED = f"{EVERY_FIVE}; skip_if_late: true; grace_seconds: 60"


class SchedulerMachine(RuleBasedStateMachine):
    """Three Agents on schedules, a cap of two, Runs that end when the test says."""

    def __init__(self) -> None:
        super().__init__()
        self.loop = asyncio.new_event_loop()
        self.dir = tempfile.TemporaryDirectory()
        self.clock = FakeClock(datetime(2026, 12, 18, 7, 0, tzinfo=UTC))
        self.starter = FakeStarter(hold=True)
        self.state = self.run(
            seed_server(
                Path(self.dir.name) / "home",
                team_yaml=team_yaml(a=EVERY_FIVE, b=EVERY_LATE_DROPPED, c=EVERY_FIVE),
            )
        )
        self.scheduler = self.new_scheduler()
        self.run(self.scheduler.tick())

    def new_scheduler(self) -> Scheduler:
        return Scheduler(
            db=self.state.db,
            workspace_id=self.state.workspace_id,
            clock=self.clock,
            supervisor=self.starter,
            gate=self.state.runs,
            max_concurrent_runs=CAP,
        )

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def wakes(self) -> list[Wake]:
        async def read() -> list[Wake]:
            async with self.state.db.begin() as session:
                return await list_wakes(session, self.state.workspace_id)

        return self.run(read())

    async def _settled(self) -> None:
        """Wait until the scheduler has nothing left to do but wait for the test.

        Quiet means every claimed wake has its Run parked at the gate. The database
        answers on its own thread, so no fixed number of loop turns is long enough:
        wait for the state, not for a count.
        """
        for _turn in range(5000):
            async with self.state.db.begin() as session:
                wakes = await list_wakes(session, self.state.workspace_id)
            claimed = {w.id for w in wakes if w.state == "claimed"}
            if claimed == self.starter.holding == self.starter.live:
                return
            await asyncio.sleep(0.001)
        message = "the scheduler never went quiet"
        raise AssertionError(message)

    @rule(minutes=st.integers(min_value=0, max_value=90))
    def tick(self, minutes: int) -> None:
        self.clock.advance(timedelta(minutes=minutes))
        self.run(self.scheduler.tick())
        self.run(self._settled())

    @precondition(lambda self: self.starter.in_flight > 0)
    @rule(pick=st.integers(min_value=0, max_value=10))
    def finish(self, pick: int) -> None:
        held = [w for w in self.wakes() if w.state == "claimed"]
        wake = held[pick % len(held)]
        self.starter.release(wake.id)
        self.run(self._settled())

    @rule()
    def restart(self) -> None:
        """The server dies with Runs in flight, and a new one starts."""
        self.run(self._settled())
        for task in list(self.scheduler._tasks):  # noqa: SLF001 (the process is gone)
            task.cancel()
        self.run(self._cancelled())
        self.scheduler = self.new_scheduler()
        self.run(self.scheduler.recover())

    async def _cancelled(self) -> None:
        await asyncio.gather(*self.scheduler._tasks, return_exceptions=True)  # noqa: SLF001 (the test waits on the scheduler's in-flight Runs, which it does not expose)

    @invariant()
    def no_two_runs_for_one_agent_and_never_over_the_cap(self) -> None:
        claimed = [w for w in self.wakes() if w.state == "claimed"]
        assert len({w.agent_id for w in claimed}) == len(claimed)
        assert len(claimed) <= CAP
        assert self.starter.peak <= CAP
        assert self.starter.double_runs == []

    @invariant()
    def no_wake_is_started_twice_at_once_or_lost(self) -> None:
        started = [wake_id for _, _, wake_id in self.starter.started]
        for wake in self.wakes():
            tries = started.count(wake.id)
            assert tries <= MAX_ATTEMPTS
            if wake.collapsed_into is not None:
                assert (wake.state, tries) == ("finished", 0)
                continue
            assert tries == wake.attempts
            assert (wake.state == "claimed") == (wake.id in self.starter.live)
            if wake.state == "dead":
                assert wake.attempts == MAX_ATTEMPTS
            if wake.state == "finished":
                assert tries >= 1

    def teardown(self) -> None:
        self.starter.release_all()
        for _ in range(30):  # drain: every wake reaches a terminal state or is claimed
            self.run(self.scheduler.join())
            self.run(self.scheduler.tick())
            self.run(self._settled())
            self.run(self.scheduler.join())
        left = [w for w in self.wakes() if w.state in {"pending", "claimed"}]
        assert left == []
        self.run(self.state.close())
        self.loop.close()
        self.dir.cleanup()


SchedulerMachine.TestCase.settings = settings(
    max_examples=15, stateful_step_count=25, deadline=None, database=None
)
TestSchedulerProperties = SchedulerMachine.TestCase
