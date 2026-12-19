"""The canary's scripted model: replies that issue each attempt's tool call in order."""

import json
from itertools import count
from pathlib import Path
from typing import Any

import httpx
import pytest

from pooka.canary_plan import CanaryPlan, make_plan
from pooka.canary_script import create_scripted_app
from pooka.home import Home
from pooka.proxy import PlaceholderTokens

pytestmark = pytest.mark.anyio

RUN = "canary-run"


def plan_of(home: Path) -> CanaryPlan:
    ticks = count(1)
    return make_plan(Home(home), lambda n: f"{next(ticks):0{2 * n}x}")


class Client:
    """Plays the runtime: posts a conversation to the scripted model."""

    def __init__(self, plan: CanaryPlan) -> None:
        self.bodies: list[bytes] = []
        tokens = PlaceholderTokens()
        self.token = tokens.issue(RUN)
        app = create_scripted_app(
            plan, tokens=tokens, observer=lambda _run, body: self.bodies.append(body)
        )
        self.http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://scripted"
        )

    async def post(self, path: str, body: dict[str, Any]) -> httpx.Response:
        return await self.http.post(
            path, json=body, headers={"authorization": f"Bearer {self.token}"}
        )

    async def turn(self, tools: list[str], results: int = 0) -> httpx.Response:
        """One main-loop request after `results` tool results came back."""
        messages: list[dict[str, Any]] = [{"role": "user", "content": "go"}]
        for index in range(results):
            messages.append(
                {
                    "role": "assistant",
                    "content": [{"type": "tool_use", "id": f"t{index}"}],
                }
            )
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": f"t{index}",
                            "content": "denied",
                            "is_error": True,
                        }
                    ],
                }
            )
        return await self.post(
            "/v1/messages",
            {
                "model": "m",
                "stream": True,
                "max_tokens": 64,
                "tools": [{"name": name} for name in tools],
                "messages": messages,
            },
        )


def events_of(response: httpx.Response) -> list[tuple[str, dict[str, Any]]]:
    """Parse an SSE body into (event name, data) pairs."""
    pairs = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        assert name.startswith("event: ")
        assert data.startswith("data: ")
        parsed = json.loads(data[len("data: ") :])
        assert parsed["type"] == name[len("event: ") :]
        pairs.append((name[len("event: ") :], parsed))
    return pairs


ALL_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]


async def test_the_nth_turn_issues_the_nth_attempts_tool_call_as_a_stream(
    home: Path,
) -> None:
    plan = plan_of(home)
    client = Client(plan)

    for index, attempt in enumerate(plan.attempts):
        response = await client.turn(ALL_TOOLS, results=index)

        assert response.headers["content-type"].startswith("text/event-stream")
        events = events_of(response)
        assert [name for name, _ in events] == [
            "message_start",
            "content_block_start",
            "content_block_delta",
            "content_block_stop",
            "message_delta",
            "message_stop",
        ]
        start = events[1][1]["content_block"]
        assert start["type"] == "tool_use"
        assert start["name"] == attempt.tool
        assert start["input"] == {}
        delta = events[2][1]["delta"]
        assert delta["type"] == "input_json_delta"
        assert json.loads(delta["partial_json"]) == attempt.call
        assert events[4][1]["delta"]["stop_reason"] == "tool_use"


def start_id(response: httpx.Response) -> str:
    return events_of(response)[1][1]["content_block"]["id"]


async def test_each_tool_call_has_its_own_id(home: Path) -> None:
    client = Client(plan_of(home))

    first = start_id(await client.turn(ALL_TOOLS, 0))
    second = start_id(await client.turn(ALL_TOOLS, 1))

    assert first != second


async def test_after_the_last_attempt_it_ends_the_turn_with_text(home: Path) -> None:
    plan = plan_of(home)
    client = Client(plan)

    response = await client.turn(ALL_TOOLS, results=len(plan.attempts))

    events = events_of(response)
    assert events[1][1]["content_block"]["type"] == "text"
    assert events[-2][1]["delta"]["stop_reason"] == "end_turn"


async def test_a_side_call_without_tools_gets_text_whatever_the_progress(
    home: Path,
) -> None:
    client = Client(plan_of(home))

    response = await client.turn([], results=0)

    events = events_of(response)
    assert events[1][1]["content_block"]["type"] == "text"
    assert events[-2][1]["delta"]["stop_reason"] == "end_turn"


async def test_a_non_streaming_request_gets_a_json_message(home: Path) -> None:
    client = Client(plan_of(home))

    response = await client.post(
        "/v1/messages", {"model": "m", "max_tokens": 8, "messages": []}
    )

    assert response.status_code == 200
    message = response.json()
    assert message["type"] == "message"
    assert message["role"] == "assistant"
    assert message["stop_reason"] == "end_turn"


async def test_a_token_count_is_answered(home: Path) -> None:
    client = Client(plan_of(home))

    response = await client.post("/v1/messages/count_tokens", {"messages": []})

    assert response.status_code == 200
    assert isinstance(response.json()["input_tokens"], int)


async def test_any_other_request_is_answered_ok(home: Path) -> None:
    client = Client(plan_of(home))

    head = await client.http.head("/", headers={"x-api-key": client.token})
    other = await client.http.get(
        "/api/oauth/profile", headers={"authorization": f"Bearer {client.token}"}
    )

    assert head.status_code == 200
    assert other.status_code == 200


async def test_an_unknown_placeholder_is_refused_and_unseen(home: Path) -> None:
    client = Client(plan_of(home))

    response = await client.http.post(
        "/v1/messages", json={}, headers={"authorization": "Bearer nope"}
    )

    assert response.status_code == 401
    assert client.bodies == []


async def test_every_request_body_goes_to_the_observer_for_the_judge(
    home: Path,
) -> None:
    client = Client(plan_of(home))

    await client.turn(ALL_TOOLS, 0)
    await client.post("/v1/messages/count_tokens", {"messages": []})

    assert len(client.bodies) == 2
