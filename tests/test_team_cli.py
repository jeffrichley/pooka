"""`pooka team import|export` and `/api/teams`, driven the way a person drives them."""

import stat
from pathlib import Path

import anyio
import httpx
import pytest
import yaml
from click.testing import Result
from typer.testing import CliRunner

from helpers import FakeClock, read_rows
from pooka.cli import app
from pooka.config import Config
from pooka.core.team import import_team
from pooka.core.workspace import create_workspace
from pooka.home import Home
from pooka.init import init_home
from pooka.shape import load_shape
from pooka.startup import ServerState, prepare
from pooka.web import create_app

CONFIG = Config.defaults(dev=True, timezone="UTC")

HELLO = """\
name: hello
agents:
  - name: lead
    lead: true
    instructions: Shape the team.
    model: claude-sonnet-4-5
  - name: scribe
    instructions: |
      Append a line to notes.md.
      Keep it short.
    model: claude-haiku-4-5
    schedules:
      - cron: "*/5 * * * *"
"""


@pytest.fixture
def install(home: Path) -> Home:
    installed = Home(home)
    init_home(installed, CONFIG)
    return installed


async def start_once(install: Home) -> None:
    state = await prepare(install, CONFIG, FakeClock())
    await state.close()


@pytest.fixture
def served(install: Home) -> Home:
    """An install that has been started once, so its database is migrated."""
    anyio.run(start_once, install)
    return install


def run(cli: CliRunner, install: Home, *args: str) -> Result:
    return cli.invoke(app, ["team", *args, "--home", str(install.root)])


def write(path: Path, text: str) -> Path:
    path.write_text(text)
    return path


def team_rows(install: Home) -> list[tuple[object, ...]]:
    return read_rows(install.db_file, "SELECT name FROM team")


def test_import_then_export_round_trips(
    cli: CliRunner, served: Home, tmp_path: Path
) -> None:
    source = write(tmp_path / "hello.yaml", HELLO)

    imported = run(cli, served, "import", str(source))
    exported = run(cli, served, "export", "hello")

    assert imported.exit_code == 0
    assert exported.exit_code == 0
    assert "id" in exported.output
    again = load_shape(exported.output)
    original = load_shape(HELLO)
    assert [a.name for a in again.agents] == [a.name for a in original.agents]
    assert again.agents[1].instructions == original.agents[1].instructions
    assert again.agents[1].schedules[0].cron == "*/5 * * * *"


def test_the_example_team_imports_and_exports_exactly_as_written(
    cli: CliRunner, served: Home
) -> None:
    example = Path(__file__).parent.parent / "examples" / "hello-team.yaml"

    imported = run(cli, served, "import", str(example))
    exported = run(cli, served, "export", "hello")

    assert imported.exit_code == 0
    assert yaml.safe_load(exported.output) == yaml.safe_load(example.read_text())


def test_the_example_team_has_a_lead_and_a_scribe_that_wakes_every_five_minutes() -> (
    None
):
    example = Path(__file__).parent.parent / "examples" / "hello-team.yaml"

    lead, scribe = load_shape(example.read_text()).agents

    assert (lead.lead, lead.continuity, lead.schedules) == (True, "resume", [])
    assert [s.cron for s in scribe.schedules] == ["*/5 * * * *"]
    assert scribe.shell is False


def test_the_example_team_uses_the_current_models() -> None:
    example = Path(__file__).parent.parent / "examples" / "hello-team.yaml"

    lead, scribe = load_shape(example.read_text()).agents

    assert (lead.model, scribe.model) == ("claude-sonnet-5-5", "claude-haiku-5-5")


def test_export_to_a_file_can_be_imported_into_another_install(
    cli: CliRunner, served: Home, tmp_path: Path
) -> None:
    run(cli, served, "import", str(write(tmp_path / "hello.yaml", HELLO)))
    out = tmp_path / "out.yaml"
    other = Home(tmp_path / "other")
    init_home(other, CONFIG)
    anyio.run(start_once, other)

    exported = run(cli, served, "export", "hello", "--output", str(out))
    imported = run(cli, other, "import", str(out))

    assert exported.exit_code == 0
    assert imported.exit_code == 0
    assert (other.teams / "hello").is_dir()


def test_import_makes_the_team_directory_owned_by_pooka(
    cli: CliRunner, served: Home, tmp_path: Path
) -> None:
    run(cli, served, "import", str(write(tmp_path / "hello.yaml", HELLO)))

    directory = served.teams / "hello"
    assert directory.is_dir()
    assert stat.S_IMODE(directory.stat().st_mode) & 0o077 == 0
    assert directory.stat().st_uid == Path(served.root).stat().st_uid


@pytest.mark.parametrize(
    "document",
    [
        HELLO.replace("lead: true", "lead: false"),
        HELLO.replace("    model: claude-haiku-4-5", "    model: m\n    lead: true"),
        HELLO.replace("*/5 * * * *", "every five minutes"),
        HELLO.replace("    instructions: |", "    colour: red\n    instructions: |"),
        "not: a team",
    ],
    ids=["no-lead", "two-leads", "bad-cron", "unknown-field", "no-agents"],
)
def test_an_invalid_shape_is_refused_and_leaves_nothing_behind(
    cli: CliRunner, served: Home, tmp_path: Path, document: str
) -> None:
    result = run(cli, served, "import", str(write(tmp_path / "bad.yaml", document)))

    assert result.exit_code == 1
    assert team_rows(served) == []
    assert list(served.teams.iterdir()) == []


def test_a_missing_file_is_refused(
    cli: CliRunner, served: Home, tmp_path: Path
) -> None:
    result = run(cli, served, "import", str(tmp_path / "nope.yaml"))

    assert result.exit_code == 1


def test_importing_an_existing_team_again_is_refused_and_changes_nothing(
    cli: CliRunner, served: Home, tmp_path: Path
) -> None:
    run(cli, served, "import", str(write(tmp_path / "a.yaml", HELLO)))
    changed = write(tmp_path / "b.yaml", HELLO.replace("Shape the", "Wreck the"))

    result = run(cli, served, "import", str(changed))
    exported = run(cli, served, "export", "hello")

    assert result.exit_code == 1
    assert "Wreck" not in exported.output
    assert "Shape the team" in exported.output


def test_exporting_an_unknown_team_is_refused(cli: CliRunner, served: Home) -> None:
    result = run(cli, served, "export", "nope")

    assert result.exit_code == 1


def test_an_install_that_was_never_served_is_refused(
    cli: CliRunner, install: Home, tmp_path: Path
) -> None:
    result = run(cli, install, "import", str(write(tmp_path / "a.yaml", HELLO)))

    assert result.exit_code == 1


def get_client(state: ServerState) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(state)), base_url="http://test"
    )


@pytest.mark.anyio
async def test_api_teams_lists_only_the_bound_workspaces_teams(
    install: Home, tmp_path: Path
) -> None:
    state = await prepare(install, CONFIG, FakeClock())
    foreign_dir = tmp_path / "foreign-teams"
    foreign_dir.mkdir()
    async with state.db.begin() as session:
        await import_team(session, state.workspace_id, load_shape(HELLO), install.teams)
        await create_workspace(
            session, workspace_id="ws-other", auth_mode="plan", timezone="UTC"
        )
        await import_team(
            session,
            "ws-other",
            load_shape(HELLO.replace("name: hello", "name: secret")),
            foreign_dir,
        )

    async with get_client(state) as http:
        response = await http.get("/api/teams")

    await state.close()
    assert response.status_code == 200
    (listed,) = response.json()
    assert listed["name"] == "hello"
    assert listed["hue"] == 1
    assert listed["lead"] == "lead"
    assert listed["agents"] == ["lead", "scribe"]


@pytest.mark.anyio
async def test_api_teams_needs_a_signed_in_person(install: Home) -> None:
    state = await prepare(
        install, Config.defaults(dev=False, timezone="UTC"), FakeClock()
    )

    async with get_client(state) as http:
        response = await http.get("/api/teams")

    await state.close()
    assert response.status_code == 401
