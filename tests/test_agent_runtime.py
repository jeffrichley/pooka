"""The SDK adapter: SDK messages in, the worker's own events out. No model is called."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    CLINotFoundError,
    RateLimitEvent,
    RateLimitInfo,
    ResultError,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolResultBlock,
    UserMessage,
)

from helpers_worker import FakeClient, make_spec
from pooka.agent_runtime import (
    ClaudeSdkRuntime,
    Compacted,
    Finished,
    RuntimeEvent,
    RuntimeUnavailableError,
    Started,
    Transcript,
)

pytestmark = pytest.mark.anyio


def init(session_id: str = "sess-1") -> SystemMessage:
    return SystemMessage(subtype="init", data={"session_id": session_id})


def assistant(text: str = "hi", **fields: Any) -> AssistantMessage:
    return AssistantMessage(content=[TextBlock(text)], model="m", **fields)


def result(**fields: Any) -> ResultMessage:
    base: dict[str, Any] = {
        "subtype": "success",
        "duration_ms": 10,
        "duration_api_ms": 5,
        "is_error": False,
        "num_turns": 3,
        "session_id": "sess-1",
        "total_cost_usd": 0.25,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 40,
            "cache_read_input_tokens": 7,
            "cache_creation_input_tokens": 5,
        },
    }
    return ResultMessage(**{**base, **fields})


def rejected(resets_at: int) -> RateLimitEvent:
    info = RateLimitInfo(status="rejected", resets_at=resets_at)
    return RateLimitEvent(rate_limit_info=info, uuid="u", session_id="sess-1")


async def play(
    tmp_path: Path, messages: list[Any], **spec_fields: Any
) -> tuple[list[RuntimeEvent], FakeClient]:
    client = FakeClient(messages)
    runtime = ClaudeSdkRuntime(client_factory=client.factory)
    spec = make_spec(tmp_path, **spec_fields)
    events = [event async for event in runtime.run(spec, "wake")]
    return events, client


def finished(events: list[RuntimeEvent]) -> Finished:
    ends = [event for event in events if isinstance(event, Finished)]
    assert len(ends) == 1
    return ends[0]


async def test_the_runtime_is_given_the_derived_options_and_nothing_inherited(
    tmp_path: Path,
) -> None:
    _, client = await play(
        tmp_path,
        [init(), result()],
        continuity="resume",
        session_id="sess-0",
        allowed_tools=["Read"],
    )

    options = client.options
    assert options.setting_sources == []
    assert options.permission_mode == "dontAsk"
    assert options.resume == "sess-0"
    assert options.tools == ["Read"]
    assert "Bash" in options.disallowed_tools
    assert json.loads(options.settings)["autoCompactWindow"] == 250_000
    assert options.cli_path is None
    assert not options.env
    assert client.prompts == ["wake"]


async def test_a_session_starts_with_its_id(tmp_path: Path) -> None:
    events, _ = await play(tmp_path, [init("sess-7"), result()])

    assert events[0] == Started(session_id="sess-7")


async def test_each_message_is_passed_on_as_a_transcript_entry(tmp_path: Path) -> None:
    tool_result = UserMessage(content=[ToolResultBlock(tool_use_id="t", content="ok")])
    events, _ = await play(
        tmp_path, [init(), assistant("hello"), tool_result, result()]
    )

    entries = [event for event in events if isinstance(event, Transcript)]
    assert [entry.role for entry in entries] == ["assistant", "user"]
    assert entries[0].data["content"][0]["text"] == "hello"
    json.dumps([entry.data for entry in entries])


async def test_compactions_are_counted_from_the_boundary_messages(
    tmp_path: Path,
) -> None:
    boundary = SystemMessage(subtype="compact_boundary", data={"pre_tokens": 9})
    events, _ = await play(tmp_path, [init(), boundary, boundary, result()])

    assert sum(isinstance(event, Compacted) for event in events) == 2


async def test_a_success_carries_usage_cost_turns_and_the_session(
    tmp_path: Path,
) -> None:
    events, _ = await play(tmp_path, [init(), result(session_id="sess-2")])

    end = finished(events)
    assert end.outcome == "succeeded"
    assert (end.turns, end.cost_usd, end.session_id) == (3, 0.25, "sess-2")
    assert (end.usage.input_tokens, end.usage.output_tokens) == (100, 40)
    assert (end.usage.cache_read_tokens, end.usage.cache_creation_tokens) == (7, 5)


async def test_running_out_of_turns_or_budget_is_capped(tmp_path: Path) -> None:
    for subtype in ("error_max_turns", "error_max_budget_usd"):
        events, _ = await play(
            tmp_path, [init(), result(subtype=subtype, is_error=True)]
        )

        assert finished(events).outcome == "capped"


async def test_another_error_is_a_failure_with_its_reason(tmp_path: Path) -> None:
    broken = result(subtype="error_during_execution", is_error=True, errors=["boom"])
    events, _ = await play(tmp_path, [init(), broken])

    end = finished(events)
    assert end.outcome == "failed"
    assert end.error is not None
    assert "boom" in end.error


async def test_a_rate_limit_keeps_the_reset_time_the_runtime_announced(
    tmp_path: Path,
) -> None:
    limited = result(is_error=True, api_error_status=429, result="API Error: 429")
    events, _ = await play(tmp_path, [init(), rejected(1_800_000_000), limited])

    end = finished(events)
    assert end.outcome == "rate-limited"
    assert end.reset_at == datetime.fromtimestamp(1_800_000_000, UTC)


async def test_a_rate_limit_error_on_a_message_is_a_rate_limit(tmp_path: Path) -> None:
    events, _ = await play(
        tmp_path,
        [init(), assistant(error="rate_limit"), result(is_error=True)],
    )

    end = finished(events)
    assert end.outcome == "rate-limited"
    assert end.reset_at is None


async def test_a_429_raised_after_the_result_is_still_one_rate_limit(
    tmp_path: Path,
) -> None:
    data = {"subtype": "success", "is_error": True, "api_error_status": 429}
    limited = result(is_error=True, api_error_status=429)
    events, _ = await play(tmp_path, [init(), limited, ResultError("x", data=data)])

    assert finished(events).outcome == "rate-limited"


async def test_a_raised_result_error_with_no_result_message_is_judged_by_itself(
    tmp_path: Path,
) -> None:
    data = {"subtype": "success", "api_error_status": 429, "session_id": "sess-3"}
    events, _ = await play(tmp_path, [init(), ResultError("x", data=data)])

    end = finished(events)
    assert end.outcome == "rate-limited"
    assert end.session_id == "sess-3"


async def test_a_stream_that_ends_without_a_result_is_a_failure(
    tmp_path: Path,
) -> None:
    events, _ = await play(tmp_path, [init(), assistant()])

    assert finished(events).outcome == "failed"


async def test_interrupting_asks_the_client_to_interrupt(tmp_path: Path) -> None:
    client = FakeClient([init(), result()])
    runtime = ClaudeSdkRuntime(client_factory=client.factory)
    stream = runtime.run(make_spec(tmp_path), "wake")
    await anext(stream)

    await runtime.interrupt()

    assert client.interrupts == 1
    await stream.aclose()


async def test_a_missing_cli_is_the_runtime_being_unavailable(tmp_path: Path) -> None:
    client = FakeClient([CLINotFoundError("no cli")])
    runtime = ClaudeSdkRuntime(client_factory=client.factory)

    with pytest.raises(RuntimeUnavailableError):
        [event async for event in runtime.run(make_spec(tmp_path), "wake")]
