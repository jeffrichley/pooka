"""Builders and doubles for the worker's tests."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from pooka.run_contract import RunSpec
from pooka.shape import Caps


def make_spec(tmp_path: Path, **overrides: Any) -> RunSpec:
    """A RunSpec for the team `hello` in a home under `tmp_path`."""
    home = tmp_path / "pooka"
    fields: dict[str, Any] = {
        "run_id": "run-1",
        "team": "hello",
        "agent": "scribe",
        "instructions": "Append a line to notes.md.",
        "model": "claude-haiku-5-5",
        "cwd": str(home / "teams" / "hello"),
        "runtime_dir": str(home / "runtime" / "hello" / "scribe"),
        "home_root": str(home),
        "owner_home": str(tmp_path / "owner"),
        "auth_mode": "plan",
        "allowed_tools": ["Read", "Write", "Edit", "Glob", "Grep"],
        "network_allowlist": [],
        "continuity": "fresh",
        "session_id": None,
        "caps": Caps(),
        "compaction_window": 250_000,
        "proxy_url": "http://127.0.0.1:1",
        "proxy_token": "placeholder",
    }
    fields.update(overrides)
    return RunSpec(**fields)


class FakeClient:
    """A stand-in for the SDK's client: plays a fixed list of messages, never a model.

    A message that is an exception is raised at that point in the stream.
    """

    def __init__(self, messages: list[Any], *, interrupted: Any = None) -> None:
        self.messages = messages
        self.prompts: list[str] = []
        self.interrupts = 0
        self.options: Any = None

    def factory(self, options: Any) -> "FakeClient":
        self.options = options
        return self

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def query(self, prompt: str) -> None:
        self.prompts.append(prompt)

    async def interrupt(self) -> None:
        self.interrupts += 1

    async def receive_response(self) -> AsyncIterator[Any]:
        for message in self.messages:
            if isinstance(message, BaseException):
                raise message
            yield message
