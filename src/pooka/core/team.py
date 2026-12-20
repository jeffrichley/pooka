"""Teams: import a shape, read it back, list a Workspace's Teams.

A Team's shape is kept whole, version by version, in `team_version`. The `agent` and
`schedule` rows are projected from the current version, keyed by the stable ids the shape
carries, so wakes and Runs can point at them. Import writes version 1; from S6 on,
Changes add versions.
"""

import shutil
import uuid
from collections.abc import Callable
from datetime import UTC
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.core.workspace import require_workspace
from pooka.db.models import AgentRow, ScheduleRow, TeamRow, TeamVersionRow
from pooka.shape import Schedule, TeamShape

_TEAMS_DIRNAME = "teams"
_PRIVATE = 0o700
_HUE_COUNT = 6


class TeamExistsError(Exception):
    """The Team, its directory or one of its ids is already taken."""


class TeamNotFoundError(Exception):
    """This Workspace has no Team of that name."""


class Team(BaseModel):
    """A Team as the core hands it out after an import."""

    model_config = ConfigDict(frozen=True)

    id: str
    workspace_id: str
    name: str
    directory: str
    version: int


class TeamSummary(BaseModel):
    """A Team in a list."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    hue: int
    version: int
    lead: str
    agents: list[str]


async def find_team_id(
    session: AsyncSession, workspace_id: str, name: str
) -> str | None:
    """Look a Team up by name.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        name: The Team's name.

    Returns:
        The Team's id, or `None` if the Workspace has no such Team.
    """
    return (
        await session.execute(
            select(TeamRow.id).where(
                TeamRow.workspace_id == workspace_id, TeamRow.name == name
            )
        )
    ).scalar_one_or_none()


def _new_id() -> str:
    return uuid.uuid4().hex


def _with_ids(shape: TeamShape, new_id: Callable[[], str]) -> TeamShape:
    """Give every Agent and Schedule without an id a fresh, stable one."""
    agents = [
        agent.model_copy(
            update={
                "id": agent.id or new_id(),
                "schedules": [
                    s.model_copy(update={"id": s.id or new_id()})
                    for s in agent.schedules
                ],
            }
        )
        for agent in shape.agents
    ]
    return shape.model_copy(update={"agents": agents})


def _utc_run_at(schedule: Schedule, timezone: ZoneInfo) -> str | None:
    if schedule.at is None:
        return None
    at = schedule.at
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone)
    return at.astimezone(UTC).isoformat()


async def _require_free_ids(
    session: AsyncSession, workspace_id: str, shape: TeamShape
) -> None:
    agent_ids = [a.id for a in shape.agents if a.id]
    schedule_ids = [s.id for a in shape.agents for s in a.schedules if s.id]
    taken = [
        *(
            await session.execute(
                select(AgentRow.id).where(
                    AgentRow.workspace_id == workspace_id, AgentRow.id.in_(agent_ids)
                )
            )
        ).scalars(),
        *(
            await session.execute(
                select(ScheduleRow.id).where(
                    ScheduleRow.workspace_id == workspace_id,
                    ScheduleRow.id.in_(schedule_ids),
                )
            )
        ).scalars(),
    ]
    if taken:
        message = f"id {taken[0]!r} is already used by another Team"
        raise TeamExistsError(message)


def _project(
    session: AsyncSession,
    workspace_id: str,
    team_id: str,
    shape: TeamShape,
    timezone: ZoneInfo,
) -> None:
    for agent in shape.agents:
        assert agent.id is not None
        session.add(
            AgentRow(
                id=agent.id,
                workspace_id=workspace_id,
                team_id=team_id,
                name=agent.name,
                is_lead=agent.lead,
            )
        )
    for agent in shape.agents:
        for schedule in agent.schedules:
            assert agent.id is not None
            assert schedule.id is not None
            session.add(
                ScheduleRow(
                    id=schedule.id,
                    workspace_id=workspace_id,
                    agent_id=agent.id,
                    cron=schedule.cron,
                    run_at=_utc_run_at(schedule, timezone),
                    skip_if_late=schedule.skip_if_late,
                    grace_seconds=schedule.grace_seconds,
                )
            )


def _make_directory(session: AsyncSession, path: Path) -> None:
    """Create the Team's directory, and remove it again if the transaction rolls back."""
    try:
        path.mkdir(mode=_PRIVATE)
    except FileExistsError as error:
        message = f"{path} already exists"
        raise TeamExistsError(message) from error
    path.chmod(_PRIVATE)

    def remove_if_rolled_back(_session: object) -> None:
        shutil.rmtree(path, ignore_errors=True)

    event.listen(
        session.sync_session, "after_rollback", remove_if_rolled_back, once=True
    )


async def _next_hue(session: AsyncSession, workspace_id: str) -> int:
    """The hue a new Team gets: the lowest not yet used, wrapping after six.

    Once every hue is taken, the one used least often (the lowest on a tie) comes next,
    so the seventh Team starts again at 1 and the eighth takes 2.
    """
    used = (
        (
            await session.execute(
                select(TeamRow.hue).where(TeamRow.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    return min(range(1, _HUE_COUNT + 1), key=lambda hue: (used.count(hue), hue))


async def import_team(
    session: AsyncSession,
    workspace_id: str,
    shape: TeamShape,
    teams_dir: Path,
    new_id: Callable[[], str] = _new_id,
) -> Team:
    """Create a Team from a valid shape: version 1, its rows and its directory.

    The directory is made last and is removed again if the transaction rolls back, so
    a refused or failed import leaves nothing behind.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace the Team belongs to.
        shape: The validated shape.
        teams_dir: The folder that holds every Team's directory.
        new_id: Makes ids for the Team and for Agents and Schedules without one.

    Returns:
        The new Team.

    Raises:
        TeamExistsError: If the Workspace already has a Team of that name, the
            directory is taken, or an id in the shape belongs to another Team.
    """
    if await find_team_id(session, workspace_id, shape.name) is not None:
        message = f"Team {shape.name!r} already exists; a Team changes only by Change"
        raise TeamExistsError(message)
    timezone = ZoneInfo((await require_workspace(session, workspace_id)).timezone)
    full = _with_ids(shape, new_id)
    await _require_free_ids(session, workspace_id, full)

    team_id = new_id()
    directory = f"{_TEAMS_DIRNAME}/{full.name}"
    session.add(
        TeamRow(
            id=team_id,
            workspace_id=workspace_id,
            name=full.name,
            directory=directory,
            hue=await _next_hue(session, workspace_id),
        )
    )
    await session.flush()
    session.add(
        TeamVersionRow(
            id=new_id(),
            workspace_id=workspace_id,
            team_id=team_id,
            version=1,
            shape=full.model_dump(mode="json", exclude_none=True),
        )
    )
    _project(session, workspace_id, team_id, full, timezone)
    await session.flush()
    _make_directory(session, teams_dir / full.name)
    return Team(
        id=team_id,
        workspace_id=workspace_id,
        name=full.name,
        directory=directory,
        version=1,
    )


async def _current(
    session: AsyncSession, workspace_id: str, name: str
) -> tuple[TeamRow, TeamVersionRow]:
    team = (
        await session.execute(
            select(TeamRow).where(
                TeamRow.workspace_id == workspace_id, TeamRow.name == name
            )
        )
    ).scalar_one_or_none()
    if team is None:
        message = f"no Team {name!r}"
        raise TeamNotFoundError(message)
    version = (
        await session.execute(
            select(TeamVersionRow)
            .where(
                TeamVersionRow.workspace_id == workspace_id,
                TeamVersionRow.team_id == team.id,
            )
            .order_by(TeamVersionRow.version.desc())
            .limit(1)
        )
    ).scalar_one()
    return team, version


async def export_team(session: AsyncSession, workspace_id: str, name: str) -> TeamShape:
    """Read a Team's current shape.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        name: The Team's name.

    Returns:
        The current version's shape, with every id filled in.

    Raises:
        TeamNotFoundError: If the Workspace has no such Team.
    """
    _, version = await _current(session, workspace_id, name)
    return TeamShape.model_validate(version.shape)


async def list_teams(session: AsyncSession, workspace_id: str) -> list[TeamSummary]:
    """List a Workspace's Teams, by name.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        One summary per Team.
    """
    rows = (
        await session.execute(
            select(TeamRow, func.max(TeamVersionRow.version))
            .join(
                TeamVersionRow,
                (TeamVersionRow.team_id == TeamRow.id)
                & (TeamVersionRow.workspace_id == TeamRow.workspace_id),
            )
            .where(TeamRow.workspace_id == workspace_id)
            .group_by(TeamRow.id)
            .order_by(TeamRow.name)
        )
    ).all()
    summaries = []
    for team, latest in rows:
        agents = (
            (
                await session.execute(
                    select(AgentRow)
                    .where(
                        AgentRow.workspace_id == workspace_id,
                        AgentRow.team_id == team.id,
                    )
                    .order_by(AgentRow.name)
                )
            )
            .scalars()
            .all()
        )
        lead = next(a.name for a in agents if a.is_lead)
        summaries.append(
            TeamSummary(
                id=team.id,
                name=team.name,
                hue=team.hue,
                version=latest,
                lead=lead,
                agents=[a.name for a in agents],
            )
        )
    return summaries
