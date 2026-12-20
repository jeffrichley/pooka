"""Run records as the host's CLI reaches them: read from an install's database."""

from zoneinfo import ZoneInfo

from pooka.core.run import DEFAULT_LIST_LIMIT, Run, list_runs, require_run
from pooka.core.workspace import require_workspace
from pooka.db.engine import Database
from pooka.home import Home
from pooka.install_teams import install_workspace_id, require_served
from pooka.transcript_view import (
    TranscriptEvent,
    render_transcript,
    transcript_events,
)


async def list_install_runs(
    home: Home, team: str | None, limit: int = DEFAULT_LIST_LIMIT
) -> list[Run]:
    """List the install's Runs, newest first.

    Args:
        home: The install's home. It must have been started once.
        team: Only this Team's Runs, by name. Default: every Team's.
        limit: At most this many.

    Returns:
        The Runs.

    Raises:
        NoInstallDatabaseError: If the install has no migrated database.
        TeamNotFoundError: If `team` is given and there is no such Team.
    """
    require_served(home)
    db = Database(home.db_file)
    try:
        workspace_id = await install_workspace_id(db)
        async with db.begin() as session:
            return await list_runs(session, workspace_id, team=team, limit=limit)
    finally:
        await db.close()


async def show_install_run(home: Home, run_id: str) -> Run:
    """Read one of the install's Runs.

    Args:
        home: The install's home. It must have been started once.
        run_id: The Run's id.

    Returns:
        The Run.

    Raises:
        NoInstallDatabaseError: If the install has no migrated database.
        RunNotFoundError: If there is no such Run.
    """
    require_served(home)
    db = Database(home.db_file)
    try:
        workspace_id = await install_workspace_id(db)
        async with db.begin() as session:
            return await require_run(session, workspace_id, run_id)
    finally:
        await db.close()


async def install_timezone(home: Home) -> ZoneInfo:
    """Read the install's Workspace timezone.

    Args:
        home: The install's home. It must have been started once.

    Returns:
        The Workspace's timezone, in which the CLI shows times.

    Raises:
        NoInstallDatabaseError: If the install has no migrated database.
    """
    require_served(home)
    db = Database(home.db_file)
    try:
        workspace_id = await install_workspace_id(db)
        async with db.begin() as session:
            return ZoneInfo((await require_workspace(session, workspace_id)).timezone)
    finally:
        await db.close()


def _transcript_lines(home: Home, run: Run) -> list[str]:
    """The raw event lines of a Run's transcript: none when it is not on disk."""
    if run.transcript is None:
        return []
    path = (home.root / run.transcript).resolve()
    if not path.is_relative_to(home.runs.resolve()) or not path.is_file():
        return []
    return path.read_text(errors="replace").splitlines()


def read_transcript(home: Home, run: Run) -> list[str]:
    """Read a recorded Run's transcript, readably.

    Args:
        home: The install's home.
        run: The Run, as recorded.

    Returns:
        The transcript's lines, as `render_transcript` shows them. Empty when the Run
        has no transcript on disk.
    """
    return render_transcript(_transcript_lines(home, run))


def read_transcript_events(home: Home, run: Run) -> list[TranscriptEvent]:
    """Read a recorded Run's transcript as structured events, for the web API.

    Args:
        home: The install's home.
        run: The Run, as recorded.

    Returns:
        The transcript's events, briefed as `read_transcript` briefs them. Empty when
        the Run has no transcript on disk.
    """
    return transcript_events(_transcript_lines(home, run))
