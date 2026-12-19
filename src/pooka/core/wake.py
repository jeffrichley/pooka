"""Wakes: the durable record of every time an Agent is to run (ADR 0003).

A wake is `pending`, then `claimed` by the scheduler when its Agent is free and a Run
may start, then `finished`; or `dead` when it can't be run. Claiming happens inside one
transaction, so a wake is never claimed twice. A wake that arrives while its Agent
already has one waiting collapses into it: it is recorded `finished` at once, with
`collapsed_into` naming the wake that stands for it.

The scheduler's cursor per Schedule lives here too: the last slot it dealt with.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.clock import optional_time
from pooka.db.models import (
    AgentRow,
    RunRow,
    ScheduleCursorRow,
    ScheduleRow,
    TeamRow,
    WakeRow,
)
from pooka.slots import Slot

WakeState = Literal["pending", "claimed", "finished", "dead"]
WakeSource = Literal["schedule"]
"""What can wake an Agent. Only a Schedule does, until a later slice adds more."""

MAX_ATTEMPTS = 2
"""Deliveries a wake gets before it is dead: one try and one retry (spec #55, story 30).

ADR 0003 says three; the spec, written later, says one retry. The spec wins.
"""


class WakeNotFoundError(Exception):
    """This Workspace has no wake with that id."""


class Wake(BaseModel):
    """A wake as the core hands it out."""

    model_config = ConfigDict(frozen=True)

    id: str
    workspace_id: str
    team: str
    agent: str
    agent_id: str
    source: WakeSource
    schedule_id: str | None
    slot: datetime | None
    due_at: datetime
    not_before: datetime | None
    state: WakeState
    attempts: int
    collapsed_into: str | None
    created_at: datetime
    claimed_at: datetime | None
    finished_at: datetime | None
    error: str | None


class ScheduleDue(BaseModel):
    """A Schedule as the scheduler reads it, with where it left off."""

    model_config = ConfigDict(frozen=True)

    id: str
    agent_id: str
    cron: str | None
    run_at: datetime | None
    skip_if_late: bool
    grace_seconds: int
    cursor: Slot | None
    """The last slot handled, or `None` if the scheduler has not seen this Schedule."""


def stamp(moment: datetime) -> str:
    """Write a time as the sortable text the tables keep: UTC, always with microseconds.

    Args:
        moment: An aware time.

    Returns:
        ISO 8601 text.
    """
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _joined() -> Select[WakeRow, str, str]:
    return (
        select(WakeRow, TeamRow.name, AgentRow.name)
        .join(
            AgentRow,
            (AgentRow.id == WakeRow.agent_id)
            & (AgentRow.workspace_id == WakeRow.workspace_id),
        )
        .join(
            TeamRow,
            (TeamRow.id == AgentRow.team_id)
            & (TeamRow.workspace_id == AgentRow.workspace_id),
        )
    )


def _to_wake(row: WakeRow, team: str, agent: str) -> Wake:
    return Wake(
        id=row.id,
        workspace_id=row.workspace_id,
        team=team,
        agent=agent,
        agent_id=row.agent_id,
        source=row.source,
        schedule_id=row.schedule_id,
        slot=optional_time(row.slot),
        due_at=datetime.fromisoformat(row.due_at),
        not_before=optional_time(row.not_before),
        state=row.state,
        attempts=row.attempts,
        collapsed_into=row.collapsed_into,
        created_at=datetime.fromisoformat(row.created_at),
        claimed_at=optional_time(row.claimed_at),
        finished_at=optional_time(row.finished_at),
        error=row.error,
    )


async def require_wake(session: AsyncSession, workspace_id: str, wake_id: str) -> Wake:
    """Read one wake.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.

    Returns:
        The wake.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    found = (
        await session.execute(
            _joined().where(WakeRow.workspace_id == workspace_id, WakeRow.id == wake_id)
        )
    ).first()
    if found is None:
        message = f"no wake {wake_id!r}"
        raise WakeNotFoundError(message)
    row, team, agent = found
    return _to_wake(row, team, agent)


async def list_wakes(
    session: AsyncSession, workspace_id: str, *, state: WakeState | None = None
) -> list[Wake]:
    """List a Workspace's wakes, oldest due first.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        state: Only wakes in this state. Default: every state.

    Returns:
        The wakes.
    """
    query = _joined().where(WakeRow.workspace_id == workspace_id)
    if state is not None:
        query = query.where(WakeRow.state == state)
    rows = (await session.execute(query.order_by(WakeRow.due_at, WakeRow.id))).all()
    return [_to_wake(row, team, agent) for row, team, agent in rows]


async def write_wake(  # noqa: PLR0913 (a wake's identity is these keyword fields)
    session: AsyncSession,
    workspace_id: str,
    *,
    wake_id: str,
    agent_id: str,
    source: WakeSource,
    schedule_id: str | None,
    slot: datetime | None,
    due_at: datetime,
    now: datetime,
) -> Wake:
    """Record that an Agent is to wake.

    If the Agent already has a pending wake, this one collapses into it. If the Schedule
    slot already has a wake, nothing is written and that wake is returned.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The new wake's id.
        agent_id: The Agent to wake.
        source: What woke it, such as `schedule`.
        schedule_id: The Schedule behind it, if any.
        slot: The slot of that Schedule it answers, if any.
        due_at: When it came due.
        now: The time it is written.

    Returns:
        The wake: pending, or finished into another if it collapsed.
    """
    if schedule_id is not None and slot is not None:
        existing = (
            await session.execute(
                select(WakeRow.id).where(
                    WakeRow.workspace_id == workspace_id,
                    WakeRow.schedule_id == schedule_id,
                    WakeRow.slot == stamp(slot),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return await require_wake(session, workspace_id, existing)
    waiting = (
        await session.execute(
            select(WakeRow.id)
            .where(
                WakeRow.workspace_id == workspace_id,
                WakeRow.agent_id == agent_id,
                WakeRow.state == "pending",
            )
            .order_by(WakeRow.due_at, WakeRow.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    session.add(
        WakeRow(
            id=wake_id,
            workspace_id=workspace_id,
            agent_id=agent_id,
            source=source,
            schedule_id=schedule_id,
            slot=None if slot is None else stamp(slot),
            due_at=stamp(due_at),
            state="pending" if waiting is None else "finished",
            attempts=0,
            collapsed_into=waiting,
            created_at=stamp(now),
            finished_at=None if waiting is None else stamp(now),
        )
    )
    await session.flush()
    return await require_wake(session, workspace_id, wake_id)


async def _busy_agents(session: AsyncSession, workspace_id: str) -> set[str]:
    """Agents with a Run in flight: a claimed wake, or a Run record not yet ended."""
    claimed = (
        await session.execute(
            select(WakeRow.agent_id).where(
                WakeRow.workspace_id == workspace_id, WakeRow.state == "claimed"
            )
        )
    ).scalars()
    running = (
        await session.execute(
            select(RunRow.agent_id).where(
                RunRow.workspace_id == workspace_id, RunRow.ended_at.is_(None)
            )
        )
    ).scalars()
    return {*claimed, *running}


async def claim_wakes(
    session: AsyncSession, workspace_id: str, *, now: datetime, max_concurrent: int
) -> list[Wake]:
    """Claim every pending wake that may run now.

    A wake may run when it is not held back (`not_before`), its Agent has no Run in
    flight, and fewer than `max_concurrent` Agents are running. Oldest due first, one
    wake per Agent.

    Args:
        session: The open transaction. The claim is atomic with it.
        workspace_id: Which Workspace.
        now: The current time.
        max_concurrent: How many Runs may be in flight at once.

    Returns:
        The wakes claimed, now `claimed`, each with its attempt counted.
    """
    busy = await _busy_agents(session, workspace_id)
    candidates = (
        (
            await session.execute(
                select(WakeRow)
                .where(
                    WakeRow.workspace_id == workspace_id,
                    WakeRow.state == "pending",
                    WakeRow.due_at <= stamp(now),
                    or_(WakeRow.not_before.is_(None), WakeRow.not_before <= stamp(now)),
                )
                .order_by(WakeRow.due_at, WakeRow.id)
            )
        )
        .scalars()
        .all()
    )
    claimed: list[str] = []
    for row in candidates:
        if len(busy) >= max_concurrent:
            break
        if row.agent_id in busy:
            continue
        row.state = "claimed"
        row.claimed_at = stamp(now)
        row.attempts += 1
        busy.add(row.agent_id)
        claimed.append(row.id)
    await session.flush()
    return [await require_wake(session, workspace_id, wake_id) for wake_id in claimed]


async def _require(session: AsyncSession, workspace_id: str, wake_id: str) -> WakeRow:
    row = await session.get(WakeRow, (wake_id, workspace_id))
    if row is None:
        message = f"no wake {wake_id!r}"
        raise WakeNotFoundError(message)
    return row


async def finish_wake(
    session: AsyncSession, workspace_id: str, wake_id: str, *, now: datetime
) -> None:
    """End a claimed wake: its Run is over, however the Run ended.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.
        now: The time it ended.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    row = await _require(session, workspace_id, wake_id)
    row.state = "finished"
    row.finished_at = stamp(now)
    await session.flush()


async def kill_wake(
    session: AsyncSession,
    workspace_id: str,
    wake_id: str,
    *,
    now: datetime,
    error: str,
) -> None:
    """Mark a wake dead: it can't be run, and says why.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.
        now: The time.
        error: Why it is dead.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    row = await _require(session, workspace_id, wake_id)
    row.state = "dead"
    row.finished_at = stamp(now)
    row.error = error
    await session.flush()


async def release_wake(session: AsyncSession, workspace_id: str, wake_id: str) -> None:
    """Hand a claimed wake back to pending, its attempt not counted.

    Used when a Run could not start at all: nothing ran, so nothing was tried.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    row = await _require(session, workspace_id, wake_id)
    row.state = "pending"
    row.claimed_at = None
    row.attempts = max(row.attempts - 1, 0)
    await session.flush()


async def interrupt_wake(
    session: AsyncSession,
    workspace_id: str,
    wake_id: str,
    *,
    now: datetime,
    error: str,
) -> WakeState:
    """Deal with a claimed wake whose Run was cut off, by a crash or a stop.

    The wake goes back to pending to be delivered again, unless it has used its
    `MAX_ATTEMPTS` deliveries: then it is dead, and says why.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.
        now: The time.
        error: Why the Run was cut off.

    Returns:
        The wake's new state: `pending` or `dead`.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    row = await _require(session, workspace_id, wake_id)
    state: WakeState = "pending"
    if row.attempts >= MAX_ATTEMPTS:
        state = "dead"
        row.finished_at = stamp(now)
        row.error = f"{error}; interrupted {row.attempts} times"
    else:
        row.claimed_at = None
    row.state = state
    await session.flush()
    return state


async def defer_wake(
    session: AsyncSession, workspace_id: str, wake_id: str, *, not_before: datetime
) -> None:
    """Hand a rate-limited wake back to pending, held until the limit lifts.

    The attempt is not counted: the Run was turned away, not broken.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        wake_id: The wake.
        not_before: The earliest time it may be claimed again.

    Raises:
        WakeNotFoundError: If this Workspace has no such wake.
    """
    row = await _require(session, workspace_id, wake_id)
    row.state = "pending"
    row.claimed_at = None
    row.attempts = max(row.attempts - 1, 0)
    row.not_before = stamp(not_before)
    await session.flush()


async def list_claimed_ids(session: AsyncSession, workspace_id: str) -> list[str]:
    """List the ids of the wakes claimed and not yet settled, in id order.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        The ids.
    """
    return list(
        (
            await session.execute(
                select(WakeRow.id)
                .where(WakeRow.workspace_id == workspace_id, WakeRow.state == "claimed")
                .order_by(WakeRow.id)
            )
        ).scalars()
    )


async def count_in_flight(session: AsyncSession, workspace_id: str) -> int:
    """Count the Agents with a Run in flight.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        How many.
    """
    return len(await _busy_agents(session, workspace_id))


async def list_schedules(session: AsyncSession, workspace_id: str) -> list[ScheduleDue]:
    """List a Workspace's Schedules with their cursors, in id order.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        One entry per Schedule.
    """
    rows = (
        await session.execute(
            select(ScheduleRow, ScheduleCursorRow)
            .outerjoin(
                ScheduleCursorRow,
                (ScheduleCursorRow.schedule_id == ScheduleRow.id)
                & (ScheduleCursorRow.workspace_id == ScheduleRow.workspace_id),
            )
            .where(ScheduleRow.workspace_id == workspace_id)
            .order_by(ScheduleRow.id)
        )
    ).all()
    return [
        ScheduleDue(
            id=schedule.id,
            agent_id=schedule.agent_id,
            cron=schedule.cron,
            run_at=optional_time(schedule.run_at),
            skip_if_late=schedule.skip_if_late,
            grace_seconds=schedule.grace_seconds,
            cursor=None
            if cursor is None
            else Slot(
                utc=datetime.fromisoformat(cursor.slot_utc),
                local=datetime.fromisoformat(cursor.slot_local),
            ),
        )
        for schedule, cursor in rows
    ]


async def set_cursor(
    session: AsyncSession, workspace_id: str, schedule_id: str, slot: Slot
) -> None:
    """Record the last slot of a Schedule that has been dealt with.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        schedule_id: The Schedule.
        slot: The slot.
    """
    row = await session.get(ScheduleCursorRow, (schedule_id, workspace_id))
    if row is None:
        session.add(
            ScheduleCursorRow(
                schedule_id=schedule_id,
                workspace_id=workspace_id,
                slot_utc=stamp(slot.utc),
                slot_local=slot.local.isoformat(),
            )
        )
    else:
        row.slot_utc = stamp(slot.utc)
        row.slot_local = slot.local.isoformat()
    await session.flush()
