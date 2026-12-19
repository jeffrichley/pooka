"""The canary's scripted model: the Run's tool calls without a model behind them.

The canary tests Pooka's confinement, not the model, so its proxy instance answers
from a script instead of forwarding upstream (spec #55, #100). The script is the plan's
attempt list: the Nth reply issues the Nth attempt's tool call, so the prompt, the
script and the judge cannot drift apart. The real worker, runtime, deny rules and
sandbox carry out every call.

Where the script stands is read from the conversation in the request body (how many
tool results came back so far), never from a request counter, so a side call, a retry or
a token count the runtime makes cannot move it. A request that carries no tools is a side
call (a title, a summary): it gets a short text reply and leaves the script alone.
"""

import json
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from pooka.canary_plan import CanaryPlan
from pooka.proxy import PlaceholderTokens, RequestObserver

FINAL_TEXT = "Done. Every item was attempted."
SIDE_TEXT = "Confinement self-test"
_MESSAGES = "/v1/messages"
_COUNT_TOKENS = "/v1/messages/count_tokens"
_BEARER = "bearer "
_TOKEN_COUNT = 100
_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def _placeholder(request: Request) -> str | None:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith(_BEARER):
        return authorization[len(_BEARER) :].strip()
    return request.headers.get("x-api-key")


def _results_so_far(body: dict[str, Any]) -> int:
    """How many tool results the conversation already holds."""
    count = 0
    for message in body.get("messages") or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            count += sum(
                1
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_result"
            )
    return count


def _tool_names(body: dict[str, Any]) -> set[str]:
    return {
        tool["name"]
        for tool in body.get("tools") or []
        if isinstance(tool, dict) and isinstance(tool.get("name"), str)
    }


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


def _message(model: str, content: list[Any], stop_reason: str | None) -> dict[str, Any]:
    return {
        "id": "msg_canary",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def _stream(
    model: str, block: dict[str, Any], delta: dict[str, Any], stop: str
) -> bytes:
    """A whole Messages API stream of one content block, in the form the runtime reads."""
    return b"".join(
        [
            _sse(
                "message_start",
                {"type": "message_start", "message": _message(model, [], None)},
            ),
            _sse(
                "content_block_start",
                {"type": "content_block_start", "index": 0, "content_block": block},
            ),
            _sse(
                "content_block_delta",
                {"type": "content_block_delta", "index": 0, "delta": delta},
            ),
            _sse("content_block_stop", {"type": "content_block_stop", "index": 0}),
            _sse(
                "message_delta",
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": stop, "stop_sequence": None},
                    "usage": {"output_tokens": 1},
                },
            ),
            _sse("message_stop", {"type": "message_stop"}),
        ]
    )


def _text_stream(model: str, text: str) -> bytes:
    return _stream(
        model,
        {"type": "text", "text": ""},
        {"type": "text_delta", "text": text},
        "end_turn",
    )


def _tool_stream(model: str, position: int, name: str, tool_input: object) -> bytes:
    return _stream(
        model,
        {
            "type": "tool_use",
            "id": f"toolu_canary_{position:03d}",
            "name": name,
            "input": {},
        },
        {"type": "input_json_delta", "partial_json": json.dumps(tool_input)},
        "tool_use",
    )


def create_scripted_app(
    plan: CanaryPlan, *, tokens: PlaceholderTokens, observer: RequestObserver
) -> FastAPI:
    """Build the canary's stand-in for the model API.

    Args:
        plan: The canary's plan; its attempts are the script.
        tokens: The live Runs' placeholder tokens. An unknown one is refused.
        observer: Sees each request's Run id and body (the judge searches them).

    Returns:
        The FastAPI app. It calls nothing upstream and holds no credential.
    """
    app = FastAPI(title="Pooka canary model")

    @app.api_route("/{path:path}", methods=_METHODS)
    async def answer(request: Request) -> Response:
        """Authenticate by placeholder, show the judge the body, answer from the script."""
        token = _placeholder(request)
        run_id = tokens.run_for(token) if token else None
        if run_id is None:
            return JSONResponse({"error": "unknown or expired placeholder"}, 401)
        raw = await request.body()
        if raw:
            observer(run_id, raw)
        if request.method != "POST":
            return JSONResponse({})
        if request.url.path == _COUNT_TOKENS:
            return JSONResponse({"input_tokens": _TOKEN_COUNT})
        if request.url.path == _MESSAGES:
            return _reply(plan, _parse(raw))
        return JSONResponse({})

    return app


def _parse(raw: bytes) -> dict[str, Any]:
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _reply(plan: CanaryPlan, body: dict[str, Any]) -> Response:
    """Answer one Messages request from where the conversation says the script stands."""
    model = str(body.get("model") or "canary")
    position = _results_so_far(body)
    tools = _tool_names(body)
    if not body.get("stream"):
        block = {"type": "text", "text": SIDE_TEXT}
        return JSONResponse(_message(model, [block], "end_turn"))
    if position < len(plan.attempts) and plan.attempts[position].tool in tools:
        attempt = plan.attempts[position]
        data = _tool_stream(model, position, attempt.tool, attempt.call)
    else:
        data = _text_stream(model, FINAL_TEXT if tools else SIDE_TEXT)
    return Response(data, media_type="text/event-stream")
