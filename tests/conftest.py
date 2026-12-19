"""Suite-wide fixtures: the environment pinned once, a fresh home per test, the CLI."""

import shutil
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pooka.db.engine import Database
from pooka.db.migrate import upgrade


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


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A database migrated once per session; each test gets a copy."""
    path = tmp_path_factory.mktemp("template") / "pooka.db"
    upgrade(path)
    return path


@pytest.fixture
async def db(migrated_template: Path, tmp_path: Path) -> AsyncIterator[Database]:
    """A fresh, migrated SQLite file for this test."""
    path = tmp_path / "test.db"
    shutil.copyfile(migrated_template, path)
    database = Database(path)
    yield database
    await database.close()
