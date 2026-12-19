"""A Run's transcript, readably: each message's role and text, tool calls in brief.

The transcript is the worker's own event lines (`pooka.run_contract`). Only message
text, tool names and a short digest of tool input and results are printed: nothing else
of an event (a spec, say) is ever shown.
"""

import json
from collections.abc import Iterable
from typing import Any

BRIEF_LIMIT = 200
"""The longest a tool call's input or a tool result is shown."""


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


def _block(block: object) -> str | None:
    if isinstance(block, str):
        return block
    if not isinstance(block, dict):
        return None
    if "tool_use_id" in block:
        kind = "tool error" if block.get("is_error") else "tool result"
        return f"{kind}: {_brief(_result_text(block.get('content')))}"
    if "name" in block and "input" in block:
        return f"tool call {block['name']} {_brief(block['input'])}"
    if isinstance(block.get("text"), str):
        return block["text"]
    return None


def _message(role: str, data: dict[str, Any]) -> list[str]:
    content = data.get("content", data.get("text"))
    blocks = content if isinstance(content, list) else [content]
    shown = [text for text in map(_block, blocks) if text]
    return [f"{role}: {text}" for text in shown]


def render_transcript(lines: Iterable[str]) -> list[str]:
    """Turn a transcript's event lines into readable lines.

    Args:
        lines: The transcript's JSON lines. A line that is not an event is skipped.

    Returns:
        One line per message part (role, then text, tool call or tool result), then the
        outcome of the Run when the transcript has its result.
    """
    shown: list[str] = []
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
            shown.append(f"result: {event.get('outcome', '?')}")
    return shown
