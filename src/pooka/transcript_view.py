"""A Run's transcript, readably: each message's role and text, tool calls in brief.

The transcript is the worker's own event lines (`pooka.run_contract`). Only message
text, tool names and a short digest of tool input and results are shown: nothing else
of an event (a spec, say) is ever shown. One set of briefing rules makes both views of
it: `render_transcript`'s lines for the CLI, and `transcript_events`' structured events
for the web API.
"""

import json
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

BRIEF_LIMIT = 200
"""The longest a tool call's input or a tool result is shown."""


class TranscriptEvent(BaseModel):
    """One thing that happened in a Run, as the web API hands it out."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["message", "tool_call", "tool_result", "result"]
    """A message's text; a tool call with its result when the transcript has it; a
    tool result with no call before it; or the Run's outcome."""
    role: str | None = None
    text: str | None = None
    """A message's text, or for `result` the outcome."""
    tool: str | None = None
    input: str | None = None
    """A tool call's input, briefed."""
    result: str | None = None
    """A tool call's result, briefed. `None` while the transcript has none."""
    is_error: bool = False
    """The tool result is an error."""


class _Part(BaseModel):
    """One shown part of an event, before it is worded for a reader."""

    kind: Literal["message", "tool_call", "tool_result", "result"]
    role: str | None = None
    text: str | None = None
    tool: str | None = None
    input: str | None = None
    result: str | None = None
    is_error: bool = False
    call_id: str | None = None
    """Pairs a tool result with its call. Never shown."""


def _brief(value: object) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    flat = " ".join(text.split())
    return flat if len(flat) <= BRIEF_LIMIT else flat[: BRIEF_LIMIT - 1] + "…"


def _result_text(content: object) -> str:
    if isinstance(content, list):
        return " ".join(
            str(part["text"])
            for part in content
            if isinstance(part, dict) and "text" in part
        )
    return str(content)


def _call_id(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _part(role: str, block: object) -> _Part | None:
    if isinstance(block, str):
        return _Part(kind="message", role=role, text=block)
    if not isinstance(block, dict):
        return None
    if "tool_use_id" in block:
        return _Part(
            kind="tool_result",
            role=role,
            result=_brief(_result_text(block.get("content"))),
            is_error=bool(block.get("is_error")),
            call_id=_call_id(block["tool_use_id"]),
        )
    if "name" in block and "input" in block:
        return _Part(
            kind="tool_call",
            role=role,
            tool=str(block["name"]),
            input=_brief(block["input"]),
            call_id=_call_id(block.get("id")),
        )
    text = block.get("text")
    return (
        _Part(kind="message", role=role, text=text) if isinstance(text, str) else None
    )


def _message(role: str, data: dict[str, Any]) -> list[_Part]:
    content = data.get("content", data.get("text"))
    blocks = content if isinstance(content, list) else [content]
    parts = (_part(role, block) for block in blocks)
    return [part for part in parts if part is not None and part.text != ""]


def _parts(lines: Iterable[str]) -> list[_Part]:
    shown: list[_Part] = []
    for raw in lines:
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "message" and isinstance(event.get("data"), dict):
            shown.extend(_message(str(event.get("role", "?")), event["data"]))
        elif event.get("type") == "result":
            shown.append(_Part(kind="result", text=str(event.get("outcome", "?"))))
    return shown


def _line(part: _Part) -> str:
    match part.kind:
        case "message":
            return f"{part.role}: {part.text}"
        case "tool_call":
            return f"{part.role}: tool call {part.tool} {part.input}"
        case "tool_result":
            kind = "tool error" if part.is_error else "tool result"
            return f"{part.role}: {kind}: {part.result}"
        case "result":
            return f"result: {part.text}"


def render_transcript(lines: Iterable[str]) -> list[str]:
    """Turn a transcript's event lines into readable lines.

    Args:
        lines: The transcript's JSON lines. A line that is not an event is skipped.

    Returns:
        One line per message part (role, then text, tool call or tool result), then the
        outcome of the Run when the transcript has its result.
    """
    return [_line(part) for part in _parts(lines)]


def transcript_events(lines: Iterable[str]) -> list[TranscriptEvent]:
    """Turn a transcript's event lines into structured events, briefed the same way.

    Shows exactly what `render_transcript` shows, as fields. A tool result follows its
    call by the call's id, so a call carries its own result.

    Args:
        lines: The transcript's JSON lines. A line that is not an event is skipped.

    Returns:
        The events in order: messages, tool calls with their results, a tool result
        whose call is not in the transcript, then the Run's outcome when it has one.
    """
    parts = _parts(lines)
    calls = {
        part.call_id: index
        for index, part in enumerate(parts)
        if part.kind == "tool_call" and part.call_id is not None
    }
    paired: dict[int, _Part] = {}
    for part in parts:
        if part.kind == "tool_result" and part.call_id in calls:
            paired[calls[part.call_id]] = part
    answered = {id(result) for result in paired.values()}
    events: list[TranscriptEvent] = []
    for index, part in enumerate(parts):
        if id(part) in answered:
            continue
        found = paired.get(index)
        events.append(
            TranscriptEvent(
                kind=part.kind,
                role=part.role,
                text=part.text,
                tool=part.tool,
                input=part.input,
                result=part.result if found is None else found.result,
                is_error=part.is_error if found is None else found.is_error,
            )
        )
    return events
