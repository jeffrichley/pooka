"""The scheduler: wakes written from Schedules, claimed under the rules, started as Runs."""

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from helpers import FakeClock
from helpers_runs import play, seed_server, success, supervisor_for
from helpers_scheduler import FakeStarter, team_yaml
from pooka.core.run import list_runs
from pooka.core.wake import Wake, list_wakes
from pooka.scheduler import Scheduler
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
) -> Scheduler:
    return Scheduler(
        db=state.db,
        workspace_id=state.workspace_id,
        clock=clock,
        supervisor=starter,
        gate=state.runs,
        max_concurrent_runs=cap,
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
