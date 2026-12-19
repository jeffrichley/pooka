"""Run and inspect Alembic migrations on a database file."""

import sqlite3
from contextlib import closing
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory

_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_VERSION_TABLE = "alembic_version"


class DatabaseNewerError(Exception):
    """The database was migrated by a newer Pooka than this code."""


def _alembic_config(db_file: Path) -> AlembicConfig:
    config = AlembicConfig()
    config.set_main_option("script_location", str(_MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
    return config


def head_revision() -> str:
    """Return the newest revision this code knows.

    Returns:
        The head revision id.
    """
    head = ScriptDirectory(str(_MIGRATIONS_DIR)).get_current_head()
    assert head is not None
    return head


def current_revision(db_file: Path) -> str | None:
    """Return the revision a database file is stamped with.

    Args:
        db_file: The database file.

    Returns:
        The revision id, or `None` if the file is missing or never migrated.
    """
    if not db_file.exists():
        return None
    with closing(sqlite3.connect(db_file)) as connection:
        has_table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (_VERSION_TABLE,),
        ).fetchone()
        if not has_table:
            return None
        row = connection.execute(f"SELECT version_num FROM {_VERSION_TABLE}").fetchone()
    return None if row is None else str(row[0])


def require_not_newer(db_file: Path) -> None:
    """Refuse a database stamped with a revision this code doesn't know.

    Args:
        db_file: The database file.

    Raises:
        DatabaseNewerError: If the stamp is not one of this code's revisions.
    """
    stamped = current_revision(db_file)
    if stamped is None:
        return
    known = {r.revision for r in ScriptDirectory(str(_MIGRATIONS_DIR)).walk_revisions()}
    if stamped not in known:
        message = (
            f"{db_file} is at revision {stamped}, newer than this Pooka "
            f"(head {head_revision()}); upgrade Pooka or restore a backup"
        )
        raise DatabaseNewerError(message)


def upgrade(db_file: Path) -> None:
    """Migrate a database file to the head revision, creating it if it is missing.

    Args:
        db_file: The database file.
    """
    command.upgrade(_alembic_config(db_file), "head")
