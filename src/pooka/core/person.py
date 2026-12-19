"""The Person: the one human a Workspace is bound to, by the subject they signed in as."""

import uuid
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.db.models import PersonRow


class SubjectRefusedError(Exception):
    """Another subject is already bound as this Workspace's Person."""


class Person(BaseModel):
    """A Person as the core hands it out."""

    model_config = ConfigDict(frozen=True)

    id: str
    workspace_id: str
    subject: str


def _to_person(row: PersonRow) -> Person:
    return Person(id=row.id, workspace_id=row.workspace_id, subject=row.subject)


async def _bound(session: AsyncSession, workspace_id: str) -> PersonRow | None:
    return (
        await session.execute(
            select(PersonRow).where(PersonRow.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()


async def get_person(session: AsyncSession, workspace_id: str) -> Person | None:
    """Read a Workspace's bound Person.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        The Person, or `None` if nobody is bound.
    """
    row = await _bound(session, workspace_id)
    return None if row is None else _to_person(row)


async def sign_in(
    session: AsyncSession,
    workspace_id: str,
    subject: str,
    new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
) -> Person:
    """Sign a subject in: bind it if nobody is bound, else it must be the bound one.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        subject: Who is asking.
        new_id: Makes the id of a new Person.

    Returns:
        The Workspace's Person.

    Raises:
        SubjectRefusedError: If a different subject is bound.
    """
    row = await _bound(session, workspace_id)
    if row is None:
        row = PersonRow(id=new_id(), workspace_id=workspace_id, subject=subject)
        session.add(row)
        await session.flush()
    if row.subject != subject:
        message = "another subject is bound as this Workspace's Person"
        raise SubjectRefusedError(message)
    return _to_person(row)


async def unbind_person(session: AsyncSession, workspace_id: str) -> bool:
    """Remove a Workspace's binding, so the next sign-in binds again.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        Whether a Person was bound.
    """
    result = await session.execute(
        delete(PersonRow).where(PersonRow.workspace_id == workspace_id)
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]  # a DML statement gives a CursorResult, which has rowcount
