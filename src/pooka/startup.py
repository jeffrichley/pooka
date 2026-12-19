"""The start-up sequence of `pooka serve` (spec #55, Start-up sequence).

1. Take `serve.lock`.
2. Back up `pooka.db` into `backups/`, keeping the last 10.
3. Refuse a database newer than the code, then migrate.
4. The sandbox pre-flight.
5. The canary.
6. Start the scheduler and the listeners.

`prepare` runs steps 1 to 5. Steps 4 and 5 are not built here: each is a `Preflight`
handed to `prepare`, and the first one that gives a reason refuses Runs. The server stays
up and says why through `/api/health`. Step 6 belongs to `pooka.serve`, which starts the
listeners first and runs steps 4 and 5 (`run_preflights`) behind them, so health answers
during the canary with Runs refused.
"""

import fcntl
import sqlite3
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from types import TracebackType
from typing import IO, Self

import structlog
from pydantic import BaseModel
from sqlalchemy import select

from pooka.clock import Clock
from pooka.config import Config
from pooka.core.workspace import AuthMode, create_workspace
from pooka.db.engine import Database
from pooka.db.migrate import require_not_newer, upgrade
from pooka.db.models import WorkspaceRow
from pooka.home import Home

BACKUPS_KEPT = 10
_BACKUP_PREFIX = "pooka-"
_BACKUP_STAMP = "%Y%m%dT%H%M%S%fZ"

log = structlog.get_logger()

Preflight = Callable[[Home, Config], Awaitable[str | None]]
"""A start-up check for steps 4 and 5. It returns why Runs must be refused, or `None`."""


class AlreadyServingError(Exception):
    """Another `pooka serve` holds this home's lock."""


class ServeLock:
    """The one-`serve`-per-home lock, held on `state/serve.lock` while open."""

    def __init__(self, home: Home) -> None:
        """Name the lock.

        Args:
            home: The install's home.
        """
        self._path = home.lock_file
        self._held: IO[str] | None = None

    def __enter__(self) -> Self:
        """Take the lock.

        Returns:
            This lock.

        Raises:
            AlreadyServingError: If another process, or another lock in this one,
                holds it.
        """
        descriptor = self._path.open("w")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            descriptor.close()
            message = f"another pooka serve already holds {self._path}"
            raise AlreadyServingError(message) from error
        self._held = descriptor
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        """Release the lock."""
        if self._held is not None:
            self._held.close()
            self._held = None


class RunsStatus(BaseModel):
    """Whether Runs may start, and if not, why."""

    allowed: bool
    reason: str | None = None


class Health(BaseModel):
    """What `/api/health` reports."""

    up: bool
    migrated: bool
    runs: RunsStatus
    auth_mode: AuthMode | None = None


@dataclass
class RunsGate:
    """Whether this server lets Runs start. Start-up checks close it with a reason."""

    _reason: str | None = None

    def refuse(self, reason: str) -> None:
        """Refuse Runs.

        Args:
            reason: Why, for the Person.
        """
        self._reason = reason

    def allow(self) -> None:
        """Allow Runs again: the start-up checks passed."""
        self._reason = None

    def status(self) -> RunsStatus:
        """Say whether Runs are allowed.

        Returns:
            The status, with the reason when refused.
        """
        return RunsStatus(allowed=self._reason is None, reason=self._reason)


CHECKS_RUNNING = "start-up checks running (the canary can take up to 15 minutes)"
"""Why Runs are refused while steps 4 and 5 have not finished."""


@dataclass
class ServerState:
    """A server that has finished steps 1 to 5 and holds its lock and database."""

    home: Home
    config: Config
    db: Database
    workspace_id: str
    lock: ServeLock
    runs: RunsGate = field(default_factory=RunsGate)

    def health(self) -> Health:
        """Report on this server.

        Returns:
            Up, migrated, and whether Runs are allowed.
        """
        return Health(up=True, migrated=True, runs=self.runs.status())

    async def close(self) -> None:
        """Close the database and release the lock."""
        await self.db.close()
        self.lock.__exit__(None, None, None)


def _back_up(home: Home, clock: Clock) -> None:
    """Copy the database to `backups/` (a consistent copy, WAL included), then prune."""
    if not home.db_file.exists():
        return
    stamp = clock.now().strftime(_BACKUP_STAMP)
    target = home.backups / f"{_BACKUP_PREFIX}{stamp}.db"
    source = sqlite3.connect(home.db_file)
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    for old in sorted(home.backups.glob(f"{_BACKUP_PREFIX}*.db"))[:-BACKUPS_KEPT]:
        old.unlink()


async def ensure_workspace(
    db: Database, config: Config, new_id: Callable[[], str]
) -> str:
    """Return the install's Workspace id, creating the Workspace on the first start.

    One install runs one Workspace in v0 (ADR 0004), so this is the one place that reads
    across Workspaces: it is how the install finds its own.
    """
    async with db.begin() as session:
        existing = (await session.execute(select(WorkspaceRow.id))).scalars().first()
        if existing is not None:
            return existing
        created = await create_workspace(
            session,
            workspace_id=new_id(),
            auth_mode="api_key",
            timezone=config.timezone,
        )
        return created.id


async def prepare(
    home: Home,
    config: Config,
    clock: Clock,
    *,
    preflights: Sequence[Preflight] = (),
    new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
) -> ServerState:
    """Run start-up steps 1 to 5.

    Args:
        home: The install's home.
        config: Its settings.
        clock: The clock that stamps backups.
        preflights: The checks for steps 4 and 5, in order. The first to give a reason
            refuses Runs and the rest are skipped.
        new_id: Makes the id of the first Workspace.

    Returns:
        The server's state, holding the lock. Close it to release the lock.

    Raises:
        AlreadyServingError: If another `pooka serve` holds the home.
        DatabaseNewerError: If the database is newer than this code.
    """
    lock = ServeLock(home)
    lock.__enter__()
    try:
        _back_up(home, clock)
        log.info("backup.done", backups=BACKUPS_KEPT)
        require_not_newer(home.db_file)
        upgrade(home.db_file)
        log.info("database.migrated")
        db = Database(home.db_file)
    except BaseException:
        lock.__exit__(None, None, None)
        raise
    state = ServerState(
        home=home,
        config=config,
        db=db,
        workspace_id=await ensure_workspace(db, config, new_id),
        lock=lock,
    )
    await run_preflights(state, preflights)
    return state


async def run_preflights(state: ServerState, preflights: Sequence[Preflight]) -> None:
    """Run start-up steps 4 and 5, then allow Runs or refuse them with the reason.

    Args:
        state: The started server. A caller that serves while this runs refuses Runs
            first (`CHECKS_RUNNING`), so no Run starts before the checks pass.
        preflights: The checks, in order. The first to give a reason refuses Runs and
            the rest are skipped.
    """
    for preflight in preflights:
        try:
            reason = await preflight(state.home, state.config)
        except Exception as error:
            reason = f"start-up check crashed: {error}"
        if reason is not None:
            state.runs.refuse(reason)
            log.warning("runs.refused", reason=reason)
            return
    state.runs.allow()
