"""Teams in the core: import, export, listing, and what the database keeps."""

import stat
from pathlib import Path

import pytest
from sqlalchemy import select

from pooka.core.team import (
    TeamExistsError,
    TeamNotFoundError,
    export_team,
    import_team,
    list_teams,
)
from pooka.core.workspace import create_workspace
from pooka.db.engine import Database
from pooka.db.models import ScheduleRow
from pooka.shape import TeamShape, load_shape

pytestmark = pytest.mark.anyio

DOCUMENT = """\
name: hello
agents:
  - name: lead
    lead: true
    instructions: Shape the team.
    model: claude-sonnet-4-5
  - name: scribe
    instructions: Write notes.
    model: claude-haiku-4-5
    schedules:
      - cron: "*/5 * * * *"
      - at: "2026-12-25T07:00:00"
        skip_if_late: true
"""


def shape(text: str = DOCUMENT) -> TeamShape:
    return load_shape(text)


async def make_workspace(db: Database, workspace_id: str = "ws-a") -> None:
    async with db.begin() as session:
        await create_workspace(
            session, workspace_id=workspace_id, auth_mode="plan", timezone="UTC"
        )


@pytest.fixture
def teams_dir(tmp_path: Path) -> Path:
    path = tmp_path / "teams"
    path.mkdir()
    return path


async def test_importing_creates_version_one_and_the_team_directory(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)

    async with db.begin() as session:
        team = await import_team(session, "ws-a", shape(), teams_dir)

    assert (team.name, team.version) == ("hello", 1)
    assert (teams_dir / "hello").is_dir()


async def test_the_team_directory_is_private_to_pooka(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)

    async with db.begin() as session:
        await import_team(session, "ws-a", shape(), teams_dir)

    mode = stat.S_IMODE((teams_dir / "hello").stat().st_mode)
    assert mode & 0o077 == 0


async def test_export_after_import_is_the_same_shape_with_ids_filled_in(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    imported = shape()

    async with db.begin() as session:
        await import_team(session, "ws-a", imported, teams_dir)
    async with db.begin() as session:
        exported = await export_team(session, "ws-a", "hello")

    def without_ids(value: TeamShape) -> dict[str, object]:
        data = value.model_dump(mode="json")
        for agent in data["agents"]:
            agent.pop("id")
            for schedule in agent["schedules"]:
                schedule.pop("id")
        return data

    assert without_ids(exported) == without_ids(imported)
    ids = [a.id for a in exported.agents] + [
        s.id for a in exported.agents for s in a.schedules
    ]
    assert all(ids)
    assert len(set(ids)) == len(ids)


async def test_ids_written_in_the_document_are_kept(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    text = DOCUMENT.replace("- name: lead", "- id: the-lead\n    name: lead")

    async with db.begin() as session:
        await import_team(session, "ws-a", shape(text), teams_dir)
    async with db.begin() as session:
        exported = await export_team(session, "ws-a", "hello")

    assert exported.agents[0].id == "the-lead"


async def test_importing_an_existing_team_is_refused_and_changes_nothing(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    async with db.begin() as session:
        await import_team(session, "ws-a", shape(), teams_dir)
    changed = shape(DOCUMENT.replace("Write notes.", "Write more."))

    with pytest.raises(TeamExistsError):
        async with db.begin() as session:
            await import_team(session, "ws-a", changed, teams_dir)
    async with db.begin() as session:
        exported = await export_team(session, "ws-a", "hello")

    assert exported.agents[1].instructions == "Write notes."


async def test_a_second_team_may_not_reuse_another_teams_ids(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    first = DOCUMENT.replace("- name: lead", "- id: shared\n    name: lead")
    second = first.replace("name: hello", "name: other")
    async with db.begin() as session:
        await import_team(session, "ws-a", shape(first), teams_dir)

    with pytest.raises(TeamExistsError, match="shared"):
        async with db.begin() as session:
            await import_team(session, "ws-a", shape(second), teams_dir)

    assert not (teams_dir / "other").exists()


async def test_a_stray_directory_refuses_the_import_and_is_left_alone(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    (teams_dir / "hello").mkdir()
    (teams_dir / "hello" / "mine.txt").write_text("keep")

    with pytest.raises(TeamExistsError):
        async with db.begin() as session:
            await import_team(session, "ws-a", shape(), teams_dir)
    async with db.begin() as session:
        listed = await list_teams(session, "ws-a")

    assert listed == []
    assert (teams_dir / "hello" / "mine.txt").read_text() == "keep"


async def test_a_failed_import_removes_the_directory_it_made(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)

    with pytest.raises(RuntimeError):
        async with db.begin() as session:
            await import_team(session, "ws-a", shape(), teams_dir)
            raise RuntimeError

    assert not (teams_dir / "hello").exists()
    async with db.begin() as session:
        assert await list_teams(session, "ws-a") == []


async def test_listing_names_each_team_with_its_lead_and_agents(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    async with db.begin() as session:
        await import_team(session, "ws-a", shape(), teams_dir)

    async with db.begin() as session:
        (summary,) = await list_teams(session, "ws-a")

    assert summary.name == "hello"
    assert summary.version == 1
    assert summary.lead == "lead"
    assert summary.agents == ["lead", "scribe"]


async def test_exporting_an_unknown_team_is_refused(db: Database) -> None:
    await make_workspace(db)

    with pytest.raises(TeamNotFoundError):
        async with db.begin() as session:
            await export_team(session, "ws-a", "nope")


async def test_a_one_shot_without_an_offset_is_stored_as_workspace_time(
    db: Database, teams_dir: Path
) -> None:
    async with db.begin() as session:
        await create_workspace(
            session, workspace_id="ws-a", auth_mode="plan", timezone="Asia/Tokyo"
        )

    async with db.begin() as session:
        await import_team(session, "ws-a", shape(), teams_dir)
        rows = (await session.execute(select(ScheduleRow))).scalars().all()

    once = next(r for r in rows if r.run_at is not None)
    # 07:00 in Tokyo (UTC+9) is 22:00 the day before in UTC.
    assert once.run_at == "2026-12-24T22:00:00+00:00"
    assert once.skip_if_late is True
    cron = next(r for r in rows if r.cron is not None)
    assert cron.cron == "*/5 * * * *"


async def import_named(
    db: Database, teams_dir: Path, name: str, workspace_id: str = "ws-a"
) -> None:
    async with db.begin() as session:
        await import_team(
            session,
            workspace_id,
            shape(DOCUMENT.replace("name: hello", f"name: {name}")),
            teams_dir,
            new_id=iter(f"{name}-{n}" for n in range(10)).__next__,
        )


async def hues(db: Database, workspace_id: str = "ws-a") -> dict[str, int]:
    async with db.begin() as session:
        return {t.name: t.hue for t in await list_teams(session, workspace_id)}


async def test_each_new_team_takes_the_lowest_hue_not_yet_used(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)

    for name in ("a", "b", "c"):
        await import_named(db, teams_dir, name)

    assert await hues(db) == {"a": 1, "b": 2, "c": 3}


async def test_the_seventh_team_starts_the_hues_again_at_one(
    db: Database, teams_dir: Path
) -> None:
    await make_workspace(db)
    names = ["a", "b", "c", "d", "e", "f", "g", "h"]

    for name in names:
        await import_named(db, teams_dir, name)

    assert await hues(db) == dict(zip(names, [1, 2, 3, 4, 5, 6, 1, 2], strict=True))


async def test_hues_are_given_out_per_workspace(
    db: Database, tmp_path: Path, teams_dir: Path
) -> None:
    await make_workspace(db)
    await make_workspace(db, "ws-b")
    other_dir = tmp_path / "other-teams"
    other_dir.mkdir()
    await import_named(db, teams_dir, "a")

    await import_named(db, other_dir, "b", "ws-b")

    assert await hues(db, "ws-b") == {"b": 1}
