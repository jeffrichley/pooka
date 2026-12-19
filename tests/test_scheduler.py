"""The scheduler: wakes written from Schedules, claimed under the rules, started as Runs."""

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from helpers import FakeClock
from helpers_runs import play, seed_server, success, supervisor_for
from helpers_scheduler import FakeStarter, team_yaml
from pooka.core.run import create_run, list_runs
from pooka.core.wake import Wake, list_wakes
from pooka.db.models import TeamRow
from pooka.scheduler import RATE_LIMIT_BACKOFF, Scheduler
from pooka.startup import ServerState
from pooka.supervisor import AgentNotFoundError

pytestmark = pytest.mark.anyio

EVERY_FIVE = 'cron: "*/5 * * * *"'


def at(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


Make = Callable[..., Coroutine[Any, Any, ServerState]]


@pytest.fixture
async def make(home: Path) -> AsyncIterator[Make]:
    states: list[ServerState] = []

    async def build(yaml: str, timezone: str = "UTC") -> ServerState:
        state = await seed_server(home, timezone=timezone, team_yaml=yaml)
        states.append(state)
        return state

    yield build
    for state in states:
        await state.close()


def scheduler_for(
    state: ServerState,
    clock: FakeClock,
    starter: FakeStarter,
    *,
    cap: int = 3,
    grace: float = 300.0,
) -> Scheduler:
    return Scheduler(
        db=state.db,
        workspace_id=state.workspace_id,
        clock=clock,
        supervisor=starter,
        gate=state.runs,
        max_concurrent_runs=cap,
        shutdown_grace=grace,
    )


async def wakes(state: ServerState) -> list[Wake]:
    async with state.db.begin() as session:
        return await list_wakes(session, state.workspace_id)


async def test_a_schedule_fires_in_the_workspace_timezone_across_spring_forward(
    make: Make,
) -> None:
    state = await make(
        team_yaml(scribe='cron: "0 7 * * 1-5"'), timezone="America/Chicago"
    )
    clock = FakeClock(at(2026, 3, 6, 14, 0))  # Friday 08:00 CST
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()

    clock.advance(at(2026, 3, 9, 11, 59) - clock.now())  # Monday 06:59 CDT
    await scheduler.tick()
    assert await wakes(state) == []

    clock.advance(timedelta(minutes=1))  # Monday 07:00 CDT
    await scheduler.tick()
    await scheduler.join()

    assert starter.agents_started == ["scribe"]
    assert [w.due_at for w in await wakes(state)] == [at(2026, 3, 9, 12, 0)]


async def test_a_daily_schedule_fires_once_when_the_clocks_fall_back(
    make: Make,
) -> None:
    state = await make(
        team_yaml(scribe='cron: "30 1 * * *"'), timezone="America/Chicago"
    )
    clock = FakeClock(at(2026, 11, 1, 5, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()

    for instant in (
        at(2026, 11, 1, 6, 31),  # 01:31 CDT
        at(2026, 11, 1, 7, 31),  # 01:31 CST, the same wall-clock time again
        at(2026, 11, 1, 12, 0),
    ):
        clock.advance(instant - clock.now())
        await scheduler.tick()
        await scheduler.join()

    assert starter.agents_started == ["scribe"]


async def test_downtime_spanning_several_slots_gives_one_catch_up_wake(
    make: Make,
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()

    clock.advance(timedelta(hours=1, minutes=2))  # the server was down
    await scheduler.tick()
    await scheduler.join()

    assert starter.agents_started == ["scribe"]
    assert [w.due_at for w in await wakes(state)] == [at(2026, 12, 18, 8, 0)]


async def test_a_new_team_does_not_fire_the_slots_before_it_was_seen(
    make: Make,
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 3))
    scheduler = scheduler_for(state, clock, FakeStarter())

    await scheduler.tick()

    assert await wakes(state) == []


async def test_skip_if_late_drops_a_stale_slot_and_the_next_one_fires(
    make: Make,
) -> None:
    state = await make(
        team_yaml(scribe=f"{EVERY_FIVE}; skip_if_late: true; grace_seconds: 60")
    )
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()

    clock.advance(timedelta(hours=1, minutes=2))  # the 08:00 slot is two minutes stale
    await scheduler.tick()
    assert await wakes(state) == []

    clock.advance(timedelta(minutes=3, seconds=30))  # 08:05, 30 seconds past due
    await scheduler.tick()
    await scheduler.join()

    assert starter.agents_started == ["scribe"]


async def test_a_slot_within_its_grace_still_fires_with_skip_if_late(
    make: Make,
) -> None:
    state = await make(
        team_yaml(scribe=f"{EVERY_FIVE}; skip_if_late: true; grace_seconds: 300")
    )
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()

    clock.advance(timedelta(minutes=7))  # the 07:05 slot, two minutes late
    await scheduler.tick()
    await scheduler.join()

    assert starter.agents_started == ["scribe"]


async def test_a_one_shot_schedule_fires_once(make: Make) -> None:
    state = await make(team_yaml(scribe="at: 2026-12-18T07:30:00+00:00"))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    assert starter.started == []

    for _ in range(3):
        clock.advance(timedelta(minutes=31))
        await scheduler.tick()
        await scheduler.join()

    assert starter.agents_started == ["scribe"]


async def test_a_stale_one_shot_with_skip_if_late_never_fires(make: Make) -> None:
    state = await make(
        team_yaml(
            scribe="at: 2026-12-18T07:30:00+00:00; skip_if_late: true; grace_seconds: 60"
        )
    )
    clock = FakeClock(at(2026, 12, 18, 9, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)

    await scheduler.tick()
    await scheduler.join()

    assert starter.started == []


async def test_wakes_during_a_run_become_one_follow_up_and_never_a_second_run(
    make: Make,
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter(hold=True)
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    clock.advance(timedelta(minutes=5))
    await scheduler.tick()  # 07:05 starts a Run

    for _ in range(4):  # 07:10 .. 07:25 come due while it runs
        clock.advance(timedelta(minutes=5))
        await scheduler.tick()

    assert starter.peak == 1
    assert len(starter.started) == 1
    states = sorted(w.state for w in await wakes(state))
    assert states == ["claimed", "finished", "finished", "finished", "pending"]

    starter.release_all()
    await scheduler.join()
    await scheduler.tick()  # the one follow-up
    await scheduler.join()

    assert starter.agents_started == ["scribe", "scribe"]


async def test_no_more_runs_than_the_cap_at_once(make: Make) -> None:
    state = await make(team_yaml(a=EVERY_FIVE, b=EVERY_FIVE, c=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter(hold=True)
    scheduler = scheduler_for(state, clock, starter, cap=2)
    await scheduler.tick()
    clock.advance(timedelta(minutes=5))

    await scheduler.tick()
    await scheduler.tick()

    assert starter.in_flight == 2
    starter.release_all()
    await scheduler.join()
    await scheduler.tick()
    await scheduler.join()
    assert sorted(starter.agents_started) == ["a", "b", "c"]
    assert starter.peak == 2


async def test_no_wake_is_claimed_while_runs_are_refused(make: Make) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    state.runs.refuse("sandbox pre-flight failed")
    clock.advance(timedelta(minutes=5))

    await scheduler.tick()

    assert starter.started == []
    assert [w.state for w in await wakes(state)] == ["pending"]


async def test_a_wake_whose_run_was_refused_stays_pending(make: Make) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    starter.refuse = True
    clock.advance(timedelta(minutes=5))

    await scheduler.tick()
    await scheduler.join()

    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("pending", 0)

    starter.refuse = False
    await scheduler.tick()
    await scheduler.join()
    assert starter.agents_started == ["scribe"]


async def test_a_wake_for_an_agent_that_is_gone_is_dead_with_the_reason(
    make: Make,
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    starter.fail_with = AgentNotFoundError("no Agent")
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    clock.advance(timedelta(minutes=5))

    await scheduler.tick()
    await scheduler.join()

    [wake] = await wakes(state)
    assert (wake.state, wake.error) == ("dead", "no Agent")


async def test_a_wake_started_through_the_supervisor_links_its_run(
    make: Make, tmp_path: Path
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    supervisor = supervisor_for(state, play(tmp_path, **success()), clock=clock)
    scheduler = Scheduler(
        db=state.db,
        workspace_id=state.workspace_id,
        clock=clock,
        supervisor=supervisor,
        gate=state.runs,
        max_concurrent_runs=3,
    )
    await scheduler.tick()
    clock.advance(timedelta(minutes=5))

    await scheduler.tick()
    await scheduler.join()

    [wake] = await wakes(state)
    async with state.db.begin() as session:
        [run] = await list_runs(session, state.workspace_id)
    assert (wake.state, run.wake_id, run.outcome) == ("finished", wake.id, "succeeded")


async def test_the_loop_ticks_until_stopped_and_starts_no_run_after(
    make: Make,
) -> None:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter()
    scheduler = Scheduler(
        db=state.db,
        workspace_id=state.workspace_id,
        clock=clock,
        supervisor=starter,
        gate=state.runs,
        max_concurrent_runs=3,
        tick_seconds=0.01,
    )
    stop = asyncio.Event()
    loop = asyncio.create_task(scheduler.serve(stop))
    await asyncio.sleep(0.05)  # it has seen the Schedule
    clock.advance(timedelta(minutes=5))
    for _ in range(100):
        if starter.started:
            break
        await asyncio.sleep(0.01)

    stop.set()
    await loop
    await scheduler.join()
    clock.advance(timedelta(minutes=5))
    await asyncio.sleep(0.05)

    assert starter.agents_started == ["scribe"]


async def started_one(
    make: Make, **kwargs: Any
) -> tuple[ServerState, FakeClock, FakeStarter, Scheduler]:
    state = await make(team_yaml(scribe=EVERY_FIVE))
    clock = FakeClock(at(2026, 12, 18, 7, 0))
    starter = FakeStarter(**kwargs)
    scheduler = scheduler_for(state, clock, starter)
    await scheduler.tick()
    clock.advance(timedelta(minutes=5))
    return state, clock, starter, scheduler


async def test_a_run_cut_off_by_a_worker_crash_is_retried_once_then_the_wake_is_dead(
    make: Make,
) -> None:
    state, clock, starter, scheduler = await started_one(make)
    starter.ends = [("interrupted", None), ("interrupted", None)]

    await scheduler.tick()
    await scheduler.join()
    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("pending", 1)

    await scheduler.tick()
    await scheduler.join()
    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("dead", 2)
    assert wake.error is not None
    await scheduler.tick()
    await scheduler.join()
    assert len(starter.started) == 2


async def test_a_retry_that_succeeds_finishes_the_wake(make: Make) -> None:
    state, _, starter, scheduler = await started_one(make)
    starter.ends = [("interrupted", None)]

    for _ in range(2):
        await scheduler.tick()
        await scheduler.join()

    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("finished", 2)


async def seed_open_run(state: ServerState, wake: Wake) -> None:
    """A Run row a crash left open, as the supervisor wrote it when the worker started."""
    async with state.db.begin() as session:
        await create_run(
            session,
            state.workspace_id,
            run_id=f"open-{wake.id}",
            team_id=await team_id_of(state),
            agent_id=wake.agent_id,
            wake_id=wake.id,
            started_at=at(2026, 12, 18, 7, 5),
            model="m",
            transcript="runs/hello/x.jsonl",
        )


async def team_id_of(state: ServerState) -> str:
    async with state.db.begin() as session:
        return (
            await session.execute(
                select(TeamRow.id).where(TeamRow.workspace_id == state.workspace_id)
            )
        ).scalar_one()


async def crash(scheduler: Scheduler) -> None:
    """Simulate the server dying: its tasks vanish and settle nothing."""
    for task in list(scheduler._tasks):  # noqa: SLF001 (stands in for a killed process)
        task.cancel()
    await asyncio.gather(*scheduler._tasks, return_exceptions=True)  # noqa: SLF001 (the test waits on the scheduler's in-flight Runs, which it does not expose)


async def test_after_a_crash_the_open_run_is_interrupted_and_its_wake_redelivered_once(
    make: Make,
) -> None:
    state, clock, starter, scheduler = await started_one(make, hold=True)
    await scheduler.tick()
    await asyncio.sleep(0)
    [wake] = await wakes(state)
    await seed_open_run(state, wake)
    await crash(scheduler)

    restarted = scheduler_for(state, clock, starter)
    await restarted.recover()

    async with state.db.begin() as session:
        [run] = await list_runs(session, state.workspace_id)
    assert (run.outcome, run.ended_at is not None) == ("interrupted", True)
    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("pending", 1)

    await restarted.tick()
    await asyncio.sleep(0)
    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("claimed", 2)
    await crash(restarted)
    await scheduler_for(state, clock, starter).recover()
    [wake] = await wakes(state)
    assert wake.state == "dead"


async def test_a_second_crash_leaves_the_wake_dead(make: Make) -> None:
    state, clock, starter, scheduler = await started_one(make, hold=True)
    for _ in range(2):
        await scheduler.tick()
        await asyncio.sleep(0)
        await crash(scheduler)
        scheduler = scheduler_for(state, clock, starter)
        await scheduler.recover()

    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("dead", 2)
    await scheduler.tick()
    assert len(starter.started) == 2


async def test_a_rate_limited_wake_is_not_claimed_before_the_reset_then_is(
    make: Make,
) -> None:
    state, clock, starter, scheduler = await started_one(make)
    reset = at(2026, 12, 18, 9, 0)
    starter.ends = [("rate-limited", reset)]

    await scheduler.tick()
    await scheduler.join()

    [wake] = await wakes(state)
    assert (wake.state, wake.attempts, wake.not_before) == ("pending", 0, reset)
    clock.advance(timedelta(minutes=30))
    await scheduler.tick()
    await scheduler.join()
    assert len(starter.started) == 1

    clock.advance(at(2026, 12, 18, 9, 0) - clock.now())
    await scheduler.tick()
    await scheduler.join()
    assert len(starter.started) == 2
    held = next(w for w in await wakes(state) if w.not_before == reset)
    assert (held.state, held.attempts) == ("finished", 1)


async def test_a_rate_limit_without_a_reset_time_waits_the_default_backoff(
    make: Make,
) -> None:
    state, clock, starter, scheduler = await started_one(make)
    starter.ends = [("rate-limited", None)]

    await scheduler.tick()
    await scheduler.join()

    [wake] = await wakes(state)
    assert wake.not_before == clock.now() + RATE_LIMIT_BACKOFF


async def test_shutdown_claims_nothing_more(make: Make) -> None:
    state, clock, starter, scheduler = await started_one(make)
    state.runs.refuse("held while the wake is written")
    await scheduler.tick()
    state.runs._reason = None  # noqa: SLF001 (the gate has no way to reopen)

    await scheduler.shutdown()
    await scheduler.tick()

    assert starter.started == []
    assert [w.state for w in await wakes(state)] == ["pending"]


async def test_shutdown_lets_a_run_finish_within_the_grace(make: Make) -> None:
    state, _, starter, scheduler = await started_one(make, hold=True)
    await scheduler.tick()
    await asyncio.sleep(0)
    finishing = asyncio.create_task(scheduler.shutdown())
    await asyncio.sleep(0.05)
    assert not finishing.done()

    starter.release_all()
    await finishing

    [wake] = await wakes(state)
    assert wake.state == "finished"


async def test_shutdown_kills_a_run_that_outlasts_the_grace_and_redelivers_its_wake(
    make: Make,
) -> None:
    state, clock, starter, _ = await started_one(make, hold=True)
    scheduler = scheduler_for(state, clock, starter, grace=0.05)
    await scheduler.tick()
    await asyncio.sleep(0)
    assert starter.in_flight == 1

    await scheduler.shutdown()

    assert starter.in_flight == 0
    [wake] = await wakes(state)
    assert (wake.state, wake.attempts) == ("pending", 1)
