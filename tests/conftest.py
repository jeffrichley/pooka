"""Suite-wide fixtures: the environment pinned once, a fresh home per test, the CLI."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner


@pytest.fixture(autouse=True)
def _pinned_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("COLUMNS", "120")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("CI", raising=False)
    # No test reads or writes the real home, or an install the shell points at.
    monkeypatch.delenv("POOKA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "user-home"))
    yield


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A fresh, not yet created, Pooka home for this test."""
    return tmp_path / "pooka-home"


@pytest.fixture
def cli() -> CliRunner:
    return CliRunner()
