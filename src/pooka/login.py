"""`pooka login reset`: unbind the Person from the host."""

from sqlalchemy import select

from pooka.core.person import unbind_person
from pooka.db.engine import Database
from pooka.db.models import WorkspaceRow
from pooka.home import Home


class NoInstallDatabaseError(Exception):
    """The home has no database yet: nothing was ever served."""


async def reset_login(home: Home) -> bool:
    """Remove the install's Person binding.

    Args:
        home: The install's home.

    Returns:
        Whether a Person was bound.

    Raises:
        NoInstallDatabaseError: If the home has no database.
    """
    if not home.db_file.exists():
        message = f"no database at {home.db_file}: run pooka serve first"
        raise NoInstallDatabaseError(message)
    db = Database(home.db_file)
    try:
        async with db.begin() as session:
            workspace_ids = (await session.execute(select(WorkspaceRow.id))).scalars()
            return any([await unbind_person(session, w) for w in workspace_ids.all()])
    finally:
        await db.close()
