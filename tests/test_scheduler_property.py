"""The scheduler under random ticks and finishes: no wake doubled, none lost."""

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
from pooka.core.wake import Wake, list_wakes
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
        self.scheduler = Scheduler(
            db=self.state.db,
            workspace_id=self.state.workspace_id,
            clock=self.clock,
            supervisor=self.starter,
            gate=self.state.runs,
            max_concurrent_runs=CAP,
        )
        self.run(self.scheduler.tick())

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def wakes(self) -> list[Wake]:
        async def read() -> list[Wake]:
            async with self.state.db.begin() as session:
                return await list_wakes(session, self.state.workspace_id)

        return self.run(read())

    async def _settled(self, count: int) -> None:
        """Let started Runs and finished Runs reach the database."""
        for _ in range(count):
            await asyncio.sleep(0)

    @rule(minutes=st.integers(min_value=0, max_value=90))
    def tick(self, minutes: int) -> None:
        self.clock.advance(timedelta(minutes=minutes))
        self.run(self.scheduler.tick())
        self.run(self._settled(20))

    @precondition(lambda self: self.starter.in_flight > 0)
    @rule(pick=st.integers(min_value=0, max_value=10))
    def finish(self, pick: int) -> None:
        held = [w for w in self.wakes() if w.state == "claimed"]
        wake = held[pick % len(held)]
        self.starter.release(wake.id)
        self.run(self._settled(50))

    @invariant()
    def no_two_runs_for_one_agent_and_never_over_the_cap(self) -> None:
        claimed = [w for w in self.wakes() if w.state == "claimed"]
        assert len({w.agent_id for w in claimed}) == len(claimed)
        assert len(claimed) <= CAP
        assert self.starter.peak <= CAP
        assert self.starter.double_runs == []

    @invariant()
    def no_wake_is_started_twice_or_lost(self) -> None:
        started = [wake_id for _, _, wake_id in self.starter.started]
        assert len(set(started)) == len(started)
        for wake in self.wakes():
            if wake.collapsed_into is not None:
                assert wake.state == "finished"
                assert wake.id not in started
            elif wake.state == "pending":
                assert wake.id not in started
            else:
                assert wake.id in started
            assert (wake.state == "claimed") == (
                wake.id in started and self.starter_running(wake.id)
            )

    def starter_running(self, wake_id: str) -> bool:
        return not self.starter._gates[wake_id].is_set()

    def teardown(self) -> None:
        self.starter.release_all()
        for _ in range(30):  # drain: every wake reaches a terminal state or is claimed
            self.run(self.scheduler.join())
            self.run(self.scheduler.tick())
            self.run(self._settled(20))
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
