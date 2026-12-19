"""Builders and doubles for the worker's tests."""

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
