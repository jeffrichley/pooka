import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from pooka.config import Config
from pooka.db.models import TeamRow
from pooka.home import Home
from pooka.service import CommandResult, ServiceStatus
from pooka.startup import ServerState


class FakeClock:
    """A clock a test moves by hand."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 18, 7, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


async def team_id_of(state: ServerState) -> str:
    """The id of the install's only Team."""
    async with state.db.begin() as session:
        return (
            await session.execute(
                select(TeamRow.id).where(TeamRow.workspace_id == state.workspace_id)
            )
        ).scalar_one()


def stamp_database(db_file: Path, revision: str) -> None:
    """Stamp a migrated database as if a different Pooka had migrated it."""
    with closing(sqlite3.connect(db_file)) as connection, connection:
        connection.execute("UPDATE alembic_version SET version_num = ?", (revision,))


def read_rows(db_file: Path, query: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(db_file)) as connection:
        return connection.execute(query).fetchall()


class FakeServiceManager:
    """A `ServiceManager` that records what it was asked and touches nothing."""

    def __init__(self, status: ServiceStatus | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self._status = status or ServiceStatus(installed=True, running=True)

    def install(self, home: Home, config: Config) -> None:
        self.calls.append(("install", config.launchd_label))

    def uninstall(self, config: Config) -> None:
        self.calls.append(("uninstall", config.launchd_label))

    def restart(self, config: Config) -> None:
        self.calls.append(("restart", config.launchd_label))

    def status(self, config: Config) -> ServiceStatus:
        return self._status


class FakeLaunchctl:
    """A `launchctl` that records its arguments and answers from a script."""

    def __init__(
        self, *, print_output: str = "", failing: tuple[str, ...] = ()
    ) -> None:
        self.calls: list[list[str]] = []
        self._print_output = print_output
        self._failing = failing

    def __call__(self, args: list[str]) -> CommandResult:
        self.calls.append(args)
        verb = args[1]
        if verb in self._failing:
            return CommandResult(1, f"{verb} refused")
        return CommandResult(0, self._print_output if verb == "print" else "")
