"""The clock, injected everywhere time matters.

Reading the system clock is banned in `src/` by ruff (`TID251`). `SystemClock` is the
one wiring point; everything else takes a `Clock` as a parameter, and tests pass a
fake that they move by hand.
"""

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    """Something that can say what time it is."""

    def now(self) -> datetime:
        """Return the current time as an aware UTC datetime."""
        ...


def optional_time(value: str | None) -> datetime | None:
    """Read a stored ISO 8601 time that may be absent.

    Args:
        value: The stored text, or `None`.

    Returns:
        The time, or `None` when nothing was stored.
    """
    return None if value is None else datetime.fromisoformat(value)


class SystemClock:
    """The real clock. Built once, where the program is wired together."""

    def now(self) -> datetime:
        """Return the current time as an aware UTC datetime."""
        # The one place that reads the system clock: every other module is handed a Clock.
        return datetime.now(UTC)  # noqa: TID251 (the one place that reads the system clock)
