"""The worker: a RunSpec on stdin, events on stdout, an exit code for the outcome."""

import asyncio
import io
import json
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from helpers import FakeClock
from helpers_worker import make_spec
from pooka.agent_runtime import (
    Compacted,
    Finished,
    RuntimeEvent,
    RuntimeUnavailableError,
    Started,
    Transcript,
)
from pooka.run_contract import PLAIN_PATH, WORKER_COMMAND, ExitCode, Usage
from pooka.worker import DEFAULT_RATE_LIMIT_BACKOFF, serve

pytestmark = pytest.mark.anyio


class ScriptedRuntime:
    """An AgentRuntime that plays events, then optionally blocks or raises."""

    def __init__(
        self,
        events: list[RuntimeEvent],
        *,
        raises: BaseException | None = None,
        hang: bool = False,
    ) -> None:
        self.events = events
        self.raises = raises
        self.hang = hang
        self.interrupted = asyncio.Event()
        self.prompts: list[str] = []

    async def run(self, spec: Any, prompt: str) -> AsyncIterator[RuntimeEvent]:
        self.prompts.append(prompt)
        for event in self.events:
            yield event
        if self.raises:
            raise self.raises
        if self.hang:
            await self.interrupted.wait()
            yield Finished(outcome="failed", error="stopped")

    async def interrupt(self) -> None:
        self.interrupted.set()


async def drive(
    runtime: ScriptedRuntime,
    tmp_path: Path,
    *,
    clock: FakeClock | None = None,
    stdin: str | None = None,
    interrupted: asyncio.Event | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    text = stdin if stdin is not None else make_spec(tmp_path).model_dump_json()
    out = io.StringIO()
    code = await serve(
        text,
        out,
        runtime=runtime,
        clock=clock or FakeClock(),
        interrupted=interrupted or asyncio.Event(),
    )
    return code, [json.loads(line) for line in out.getvalue().splitlines()]


def finished(**fields: Any) -> Finished:
    return Finished(**{"outcome": "succeeded", **fields})


async def test_a_good_run_says_started_then_each_message_then_its_result(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime(
        [
            Started(session_id="sess-1"),
            Transcript("assistant", {"text": "hi"}),
            Transcript("user", {"text": "ok"}),
            finished(
                turns=3,
                cost_usd=0.5,
                session_id="sess-1",
                usage=Usage(input_tokens=10, output_tokens=2),
            ),
        ]
    )

    code, events = await drive(runtime, tmp_path)

    assert code == ExitCode.SUCCEEDED
    assert [e["type"] for e in events] == ["started", "message", "message", "result"]
    assert events[0]["session_id"] == "sess-1"
    assert events[1]["role"] == "assistant"
    assert events[-1]["outcome"] == "succeeded"
    assert (events[-1]["turns"], events[-1]["cost_usd"]) == (3, 0.5)
    assert events[-1]["usage"]["input_tokens"] == 10


async def test_the_session_id_and_the_compaction_count_reach_the_result(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime(
        [
            Started(session_id="sess-4"),
            Compacted(),
            Compacted(),
            finished(session_id="sess-4"),
        ]
    )

    _, events = await drive(runtime, tmp_path)

    assert events[-1]["session_id"] == "sess-4"
    assert events[-1]["compactions"] == 2


async def test_the_result_names_the_model(tmp_path: Path) -> None:
    _, events = await drive(ScriptedRuntime([finished()]), tmp_path)

    assert events[-1]["model"] == "claude-haiku-5-5"


async def test_started_comes_first_even_when_the_runtime_is_quiet(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime([Transcript("system", {}), finished()])

    _, events = await drive(runtime, tmp_path)

    assert events[0]["type"] == "started"


async def test_each_outcome_has_its_own_exit_code(tmp_path: Path) -> None:
    expected = {
        "succeeded": ExitCode.SUCCEEDED,
        "failed": ExitCode.FAILED,
        "capped": ExitCode.CAPPED,
        "rate-limited": ExitCode.RATE_LIMITED,
    }
    for outcome, exit_code in expected.items():
        code, events = await drive(
            ScriptedRuntime([finished(outcome=outcome)]), tmp_path
        )

        assert code == exit_code
        assert events[-1]["outcome"] == outcome


async def test_a_rate_limit_exits_with_its_code_and_the_reset_time(
    tmp_path: Path,
) -> None:
    reset = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    runtime = ScriptedRuntime([finished(outcome="rate-limited", reset_at=reset)])

    code, events = await drive(runtime, tmp_path)

    assert code == ExitCode.RATE_LIMITED
    assert datetime.fromisoformat(events[-1]["reset_at"]) == reset


async def test_a_rate_limit_with_no_reset_time_backs_off_by_default(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    runtime = ScriptedRuntime([finished(outcome="rate-limited")])

    _, events = await drive(runtime, tmp_path, clock=clock)

    reset = datetime.fromisoformat(events[-1]["reset_at"])
    assert reset == clock.now() + DEFAULT_RATE_LIMIT_BACKOFF
    assert DEFAULT_RATE_LIMIT_BACKOFF > timedelta(0)
    assert events[-1]["error"]


async def test_an_interrupt_ends_the_run_capped_with_what_it_has(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime([Started(session_id="sess-5")], hang=True)
    interrupted = asyncio.Event()
    interrupted.set()

    code, events = await drive(runtime, tmp_path, interrupted=interrupted)

    assert code == ExitCode.CAPPED
    assert events[-1]["outcome"] == "capped"
    assert events[-1]["session_id"] == "sess-5"
    assert runtime.interrupted.is_set()


async def test_a_crash_in_the_runtime_is_a_failure_with_its_result_event(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime([], raises=RuntimeError("boom"))

    code, events = await drive(runtime, tmp_path)

    assert code == ExitCode.FAILED
    assert events[-1]["type"] == "result"
    assert events[-1]["outcome"] == "failed"
    assert "boom" in events[-1]["error"]


async def test_a_missing_runtime_is_a_refusal(tmp_path: Path) -> None:
    runtime = ScriptedRuntime([], raises=RuntimeUnavailableError("no cli"))

    code, events = await drive(runtime, tmp_path)

    assert code == ExitCode.REFUSED
    assert events[-1]["outcome"] == "refused"


async def test_a_spec_that_is_not_a_spec_is_refused(tmp_path: Path) -> None:
    runtime = ScriptedRuntime([finished()])

    code, events = await drive(runtime, tmp_path, stdin="{not json")

    assert code == ExitCode.REFUSED
    assert [e["type"] for e in events] == ["started", "result"]
    assert events[-1]["outcome"] == "refused"
    assert runtime.prompts == []


async def test_the_stream_ending_without_a_result_is_a_failure(tmp_path: Path) -> None:
    code, events = await drive(ScriptedRuntime([Started(session_id="s")]), tmp_path)

    assert code == ExitCode.FAILED
    assert events[-1]["type"] == "result"


def test_the_default_worker_command_resolves_under_the_minimal_environment() -> None:
    done = subprocess.run(
        list(WORKER_COMMAND),
        input="nonsense",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"PATH": PLAIN_PATH},
    )

    assert done.returncode == ExitCode.REFUSED


def test_the_worker_process_refuses_a_bad_spec_without_a_model() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "pooka.worker"],
        input="nonsense",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert done.returncode == ExitCode.REFUSED
    last = json.loads(done.stdout.splitlines()[-1])
    assert (last["type"], last["outcome"]) == ("result", "refused")


async def test_a_spec_with_its_own_prompt_wakes_the_agent_with_it(
    tmp_path: Path,
) -> None:
    runtime = ScriptedRuntime([finished()])
    spec = make_spec(tmp_path).model_copy(update={"prompt": "Reply with ok."})

    await drive(runtime, tmp_path, stdin=spec.model_dump_json())

    assert runtime.prompts == ["Reply with ok."]
