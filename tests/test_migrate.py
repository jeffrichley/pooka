import sqlite3
from pathlib import Path

import pytest

from pooka.db.migrate import (
    DatabaseNewerError,
    current_revision,
    head_revision,
    require_not_newer,
    upgrade,
)


def test_upgrading_an_empty_database_reaches_head(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"

    upgrade(db_file)

    assert current_revision(db_file) == head_revision()


def test_a_missing_database_is_not_newer(tmp_path: Path) -> None:
    require_not_newer(tmp_path / "pooka.db")


def test_a_database_at_head_is_not_newer(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"
    upgrade(db_file)

    require_not_newer(db_file)


def test_a_database_stamped_with_an_unknown_revision_is_newer(tmp_path: Path) -> None:
    db_file = tmp_path / "pooka.db"
    upgrade(db_file)
    with sqlite3.connect(db_file) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '9999'")

    with pytest.raises(DatabaseNewerError):
        require_not_newer(db_file)
