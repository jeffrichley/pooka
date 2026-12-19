"""The async SQLite engine the app talks to the database through."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_BUSY_TIMEOUT_MS = 5000


def _set_pragmas(dbapi_connection: DBAPIConnection, _record: object) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
    cursor.close()


class Database:
    """One SQLite file, opened for the life of the process (WAL, foreign keys on)."""

    def __init__(self, path: Path) -> None:
        """Open the engine on `path`. The file must already be migrated.

        Args:
            path: The database file.
        """
        self._engine: AsyncEngine = create_async_engine(f"sqlite+aiosqlite:///{path}")
        event.listen(self._engine.sync_engine, "connect", _set_pragmas)
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[AsyncSession]:
        """Run one transaction: committed on exit, rolled back on an exception.

        Yields:
            The session to do the work with.
        """
        async with self._sessions.begin() as session:
            yield session

    async def close(self) -> None:
        """Release the connections."""
        await self._engine.dispose()
