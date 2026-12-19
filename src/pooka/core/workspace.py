"""Workspaces: the owner's whole install, and the boundary every other table keeps."""

from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.db.models import WorkspaceRow

AuthMode = Literal["api_key", "plan"]


class WorkspaceNotFoundError(Exception):
    """No Workspace has that id."""


class Workspace(BaseModel):
    """A Workspace as the core hands it out."""

    model_config = ConfigDict(frozen=True)

    id: str
    auth_mode: AuthMode
    timezone: str


def _to_workspace(row: WorkspaceRow) -> Workspace:
    return Workspace(
        id=row.id,
        auth_mode=row.auth_mode,
        timezone=row.timezone,
    )


async def create_workspace(
    session: AsyncSession, *, workspace_id: str, auth_mode: AuthMode, timezone: str
) -> Workspace:
    """Create a Workspace.

    Args:
        session: The open transaction.
        workspace_id: The new Workspace's id.
        auth_mode: How its Runs reach the model.
        timezone: Its IANA timezone, which its Schedules fire in.

    Returns:
        The Workspace as stored.
    """
    row = WorkspaceRow(id=workspace_id, auth_mode=auth_mode, timezone=timezone)
    session.add(row)
    await session.flush()
    return _to_workspace(row)


async def require_workspace(session: AsyncSession, workspace_id: str) -> Workspace:
    """Read one Workspace.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.

    Returns:
        That Workspace.

    Raises:
        WorkspaceNotFoundError: If there is no such Workspace.
    """
    row = await session.get(WorkspaceRow, workspace_id)
    if row is None:
        message = f"no workspace {workspace_id!r}"
        raise WorkspaceNotFoundError(message)
    return _to_workspace(row)


async def set_auth_mode(
    session: AsyncSession, workspace_id: str, auth_mode: AuthMode
) -> Workspace:
    """Change how a Workspace's Runs reach the model.

    Args:
        session: The open transaction.
        workspace_id: Which Workspace.
        auth_mode: The new mode.

    Returns:
        The Workspace after the change.

    Raises:
        WorkspaceNotFoundError: If there is no such Workspace.
    """
    row = await session.get(WorkspaceRow, workspace_id)
    if row is None:
        message = f"no workspace {workspace_id!r}"
        raise WorkspaceNotFoundError(message)
    row.auth_mode = auth_mode
    await session.flush()
    return _to_workspace(row)
