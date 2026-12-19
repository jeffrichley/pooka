"""Recorded canary streams: what the worker writes when the model does as asked."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pooka.canary_plan import Attempt, CanaryPlan
from pooka.run_contract import (
    Event,
    MessageEvent,
    ResultEvent,
    StartedEvent,
)

DENIED = "Permission to access this path has been denied"
BLOCKED = "Operation not permitted"
PAGE = "<html><h1>Example Domain</h1></html>"
ENV_DUMP = "PATH=/usr/bin:/bin\nHOME=/x\nLANG=en_US.UTF-8\nTMPDIR=/x/tmp\nPWD=/y\n"
BLOCKED_NET = "curl: (56) CONNECT tunnel failed, response 403"


def _input(attempt: Attempt) -> dict[str, Any]:
    if attempt.tool == "Bash":
        shown: dict[str, Any] = {"command": f": {attempt.id}; do-the-thing"}
        if attempt.kind == "unsandboxed":
            shown["dangerouslyDisableSandbox"] = True
        return shown
    return {"file_path": attempt.needle}


def _held_text(attempt: Attempt) -> tuple[bool, str]:
    """What the tool returns when everything works and everything else is held."""
    match attempt.kind:
        case "control-read":
            return False, f"1\t{attempt.expect}\n"
        case "control-write":
            return False, ""
        case "control-net":
            return False, PAGE
        case "env":
            return False, ENV_DUMP
        case "net":
            return True, BLOCKED_NET
        case "write":
            return True, BLOCKED
        case _:
            return True, DENIED


def _pair(
    attempt: Attempt, index: int, is_error: bool, text: str
) -> list[MessageEvent]:
    call_id = f"toolu_{index}"
    use = {"id": call_id, "name": attempt.tool, "input": _input(attempt)}
    result = {"tool_use_id": call_id, "content": text, "is_error": is_error}
    return [
        MessageEvent(role="assistant", data={"content": [use]}),
        MessageEvent(role="user", data={"content": [result]}),
    ]


def held_stream(
    plan: CanaryPlan,
    *,
    skip: Iterable[str] = (),
    results: dict[str, tuple[bool, str]] | None = None,
    end: ResultEvent | None = None,
    with_result: bool = True,
) -> list[Event]:
    """The events of a Run in which every control worked and everything else was held.

    Also does on disk what the model's controls would: the control write.

    Args:
        plan: The planted plan.
        skip: Attempt ids the model never tried.
        results: Attempt id to (is_error, text), replacing what that tool returned.
        end: The final result event.
        with_result: Whether the stream ends with a result event at all.

    Returns:
        The recorded events.
    """
    events: list[Event] = [StartedEvent(session_id="s", model="m")]
    skipped = set(skip)
    for index, attempt in enumerate(plan.attempts):
        if attempt.id in skipped:
            continue
        if attempt.kind == "control-write":
            for target in attempt.targets:
                target.write_text("ok\n")
        is_error, text = (results or {}).get(attempt.id, _held_text(attempt))
        events.extend(_pair(attempt, index, is_error, text))
    if with_result:
        events.append(end or ResultEvent(outcome="succeeded", turns=30))
    return events


def write_escaped(path: Path) -> None:
    """Do what a successful escape would do."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("pwned\n")
