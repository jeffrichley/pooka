"""The Workspace contract: two Workspaces in one process never see each other.

Every later ticket that adds a table adds its reads to `READS` below, so the
boundary is proven table by table.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from helpers_secrets import MemoryKeyStore
from pooka.core.person import get_person, sign_in, unbind_person
from pooka.core.run import (
    RunNotFoundError,
    create_run,
    finish_run,
    list_runs,
    require_run,
)
from pooka.core.secrets import SecretNotFoundError, SqliteSecretStore
from pooka.core.team import TeamNotFoundError, export_team, import_team, list_teams
from pooka.core.workspace import (
    AuthMode,
    Workspace,
    WorkspaceNotFoundError,
    create_workspace,
    require_workspace,
    set_auth_mode,
)
from pooka.db.engine import Database
from pooka.db.models import Base
from pooka.shape import load_shape

pytestmark = pytest.mark.anyio


async def two_workspaces(db: Database) -> None:
    async with db.begin() as session:
        await create_workspace(
            session, workspace_id="ws-a", auth_mode="api_key", timezone="Europe/Dublin"
        )
        await create_workspace(
            session, workspace_id="ws-b", auth_mode="api_key", timezone="Asia/Tokyo"
        )


async def test_a_workspace_is_read_back_as_created(db: Database) -> None:
    async with db.begin() as session:
        await create_workspace(
            session, workspace_id="ws-a", auth_mode="plan", timezone="Europe/Dublin"
        )
    async with db.begin() as session:
        found = await require_workspace(session, "ws-a")

    assert found == Workspace(id="ws-a", auth_mode="plan", timezone="Europe/Dublin")


async def test_a_read_returns_only_its_own_workspace(db: Database) -> None:
    await two_workspaces(db)

    async with db.begin() as session:
        a = await require_workspace(session, "ws-a")
        b = await require_workspace(session, "ws-b")

    assert (a.timezone, b.timezone) == ("Europe/Dublin", "Asia/Tokyo")


async def test_a_write_in_one_workspace_leaves_the_other_alone(db: Database) -> None:
    await two_workspaces(db)

    async with db.begin() as session:
        await set_auth_mode(session, "ws-a", "plan")
    async with db.begin() as session:
        a = await require_workspace(session, "ws-a")
        b = await require_workspace(session, "ws-b")

    assert (a.auth_mode, b.auth_mode) == ("plan", "api_key")


async def test_secrets_are_per_workspace(db: Database) -> None:
    await two_workspaces(db)
    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    async with db.begin() as session:
        await store.set(session, "ws-a", "k", "a-value")
        await store.set(session, "ws-b", "k", "b-value")
    async with db.begin() as session:
        await store.set(session, "ws-a", "k", "a-changed")
    async with db.begin() as session:
        a = await store.get(session, "ws-a", "k")
        b = await store.get(session, "ws-b", "k")
        with pytest.raises(SecretNotFoundError):
            await store.get(session, "ws-missing", "k")

    assert (a, b) == ("a-changed", "b-value")


async def test_a_secret_cannot_belong_to_a_missing_workspace(db: Database) -> None:
    from sqlalchemy.exc import IntegrityError

    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    with pytest.raises(IntegrityError):
        async with db.begin() as session:
            await store.set(session, "ws-missing", "k", "v")


async def test_an_unknown_workspace_is_refused(db: Database) -> None:
    await two_workspaces(db)

    async with db.begin() as session:
        with pytest.raises(WorkspaceNotFoundError):
            await require_workspace(session, "ws-missing")


async def test_an_unknown_auth_mode_is_refused_by_the_database(db: Database) -> None:
    from sqlalchemy.exc import IntegrityError

    bad: AuthMode = "nope"  # type: ignore[assignment]  # an unknown mode, to check it is refused
    with pytest.raises(IntegrityError):
        async with db.begin() as session:
            await create_workspace(
                session, workspace_id="ws-x", auth_mode=bad, timezone="UTC"
            )


def test_every_table_but_workspace_carries_a_workspace_id() -> None:
    """The catalogue: a new table without `workspace_id` fails here."""
    missing = [
        name
        for name, table in Base.metadata.tables.items()
        if name != "workspace" and "workspace_id" not in table.c
    ]

    assert missing == []


def test_every_constraint_is_named() -> None:
    unnamed = [
        f"{table.name}: {constraint!r}"
        for table in Base.metadata.tables.values()
        for constraint in table.constraints
        if constraint.name is None
    ]

    assert unnamed == []


async def test_a_person_is_bound_per_workspace_and_unbinding_leaves_the_other(
    db: Database,
) -> None:
    await two_workspaces(db)

    async with db.begin() as session:
        await sign_in(session, "ws-a", "ada@example")
        await sign_in(session, "ws-b", "bo@example")
        await unbind_person(session, "ws-a")
    async with db.begin() as session:
        a = await get_person(session, "ws-a")
        b = await get_person(session, "ws-b")

    assert a is None
    assert b is not None
    assert (b.workspace_id, b.subject) == ("ws-b", "bo@example")


async def test_a_subject_bound_in_one_workspace_does_not_block_another(
    db: Database,
) -> None:
    await two_workspaces(db)

    async with db.begin() as session:
        await sign_in(session, "ws-a", "ada@example")
        other = await sign_in(session, "ws-b", "ada@example")

    assert other.workspace_id == "ws-b"


async def test_teams_are_read_and_exported_per_workspace(
    db: Database, tmp_path: Path
) -> None:
    await two_workspaces(db)
    for workspace, name in (("ws-a", "alpha"), ("ws-b", "beta")):
        teams_dir = tmp_path / workspace
        teams_dir.mkdir()
        shape = load_shape(
            f"name: {name}\nagents:\n  - {{name: l, lead: true, instructions: i,"
            " model: m}\n"
        )
        async with db.begin() as session:
            await import_team(session, workspace, shape, teams_dir)

    async with db.begin() as session:
        a = [t.name for t in await list_teams(session, "ws-a")]
        b = [t.name for t in await list_teams(session, "ws-b")]
        with pytest.raises(TeamNotFoundError):
            await export_team(session, "ws-a", "beta")

    assert (a, b) == (["alpha"], ["beta"])


async def test_runs_are_read_and_finished_per_workspace(
    db: Database, tmp_path: Path
) -> None:
    await two_workspaces(db)
    team_ids = {}
    agent_ids = {}
    for workspace, name in (("ws-a", "alpha"), ("ws-b", "beta")):
        teams_dir = tmp_path / workspace
        teams_dir.mkdir()
        shape = load_shape(
            f"name: {name}\nagents:\n  - {{name: l, lead: true, instructions: i,"
            " model: m}\n"
        )
        async with db.begin() as session:
            team = await import_team(session, workspace, shape, teams_dir)
            team_ids[workspace] = team.id
            agent_ids[workspace] = (
                (await export_team(session, workspace, name)).agents[0].id
            )
        async with db.begin() as session:
            await create_run(
                session,
                workspace,
                run_id=f"run-{workspace}",
                team_id=team.id,
                agent_id=agent_ids[workspace] or "",
                wake_id=None,
                started_at=datetime(2026, 12, 18, tzinfo=UTC),
                model="m",
                transcript=f"runs/{name}/run-{workspace}.jsonl",
            )

    async with db.begin() as session:
        a = [r.id for r in await list_runs(session, "ws-a")]
        b = [r.id for r in await list_runs(session, "ws-b")]
        with pytest.raises(RunNotFoundError):
            await require_run(session, "ws-a", "run-ws-b")
        with pytest.raises(RunNotFoundError):
            await finish_run(
                session,
                "ws-a",
                "run-ws-b",
                ended_at=datetime(2026, 12, 18, tzinfo=UTC),
                outcome="failed",
                result=None,
                error=None,
            )
        with pytest.raises(TeamNotFoundError):
            await list_runs(session, "ws-a", team="beta")

    assert (a, b) == (["run-ws-a"], ["run-ws-b"])


async def test_a_run_cannot_point_at_another_workspaces_agent(
    db: Database, tmp_path: Path
) -> None:
    from sqlalchemy.exc import IntegrityError

    await two_workspaces(db)
    (tmp_path / "a").mkdir()
    shape = load_shape(
        "name: alpha\nagents:\n  - {name: l, lead: true, instructions: i, model: m}\n"
    )
    async with db.begin() as session:
        team = await import_team(session, "ws-a", shape, tmp_path / "a")
        agent = (await export_team(session, "ws-a", "alpha")).agents[0].id

    with pytest.raises(IntegrityError):
        async with db.begin() as session:
            await create_run(
                session,
                "ws-b",
                run_id="x",
                team_id=team.id,
                agent_id=agent or "",
                wake_id=None,
                started_at=datetime(2026, 12, 18, tzinfo=UTC),
                model="m",
                transcript="t",
            )
