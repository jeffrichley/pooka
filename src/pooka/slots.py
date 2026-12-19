"""Clock slots: the instants a cron Schedule fires, read in the Workspace timezone.

A slot is an instant (UTC) plus the wall-clock time it was read as. The wall clock is what
makes a daily Schedule fire once on the night the clocks fall back, when croniter would
otherwise produce the same local time twice.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from croniter import croniter


@dataclass(frozen=True)
class Slot:
    """One slot of a Schedule."""

    utc: datetime
    """The instant, aware, in UTC."""
    local: datetime
    """The wall-clock time in the Workspace timezone, naive."""


@dataclass(frozen=True)
class Due:
    """The latest slot that has come due, and whether it only repeats the last one."""

    slot: Slot
    repeat: bool
    """The wall-clock time equals the last slot's: the clocks fell back. Don't fire."""


def slot_at(instant: datetime, timezone: ZoneInfo) -> Slot:
    """Name the slot an instant falls on.

    Args:
        instant: An aware time.
        timezone: The Workspace timezone.

    Returns:
        The instant in UTC with its wall-clock reading.
    """
    return Slot(
        utc=instant.astimezone(UTC),
        local=instant.astimezone(timezone).replace(tzinfo=None),
    )


def due_cron(
    expression: str, now: datetime, timezone: ZoneInfo, after: Slot | None
) -> Due | None:
    """Find the latest cron slot at or before `now` that is later than `after`.

    Every missed slot collapses into the latest one: the walk is never over each.

    Args:
        expression: A five-field cron expression, read in `timezone`.
        now: The current time, aware.
        timezone: The Workspace timezone.
        after: The last slot already handled, or `None` for none.

    Returns:
        The due slot, or `None` if no slot has passed since `after`.
    """
    # Slots fall on whole minutes, so a slot at or before `now` is one at or before its
    # whole second; walking back from the next second finds it.
    # The second is added in UTC: local arithmetic drops the fold on a repeated hour.
    next_second = now.astimezone(UTC).replace(microsecond=0) + timedelta(seconds=1)
    here = next_second.astimezone(timezone)
    latest = slot_at(croniter(expression, here).get_prev(datetime), timezone)
    if after is not None and latest.utc <= after.utc:
        return None
    return Due(slot=latest, repeat=after is not None and latest.local == after.local)
