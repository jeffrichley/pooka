import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path


class FakeClock:
    """A clock a test moves by hand."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 18, 7, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


def stamp_database(db_file: Path, revision: str) -> None:
    """Stamp a migrated database as if a different Pooka had migrated it."""
    with closing(sqlite3.connect(db_file)) as connection, connection:
        connection.execute("UPDATE alembic_version SET version_num = ?", (revision,))


def read_rows(db_file: Path, query: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(db_file)) as connection:
        return connection.execute(query).fetchall()
