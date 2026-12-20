"""`pooka runs list|show`, `/api/teams/{team}/runs` and `/api/runs/{run}`: one set of Runs."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import anyio
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typer.testing import CliRunner

from helpers_runs import (
    RESULT,
    STARTED,
    TEAM_YAML,
    RecordingTokens,
    play,
    seed_server,
    success,
    supervisor_for,
)
from pooka.cli import app
from pooka.core.run import create_run
from pooka.core.team import find_team_id, import_team
from pooka.core.workspace import create_workspace
from pooka.db.models import AgentRow
from pooka.shape import load_shape
from pooka.startup import ServerState
from pooka.transcript_view import BRIEF_LIMIT
from pooka.web import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
async def server(home: Path) -> AsyncIterator[ServerState]:
    state = await seed_server(home)
    yield state
    await state.close()


def client(state: ServerState) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(state)), base_url="http://test"
    )


async def invoke(cli: CliRunner, state: ServerState, *args: str) -> tuple[int, str]:
    """Run the CLI beside the open server, off this event loop."""

    def call() -> tuple[int, str]:
        result = cli.invoke(app, ["runs", *args, "--home", str(state.home.root)])
        return result.exit_code, result.output

    return await anyio.to_thread.run_sync(call)


async def start_two(server: ServerState, tmp_path: Path) -> tuple[str, str]:
    supervisor = supervisor_for(server, play(tmp_path, **success()))
    first = await supervisor.start("hello", "scribe")
    second = await supervisor.start("hello", "lead")
    return first.id, second.id


async def add_foreign_run(server: ServerState, tmp_path: Path) -> str:
    foreign = tmp_path / "foreign-teams"
    foreign.mkdir()
    async with server.db.begin() as session:
        await create_workspace(
            session, workspace_id="ws-other", auth_mode="plan", timezone="UTC"
        )
        team = await import_team(
            session,
            "ws-other",
            load_shape(TEAM_YAML.replace("name: hello", "name: secret")),
            foreign,
        )
        agent = (await _agent_ids(session, "ws-other"))[0]
        await create_run(
            session,
            "ws-other",
            run_id="foreign-run",
            team_id=team.id,
            agent_id=agent,
            wake_id=None,
            started_at=datetime(2026, 12, 18, tzinfo=UTC),
            model="m",
            transcript="runs/secret/foreign-run.jsonl",
        )
    return "foreign-run"


async def _agent_ids(session: AsyncSession, workspace_id: str) -> list[str]:
    found = await session.execute(
        select(AgentRow.id).where(AgentRow.workspace_id == workspace_id)
    )
    return list(found.scalars())


async def test_the_team_route_lists_the_teams_runs(
    server: ServerState, tmp_path: Path
) -> None:
    first, second = await start_two(server, tmp_path)

    async with client(server) as http:
        response = await http.get("/api/teams/hello/runs")

    assert response.status_code == 200
    listed = response.json()
    assert {r["id"] for r in listed} == {first, second}
    assert {r["team"] for r in listed} == {"hello"}


async def test_the_run_route_shows_one_run_in_full(
    server: ServerState, tmp_path: Path
) -> None:
    first, _ = await start_two(server, tmp_path)

    async with client(server) as http:
        response = await http.get(f"/api/runs/{first}")

    body = response.json()
    assert response.status_code == 200
    assert (body["id"], body["agent"], body["outcome"]) == (
        first,
        "scribe",
        "succeeded",
    )
    assert (body["turns"], body["session_id"], body["output_tokens"]) == (
        3,
        "sess-1",
        40,
    )


async def test_the_routes_refuse_what_the_workspace_does_not_have(
    server: ServerState, tmp_path: Path
) -> None:
    foreign = await add_foreign_run(server, tmp_path)

    async with client(server) as http:
        other_run = await http.get(f"/api/runs/{foreign}")
        other_transcript = await http.get(f"/api/runs/{foreign}/transcript")
        missing_transcript = await http.get("/api/runs/nope/transcript")
        other_team = await http.get("/api/teams/secret/runs")
        missing_team = await http.get("/api/teams/nope/runs")
        missing_run = await http.get("/api/runs/nope")

    assert [
        other_run.status_code,
        other_transcript.status_code,
        missing_transcript.status_code,
        other_team.status_code,
        missing_team.status_code,
        missing_run.status_code,
    ] == [404, 404, 404, 404, 404, 404]


async def test_the_cli_and_the_route_show_the_same_runs(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    first, second = await start_two(server, tmp_path)
    await add_foreign_run(server, tmp_path)

    code, output = await invoke(cli, server, "list", "hello")
    everything_code, everything = await invoke(cli, server, "list")
    async with client(server) as http:
        routed = {r["id"] for r in (await http.get("/api/teams/hello/runs")).json()}

    assert (code, everything_code) == (0, 0)
    assert routed == {first, second}
    assert all(run in output for run in routed)
    assert all(run in everything for run in routed)
    assert "foreign-run" not in everything


async def test_runs_show_prints_the_record(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    first, _ = await start_two(server, tmp_path)

    code, output = await invoke(cli, server, "show", first)

    assert code == 0
    for fact in (first, "scribe", "succeeded", "sess-1", f"runs/hello/{first}.jsonl"):
        assert fact in output


async def test_runs_show_prints_the_transcript_after_the_record(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    events = [
        STARTED,
        {
            "type": "message",
            "role": "assistant",
            "data": {
                "content": [
                    {"text": "I will add a line."},
                    {"id": "t1", "name": "Write", "input": {"file_path": "notes.md"}},
                ]
            },
        },
        {
            "type": "message",
            "role": "user",
            "data": {
                "content": [
                    {
                        "tool_use_id": "t1",
                        "content": "wrote notes.md",
                        "is_error": False,
                    }
                ]
            },
        },
        RESULT,
    ]
    supervisor = supervisor_for(server, play(tmp_path, events=events, exit_code=0))
    run = await supervisor.start("hello", "scribe")

    code, output = await invoke(cli, server, "show", run.id)

    assert code == 0
    record, _, transcript = output.partition("\nTranscript:\n")
    assert f"Transcript: runs/hello/{run.id}.jsonl" in record
    assert "assistant: I will add a line." in transcript
    assert "assistant: tool call Write" in transcript
    assert "notes.md" in transcript
    assert "user: tool result: wrote notes.md" in transcript


async def test_the_transcript_view_prints_messages_only_never_the_spec_it_carries(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    tokens = RecordingTokens()
    scenario = {**success(), "echo_spec": True}
    supervisor = supervisor_for(server, play(tmp_path, **scenario), tokens=tokens)
    run = await supervisor.start("hello", "scribe")

    _, output = await invoke(cli, server, "show", run.id)

    assert tokens.issued
    assert not any(token in output for _, token in tokens.issued)


async def test_the_transcript_route_gives_structured_events(
    server: ServerState, tmp_path: Path
) -> None:
    events = [
        STARTED,
        {
            "type": "message",
            "role": "assistant",
            "data": {
                "content": [
                    {"text": "I will add a line."},
                    {"id": "t1", "name": "Write", "input": {"file_path": "notes.md"}},
                ]
            },
        },
        {
            "type": "message",
            "role": "user",
            "data": {
                "content": [
                    {"tool_use_id": "t1", "content": "wrote notes.md", "is_error": True}
                ]
            },
        },
        RESULT,
    ]
    supervisor = supervisor_for(server, play(tmp_path, events=events, exit_code=0))
    run = await supervisor.start("hello", "scribe")

    async with client(server) as http:
        response = await http.get(f"/api/runs/{run.id}/transcript")

    assert response.status_code == 200
    shown = response.json()
    assert [event["kind"] for event in shown] == ["message", "tool_call", "result"]
    assert (shown[0]["role"], shown[0]["text"]) == ("assistant", "I will add a line.")
    call = shown[1]
    assert (call["tool"], call["result"], call["is_error"]) == (
        "Write",
        "wrote notes.md",
        True,
    )
    assert "notes.md" in call["input"]
    assert shown[2]["text"] == "succeeded"


async def test_the_transcript_route_briefs_what_the_cli_briefs(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    long_input = {"command": "echo " + "x" * 500}
    events = [
        STARTED,
        {
            "type": "message",
            "role": "assistant",
            "data": {"content": [{"id": "t1", "name": "Bash", "input": long_input}]},
        },
        RESULT,
    ]
    supervisor = supervisor_for(server, play(tmp_path, events=events, exit_code=0))
    run = await supervisor.start("hello", "scribe")

    _, output = await invoke(cli, server, "show", run.id)
    async with client(server) as http:
        shown = (await http.get(f"/api/runs/{run.id}/transcript")).json()

    briefed = shown[0]["input"]
    assert len(briefed) == BRIEF_LIMIT
    assert f"assistant: tool call Bash {briefed}" in output


async def test_the_transcript_route_never_shows_the_spec_it_carries(
    server: ServerState, tmp_path: Path
) -> None:
    tokens = RecordingTokens()
    scenario = {**success(), "echo_spec": True}
    supervisor = supervisor_for(server, play(tmp_path, **scenario), tokens=tokens)
    run = await supervisor.start("hello", "scribe")

    async with client(server) as http:
        body = (await http.get(f"/api/runs/{run.id}/transcript")).text

    assert tokens.issued
    assert not any(token in body for _, token in tokens.issued)


async def test_the_transcript_route_is_empty_for_a_run_with_no_transcript_file(
    server: ServerState, tmp_path: Path
) -> None:
    async with server.db.begin() as session:
        team = await find_team_id(session, server.workspace_id, "hello")
        agent = (await _agent_ids(session, server.workspace_id))[0]
        await create_run(
            session,
            server.workspace_id,
            run_id="no-file",
            team_id=str(team),
            agent_id=agent,
            wake_id=None,
            started_at=datetime(2026, 12, 18, tzinfo=UTC),
            model="m",
            transcript="runs/hello/no-file.jsonl",
        )

    async with client(server) as http:
        response = await http.get("/api/runs/no-file/transcript")

    assert (response.status_code, response.json()) == (200, [])


async def test_cli_times_are_in_the_workspace_timezone_and_name_the_zone(
    home: Path, tmp_path: Path, cli: CliRunner
) -> None:
    state = await seed_server(home, timezone="America/New_York")
    try:
        # FakeClock starts at 2026-12-18 07:00 UTC, which is 02:00 in New York.
        run = await supervisor_for(state, play(tmp_path, **success())).start(
            "hello", "scribe"
        )
        _, listed = await invoke(cli, state, "list")
        _, shown = await invoke(cli, state, "show", run.id)
    finally:
        await state.close()

    assert "2026-12-18 02:00:00 America/New_York" in listed
    assert "Started: 2026-12-18 02:00:00 America/New_York" in shown
    assert "07:00" not in listed + shown


async def test_the_cli_refuses_an_unknown_run_team_or_foreign_run(
    server: ServerState, tmp_path: Path, cli: CliRunner
) -> None:
    foreign = await add_foreign_run(server, tmp_path)

    unknown, _ = await invoke(cli, server, "show", "nope")
    other, _ = await invoke(cli, server, "show", foreign)
    team, _ = await invoke(cli, server, "list", "nope")

    assert (unknown, other, team) == (1, 1, 1)


async def test_the_cli_says_when_there_are_no_runs(
    server: ServerState, cli: CliRunner
) -> None:
    code, output = await invoke(cli, server, "list")

    assert code == 0
    assert "No Runs" in output


async def test_the_run_routes_need_a_signed_in_person(home: Path) -> None:
    from helpers import FakeClock
    from pooka.config import Config
    from pooka.home import Home
    from pooka.init import init_home
    from pooka.startup import prepare

    config = Config.defaults(dev=False, timezone="UTC")
    init_home(Home(home), config)
    state = await prepare(Home(home), config, FakeClock())

    async with client(state) as http:
        team = await http.get("/api/teams/hello/runs")
        one = await http.get("/api/runs/x")
        transcript = await http.get("/api/runs/x/transcript")

    await state.close()
    assert (team.status_code, one.status_code, transcript.status_code) == (
        401,
        401,
        401,
    )
