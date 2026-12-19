import subprocess
import sys
from datetime import UTC, timedelta
from pathlib import Path

from pooka.clock import SystemClock

REPO = Path(__file__).resolve().parents[1]


def test_system_clock_reads_an_aware_utc_time() -> None:
    now = SystemClock().now()

    assert now.utcoffset() == timedelta(0)
    assert now.tzinfo is UTC


def _ruff_on_source(code: str, path: str) -> subprocess.CompletedProcess[str]:
    """Lint `code` as if it were the file at `path`, under the repo's own config."""
    return subprocess.run(  # noqa: S603 - our own interpreter, fixed arguments
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--config",
            str(REPO / "pyproject.toml"),
            "--select",
            "TID251",
            "--stdin-filename",
            path,
            "-",
        ],
        input=code,
        capture_output=True,
        text=True,
        check=False,
    )


def test_reading_the_clock_in_src_is_a_lint_error() -> None:
    code = "import datetime\n\nstamp = datetime.datetime.now()\n"

    result = _ruff_on_source(code, "src/pooka/anything.py")

    assert result.returncode != 0
    assert "TID251" in result.stdout
