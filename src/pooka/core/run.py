"""Run records: one row per Run, from the moment it starts to the moment it ends.

The Run supervisor writes them (`create_run` when a worker starts, `finish_run` when it
ends); the CLI and the web API read them. A Run still going has no `ended_at` and no
`outcome`. After a crash of the server such a row stays that way until the scheduler's
restart handling (`interrupt_open_runs`) closes it as interrupted.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.core.team import TeamNotFoundError
from pooka.db.models import AgentRow, RunRow, TeamRow
from pooka.run_contract import Outcome, ResultEvent

DEFAULT_LIST_LIMIT = 50


class RunNotFoundError(Exception):
    """This Workspace has no Run with that id."""


class Run(BaseModel):
    """A Run as the core hands it out."""

    model_config = ConfigDict(frozen=True)

    id: str
    workspace_id: str
    team: str
    agent: str
    wake_id: str | None
    started_at: datetime
    ended_at: datetime | None
    outcome: Outcome | None
    """`None` while the Run is going."""
    model: str
    turns: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int
    cost_usd: float
    """An estimate: on a plan login it is computed, not billed."""
    session_id: str | None
    compactions: int
    transcript: str | None
    """The transcript's path, relative to the home."""
    rate_limit_reset_at: datetime | None
    error: str | None


def _optional(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _to_run(row: RunRow, team: str, agent: str) -> Run:
    return Run(
        id=row.id,
        workspace_id=row.workspace_id,
        team=team,
        agent=agent,
        wake_id=row.wake_id,
        started_at=datetime.fromisoformat(row.started_at),
        ended_at=_optional(row.ended_at),
        outcome=row.outcome,
        model=row.model,
        turns=row.turns,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        cache_read_tokens=row.cache_read_tokens,
        cache_creation_tokens=row.cache_creation_tokens,
        cost_usd=row.cost_usd,
        session_id=row.session_id,
        compactions=row.compactions,
        transcript=row.transcript,
        rate_limit_reset_at=_optional(row.rate_limit_reset_at),
        error=row.error,
    )


def _joined() -> Select[RunRow, str, str]:
    return (
        select(RunRow, TeamRow.name, AgentRow.name)
        .join(
            TeamRow,
            (TeamRow.id == RunRow.team_id)
            & (TeamRow.workspace_id == RunRow.workspace_id),
        )
        .join(
            AgentRow,
            (AgentRow.id == RunRow.agent_id)
            & (AgentRow.workspace_id == RunRow.workspace_id),
        )
    )


async def create_run(  # noqa: PLR0913 (a Run's identity is these keyword fields)
    session: AsyncSession,
    workspace_id: str,
    *,
    run_id: str,
    team_id: str,
    agent_id: str,
    wake_id: str | None,
    started_at: datetime,
    model: str,
    transcript: str,
) -> None:
    """Record a Run that is starting.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        run_id: The new Run's id.
        team_id: Its Team.
        agent_id: The Agent that woke.
        wake_id: The wake that started it, or `None` for a Run started by hand.
        started_at: When it started.
        model: The model the Agent is set to.
        transcript: Where its transcript will be, relative to the home.
    """
    session.add(
        RunRow(
            id=run_id,
            workspace_id=workspace_id,
            team_id=team_id,
            agent_id=agent_id,
            wake_id=wake_id,
            started_at=started_at.isoformat(),
            model=model,
            transcript=transcript,
        )
    )
    await session.flush()


async def finish_run(  # noqa: PLR0913 (a Run's end is these keyword fields)
    session: AsyncSession,
    workspace_id: str,
    run_id: str,
    *,
    ended_at: datetime,
    outcome: Outcome,
    result: ResultEvent | None,
    error: str | None,
) -> None:
    """Record how a Run ended and what it used.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        run_id: The Run.
        ended_at: When it ended.
        outcome: How it ended.
        result: The worker's final result, if it sent one.
        error: Why it failed, if it did.

    Raises:
        RunNotFoundError: If this Workspace has no such Run.
    """
    row = await session.get(RunRow, run_id)
    if row is None or row.workspace_id != workspace_id:
        message = f"no Run {run_id!r}"
        raise RunNotFoundError(message)
    row.ended_at = ended_at.isoformat()
    row.outcome = outcome
    row.error = error
    if result is not None:
        row.model = result.model or row.model
        row.turns = result.turns
        row.input_tokens = result.usage.input_tokens
        row.output_tokens = result.usage.output_tokens
        row.cache_read_tokens = result.usage.cache_read_tokens
        row.cache_creation_tokens = result.usage.cache_creation_tokens
        row.cost_usd = result.cost_usd
        row.session_id = result.session_id
        row.compactions = result.compactions
        row.rate_limit_reset_at = (
            None if result.reset_at is None else result.reset_at.isoformat()
        )
    await session.flush()


async def interrupt_open_runs(
    session: AsyncSession, workspace_id: str, *, now: datetime, error: str
) -> int:
    """Close every Run still going as interrupted: the server that ran it is gone.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        now: When they are closed.
        error: Why they were cut off.

    Returns:
        How many Runs were closed.
    """
    rows = (
        (
            await session.execute(
                select(RunRow).where(
                    RunRow.workspace_id == workspace_id, RunRow.ended_at.is_(None)
                )
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        row.ended_at = now.isoformat()
        row.outcome = "interrupted"
        row.error = error
    await session.flush()
    return len(rows)


async def get_run(session: AsyncSession, workspace_id: str, run_id: str) -> Run:
    """Read one Run.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        run_id: The Run.

    Returns:
        The Run.

    Raises:
        RunNotFoundError: If this Workspace has no such Run.
    """
    found = (
        await session.execute(
            _joined().where(RunRow.workspace_id == workspace_id, RunRow.id == run_id)
        )
    ).first()
    if found is None:
        message = f"no Run {run_id!r}"
        raise RunNotFoundError(message)
    row, team, agent = found
    return _to_run(row, team, agent)


async def list_runs(
    session: AsyncSession,
    workspace_id: str,
    *,
    team: str | None = None,
    limit: int = DEFAULT_LIST_LIMIT,
) -> list[Run]:
    """List a Workspace's Runs, newest first.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        team: Only this Team's Runs, by name. Default: every Team's.
        limit: At most this many.

    Returns:
        The Runs.

    Raises:
        TeamNotFoundError: If `team` is given and the Workspace has no such Team.
    """
    query = _joined().where(RunRow.workspace_id == workspace_id)
    if team is not None:
        known = (
            await session.execute(
                select(TeamRow.id).where(
                    TeamRow.workspace_id == workspace_id, TeamRow.name == team
                )
            )
        ).scalar_one_or_none()
        if known is None:
            message = f"no Team {team!r}"
            raise TeamNotFoundError(message)
        query = query.where(RunRow.team_id == known)
    rows = (
        await session.execute(
            query.order_by(RunRow.started_at.desc(), RunRow.id).limit(limit)
        )
    ).all()
    return [_to_run(row, team_name, agent) for row, team_name, agent in rows]


async def last_session_id(
    session: AsyncSession, workspace_id: str, agent_id: str
) -> str | None:
    """Find the session an Agent's most recent Run left behind, for a resume.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        agent_id: The Agent.

    Returns:
        The session id of the latest Run that has one, or `None`.
    """
    return (
        await session.execute(
            select(RunRow.session_id)
            .where(
                RunRow.workspace_id == workspace_id,
                RunRow.agent_id == agent_id,
                RunRow.session_id.is_not(None),
            )
            .order_by(RunRow.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
