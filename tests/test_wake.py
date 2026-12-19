"""Wakes in the core: writing with collapse, claiming under the rules, ending."""

from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from helpers import FakeClock
from helpers_runs import agent_id, seed_server, seed_wake
from pooka.core.run import create_run
from pooka.core.wake import (
    Wake,
    claim_wakes,
    finish_wake,
    kill_wake,
    list_schedules,
    list_wakes,
    release_wake,
    require_wake,
    stamp,
    write_wake,
)
from pooka.db.models import TeamRow, WakeRow
from pooka.startup import ServerState

pytestmark = pytest.mark.anyio


@pytest.fixture
async def server(home: Path) -> AsyncIterator[ServerState]:
    state = await seed_server(home)
    yield state
    await state.close()


async def add(state: ServerState, clock: FakeClock, agent: str, wake_id: str) -> Wake:
    return await seed_wake(state, agent, wake_id, clock.now())


async def claim(state: ServerState, clock: FakeClock, cap: int = 3) -> list[str]:
    async with state.db.begin() as session:
        claimed = await claim_wakes(
            session, state.workspace_id, now=clock.now(), max_concurrent=cap
        )
    return [w.id for w in claimed]


async def test_a_new_wake_is_pending(server: ServerState) -> None:
    wake = await add(server, FakeClock(), "scribe", "w1")

    assert (wake.state, wake.attempts, wake.agent, wake.team) == (
        "pending",
        0,
        "scribe",
        "hello",
    )


async def test_a_wake_for_an_agent_with_one_pending_collapses_into_it(
    server: ServerState,
) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")

    second = await add(server, clock, "scribe", "w2")

    assert (second.state, second.collapsed_into) == ("finished", "w1")


async def test_a_wake_for_the_same_schedule_slot_is_written_once(
    server: ServerState,
) -> None:
    clock = FakeClock()
    agent = await agent_id(server, "scribe")
    async with server.db.begin() as session:
        schedule = (await list_schedules(session, server.workspace_id))[0]

    async def write(wake_id: str) -> Wake:
        async with server.db.begin() as session:
            return await write_wake(
                session,
                server.workspace_id,
                wake_id=wake_id,
                agent_id=agent,
                source="schedule",
                schedule_id=schedule.id,
                slot=clock.now(),
                due_at=clock.now(),
                now=clock.now(),
            )

    first = await write("a")
    again = await write("b")

    assert again.id == first.id == "a"
    async with server.db.begin() as session:
        assert len(await list_wakes(session, server.workspace_id)) == 1


async def test_claiming_marks_the_wake_claimed_and_counts_the_attempt(
    server: ServerState,
) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")

    assert await claim(server, clock) == ["w1"]

    async with server.db.begin() as session:
        wake = await require_wake(session, server.workspace_id, "w1")
    assert (wake.state, wake.attempts) == ("claimed", 1)
    assert wake.claimed_at == clock.now()


async def test_a_claimed_wake_is_not_claimed_again(server: ServerState) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")
    await claim(server, clock)

    assert await claim(server, clock) == []


async def test_an_agent_with_a_wake_in_flight_gets_no_second_claim(
    server: ServerState,
) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")
    await claim(server, clock)
    await add(server, clock, "scribe", "w2")

    assert await claim(server, clock) == []

    async with server.db.begin() as session:
        await finish_wake(session, server.workspace_id, "w1", now=clock.now())
    assert await claim(server, clock) == ["w2"]


async def test_an_agent_with_a_run_not_yet_ended_gets_no_claim(
    server: ServerState,
) -> None:
    clock = FakeClock()
    agent = await agent_id(server, "scribe")
    async with server.db.begin() as session:
        team_id = (await session.execute(select(TeamRow.id))).scalar_one()
        await create_run(
            session,
            server.workspace_id,
            run_id="r1",
            team_id=team_id,
            agent_id=agent,
            wake_id=None,
            started_at=clock.now(),
            model="m",
            transcript="t",
        )
    await add(server, clock, "scribe", "w1")
    await add(server, clock, "runner", "w2")

    assert await claim(server, clock) == ["w2"]


async def test_no_more_than_the_cap_are_claimed(server: ServerState) -> None:
    clock = FakeClock()
    for agent in ("lead", "scribe", "runner"):
        await add(server, clock, agent, f"w-{agent}")

    first = await claim(server, clock, cap=2)

    assert len(first) == 2
    async with server.db.begin() as session:
        await finish_wake(session, server.workspace_id, first[0], now=clock.now())
    assert len(await claim(server, clock, cap=2)) == 1


async def test_the_oldest_due_wake_is_claimed_first(server: ServerState) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "older")
    clock.advance(timedelta(minutes=1))
    await add(server, clock, "runner", "newer")

    assert await claim(server, clock, cap=1) == ["older"]


async def test_a_wake_held_back_is_not_claimed_before_its_time(
    server: ServerState,
) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")
    release_at = clock.now() + timedelta(hours=1)
    async with server.db.begin() as session:
        row = await session.get(WakeRow, ("w1", server.workspace_id))
        assert row is not None
        row.not_before = stamp(release_at)

    assert await claim(server, clock) == []
    clock.advance(timedelta(hours=1))
    assert await claim(server, clock) == ["w1"]


async def test_a_released_wake_is_pending_again_with_its_attempt_uncounted(
    server: ServerState,
) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")
    await claim(server, clock)

    async with server.db.begin() as session:
        await release_wake(session, server.workspace_id, "w1")
        wake = await require_wake(session, server.workspace_id, "w1")

    assert (wake.state, wake.attempts) == ("pending", 0)


async def test_a_dead_wake_keeps_its_reason(server: ServerState) -> None:
    clock = FakeClock()
    await add(server, clock, "scribe", "w1")
    await claim(server, clock)

    async with server.db.begin() as session:
        await kill_wake(
            session, server.workspace_id, "w1", now=clock.now(), error="no such Agent"
        )
        wake = await require_wake(session, server.workspace_id, "w1")

    assert (wake.state, wake.error) == ("dead", "no such Agent")
