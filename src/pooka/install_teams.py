"""Teams as the host's CLI reaches them: a YAML file in, a YAML document out."""

from pathlib import Path

from sqlalchemy import select

from pooka.core.team import Team, export_team, import_team
from pooka.db.engine import Database
from pooka.db.migrate import current_revision, head_revision
from pooka.db.models import WorkspaceRow
from pooka.home import Home
from pooka.login import NoInstallDatabaseError
from pooka.shape import ShapeError, dump_shape, load_shape


def require_served(home: Home) -> None:
    """Refuse an install whose database `pooka serve` has not migrated yet."""
    if current_revision(home.db_file) != head_revision():
        message = f"{home.root} has no up-to-date database: run pooka serve first"
        raise NoInstallDatabaseError(message)


async def install_workspace_id(db: Database) -> str:
    """Find the install's one Workspace (ADR 0004), which `pooka serve` creates."""
    async with db.begin() as session:
        found = (await session.execute(select(WorkspaceRow.id))).scalars().first()
    if found is None:
        message = "this install has no Workspace yet: run pooka serve first"
        raise NoInstallDatabaseError(message)
    return found


async def import_team_file(home: Home, path: Path) -> Team:
    """Validate a YAML file and create its Team in the install's Workspace.

    Args:
        home: The install's home. It must have been started once.
        path: The YAML file.

    Returns:
        The new Team.

    Raises:
        NoInstallDatabaseError: If the install has no migrated database.
        ShapeError: If the file cannot be read or is not a valid shape.
        TeamExistsError: If the Team already exists.
    """
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError) as error:
        message = f"cannot read {path}: {error}"
        raise ShapeError(message) from error
    shape = load_shape(text)
    require_served(home)
    db = Database(home.db_file)
    try:
        workspace_id = await install_workspace_id(db)
        async with db.begin() as session:
            return await import_team(session, workspace_id, shape, home.teams)
    finally:
        await db.close()


async def export_team_yaml(home: Home, name: str) -> str:
    """Write a Team's current shape as YAML.

    Args:
        home: The install's home. It must have been started once.
        name: The Team's name.

    Returns:
        The YAML document.

    Raises:
        NoInstallDatabaseError: If the install has no migrated database.
        TeamNotFoundError: If there is no such Team.
    """
    require_served(home)
    db = Database(home.db_file)
    try:
        workspace_id = await install_workspace_id(db)
        async with db.begin() as session:
            return dump_shape(await export_team(session, workspace_id, name))
    finally:
        await db.close()
