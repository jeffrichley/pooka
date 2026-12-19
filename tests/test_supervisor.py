"""The Run supervisor, against the fake worker: outcomes, caps, environment, refusal."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from helpers import FakeClock
from helpers_runs import (
    MESSAGE,
    PROXY_URL,
    RESULT,
    STARTED,
    RecordingTokens,
    play,
    seed_server,
    seed_wake,
    success,
    supervisor_for,
    transcript_lines,
)
from pooka.core.run import list_runs, require_run
from pooka.run_contract import WORKER_ENV_VARS, ExitCode
from pooka.startup import ServerState
from pooka.supervisor import (
    AgentNotFoundError,
    RunsRefusedError,
    Timings,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
async def server(home: Path) -> AsyncIterator[ServerState]:
    state = await seed_server(home)
    yield state
    await state.close()


async def all_runs(state: ServerState) -> list[str]:
    async with state.db.begin() as session:
        return [r.id for r in await list_runs(session, state.workspace_id)]


async def test_a_scripted_success_is_recorded_with_its_usage_and_transcript(
    server: ServerState, tmp_path: Path
) -> None:
    supervisor = supervisor_for(server, play(tmp_path, **success()))

    run = await supervisor.start("hello", "scribe")

    assert run.outcome == "succeeded"
    assert (run.turns, run.compactions, run.session_id) == (3, 2, "sess-1")
    assert (run.input_tokens, run.output_tokens) == (100, 40)
    assert (run.cache_read_tokens, run.cache_creation_tokens) == (7, 5)
    assert run.cost_usd == pytest.approx(0.0123)
    assert run.ended_at is not None
    assert [e["type"] for e in transcript_lines(server.home, run)] == [
        "started",
        "message",
        "result",
    ]
    assert run.transcript == f"runs/hello/{run.id}.jsonl"


async def test_the_recorded_run_reads_back_the_same(
    server: ServerState, tmp_path: Path
) -> None:
    run = await supervisor_for(server, play(tmp_path, **success())).start(
        "hello", "scribe"
    )

    async with server.db.begin() as session:
        again = await require_run(session, server.workspace_id, run.id)

    assert again == run


@pytest.mark.parametrize(
    ("exit_code", "outcome"),
    [
        (ExitCode.SUCCEEDED, "succeeded"),
        (ExitCode.FAILED, "failed"),
        (ExitCode.CAPPED, "capped"),
        (ExitCode.RATE_LIMITED, "rate-limited"),
        (ExitCode.REFUSED, "refused"),
        (3, "failed"),
    ],
)
async def test_exit_codes_map_to_outcomes(
    server: ServerState, tmp_path: Path, exit_code: int, outcome: str
) -> None:
    scenario = {**success(), "exit_code": int(exit_code)}

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert run.outcome == outcome


async def test_the_exit_code_decides_over_the_result_event(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {**success(outcome="succeeded"), "exit_code": int(ExitCode.FAILED)}

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert (run.outcome, run.turns) == ("failed", 3)


async def test_a_rate_limited_run_keeps_the_reset_time(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {
        "events": [
            STARTED,
            {**RESULT, "outcome": "rate-limited", "reset_at": "2026-12-18T12:00:00Z"},
        ],
        "exit_code": int(ExitCode.RATE_LIMITED),
    }

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert run.rate_limit_reset_at is not None
    assert run.rate_limit_reset_at.isoformat().startswith("2026-12-18T12:00:00")


async def test_a_crash_is_recorded_as_interrupted(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {"events": [STARTED, MESSAGE], "end": "crash"}

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert run.outcome == "interrupted"
    assert run.session_id == "sess-1"
    assert run.ended_at is not None


async def test_a_run_cancelled_mid_flight_ends_interrupted_and_its_worker_dies(
    server: ServerState, tmp_path: Path
) -> None:
    marker = tmp_path / "started"
    scenario = {"events": [STARTED], "end": "hang", "marker": str(marker)}
    supervisor = supervisor_for(server, play(tmp_path, **scenario))
    task = asyncio.create_task(supervisor.start("hello", "scribe"))
    while not marker.exists():
        await asyncio.sleep(0.02)

    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    async with server.db.begin() as session:
        [run] = await list_runs(session, server.workspace_id)
    assert (run.outcome, run.ended_at is not None) == ("interrupted", True)


async def test_a_clean_exit_without_a_result_is_failed(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {"events": [STARTED, MESSAGE], "exit_code": 0}

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert run.outcome == "failed"


async def test_a_line_that_is_not_an_event_is_ignored(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {**success(), "noise": True}

    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    assert run.outcome == "succeeded"
    assert len(transcript_lines(server.home, run)) == 3


async def test_a_worker_that_cannot_launch_is_a_failed_run(
    server: ServerState, tmp_path: Path
) -> None:
    supervisor = supervisor_for(server, [str(tmp_path / "no-such-worker")])

    run = await supervisor.start("hello", "scribe")

    assert run.outcome == "failed"


@pytest.mark.parametrize(
    "handling",
    [
        {"on_sigint": "exit"},
        {"on_sigint": "ignore"},
        {"on_sigint": "ignore", "on_sigterm": "ignore"},
    ],
    ids=["interrupted", "terminated-after-grace", "killed-as-last-resort"],
)
async def test_a_hanging_worker_is_stopped_and_ends_capped(
    server: ServerState, tmp_path: Path, handling: dict[str, str]
) -> None:
    scenario = {"events": [STARTED], "end": "hang", **handling}
    timings = Timings(interrupt_grace=0.3, terminate_grace=0.3, wall_clock_cap=0.3)

    run = await supervisor_for(
        server, play(tmp_path, **scenario), timings=timings
    ).start("hello", "scribe")

    assert run.outcome == "capped"
    assert run.ended_at is not None


def test_the_default_timings_are_the_specs_and_use_the_agents_own_cap() -> None:
    timings = Timings()

    assert (timings.interrupt_grace, timings.wall_clock_cap) == (30, None)


async def test_the_worker_gets_only_the_allowed_environment(
    server: ServerState, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "real-key-from-the-parent")
    monkeypatch.setenv("SOME_OTHER", "x")
    tokens = RecordingTokens()
    scenario = {**success(), "dump_env": True}

    run = await supervisor_for(server, play(tmp_path, **scenario), tokens=tokens).start(
        "hello", "scribe"
    )

    seen = transcript_lines(server.home, run)[0]["data"]["env"]
    # macOS adds this one itself to any process it starts; it is not ours.
    assert set(seen) - {"__CF_USER_TEXT_ENCODING"} == set(WORKER_ENV_VARS)
    assert seen["ANTHROPIC_BASE_URL"] == PROXY_URL
    assert seen["ANTHROPIC_AUTH_TOKEN"] == tokens.issued[0][1]
    assert seen["CLAUDE_CONFIG_DIR"].startswith(str(server.home.runtime))
    assert seen["HOME"] != str(Path.home())


async def test_the_runs_token_is_issued_then_revoked(
    server: ServerState, tmp_path: Path
) -> None:
    tokens = RecordingTokens()

    run = await supervisor_for(
        server, play(tmp_path, **success()), tokens=tokens
    ).start("hello", "scribe")

    assert [r for r, _ in tokens.issued] == [run.id]
    assert tokens.revoked == [run.id]


async def test_the_token_is_revoked_even_when_the_run_fails(
    server: ServerState, tmp_path: Path
) -> None:
    tokens = RecordingTokens()
    scenario = {"events": [STARTED], "end": "crash"}

    run = await supervisor_for(server, play(tmp_path, **scenario), tokens=tokens).start(
        "hello", "scribe"
    )

    assert tokens.revoked == [run.id]


async def test_the_token_never_reaches_the_transcript_or_the_record(
    server: ServerState, tmp_path: Path
) -> None:
    tokens = RecordingTokens()
    scenario = {**success(), "echo_spec": True}

    run = await supervisor_for(server, play(tmp_path, **scenario), tokens=tokens).start(
        "hello", "scribe"
    )

    token = tokens.issued[0][1]
    text = (server.home.root / (run.transcript or "")).read_text()
    assert token not in text
    assert token not in run.model_dump_json()


async def test_the_spec_carries_the_agent_the_team_directory_and_its_tools(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {**success(), "echo_spec": True}
    supervisor = supervisor_for(server, play(tmp_path, **scenario))

    plain = await supervisor.start("hello", "scribe")
    shell = await supervisor.start("hello", "runner")

    spec = transcript_lines(server.home, plain)[0]["data"]["spec"]
    assert spec["cwd"] == str(server.home.teams / "hello")
    assert spec["instructions"] == "Append a line to notes.md."
    assert spec["network_allowlist"] == ["example.com"]
    assert (spec["model"], spec["run_id"], spec["proxy_url"]) == (
        "claude-haiku-4-5",
        plain.id,
        PROXY_URL,
    )
    assert "Bash" not in spec["allowed_tools"]
    shell_spec = transcript_lines(server.home, shell)[0]["data"]["spec"]
    assert "Bash" in shell_spec["allowed_tools"]


async def test_a_resume_agent_resumes_its_last_session_and_a_fresh_one_does_not(
    server: ServerState, tmp_path: Path
) -> None:
    clock = FakeClock()
    scenario = {**success(), "echo_spec": True}
    supervisor = supervisor_for(server, play(tmp_path, **scenario), clock=clock)

    first_lead = await supervisor.start("hello", "lead")
    clock.advance(timedelta(minutes=1))
    await supervisor.start("hello", "scribe")
    clock.advance(timedelta(minutes=1))
    second_lead = await supervisor.start("hello", "lead")
    clock.advance(timedelta(minutes=1))
    second_scribe = await supervisor.start("hello", "scribe")

    first = transcript_lines(server.home, first_lead)[0]["data"]["spec"]
    second = transcript_lines(server.home, second_lead)[0]["data"]["spec"]
    fresh = transcript_lines(server.home, second_scribe)[0]["data"]["spec"]
    assert first["session_id"] is None
    assert second["session_id"] == "sess-1"
    assert fresh["session_id"] is None


async def test_runs_are_refused_while_the_server_refuses_them_and_leave_no_row(
    server: ServerState, tmp_path: Path
) -> None:
    server.runs.refuse("sandbox pre-flight failed")
    marker = tmp_path / "worker-started"
    supervisor = supervisor_for(server, play(tmp_path, **success(), marker=str(marker)))

    with pytest.raises(RunsRefusedError, match="sandbox pre-flight failed"):
        await supervisor.start("hello", "scribe")

    assert not marker.exists()
    assert await all_runs(server) == []


async def test_an_unknown_agent_is_refused_before_anything_starts(
    server: ServerState, tmp_path: Path
) -> None:
    supervisor = supervisor_for(server, play(tmp_path, **success()))

    with pytest.raises(AgentNotFoundError):
        await supervisor.start("hello", "nobody")

    assert await all_runs(server) == []


async def test_a_run_started_for_a_wake_records_the_wake(
    server: ServerState, tmp_path: Path
) -> None:
    supervisor = supervisor_for(server, play(tmp_path, **success()))
    wake = await seed_wake(server, "scribe", "wake-1", FakeClock().now())

    run = await supervisor.start("hello", "scribe", wake_id=wake.id)

    assert run.wake_id == "wake-1"


async def test_the_spec_names_the_home_the_owner_and_the_workspace_auth_mode(
    server: ServerState, tmp_path: Path
) -> None:
    scenario = {**success(), "echo_spec": True}
    run = await supervisor_for(server, play(tmp_path, **scenario)).start(
        "hello", "scribe"
    )

    spec = transcript_lines(server.home, run)[0]["data"]["spec"]
    assert spec["home_root"] == str(server.home.root)
    assert spec["owner_home"] == str(Path.home())
    assert spec["auth_mode"] in {"api_key", "plan"}


async def test_the_spec_carries_the_start_time_and_the_workspace_timezone(
    home: Path, tmp_path: Path
) -> None:
    state = await seed_server(home, timezone="America/New_York")
    clock = FakeClock(datetime(2026, 12, 19, 16, 55, tzinfo=UTC))
    scenario = {**success(), "echo_spec": True}
    try:
        run = await supervisor_for(
            state, play(tmp_path, **scenario), clock=clock
        ).start("hello", "scribe")
        spec = transcript_lines(state.home, run)[0]["data"]["spec"]
    finally:
        await state.close()

    assert spec["started_at"] == "2026-12-19T16:55:00Z"
    assert spec["timezone"] == "America/New_York"
