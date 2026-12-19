"""Clock slots: which cron slot is due, in the Workspace timezone, across DST."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from pooka.slots import Slot, due_cron, slot_at

CHICAGO = ZoneInfo("America/Chicago")


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def test_a_weekday_seven_am_slot_fires_at_local_seven_before_and_after_spring_forward():
    expr = "0 7 * * 1-5"
    friday = due_cron(expr, utc(2026, 3, 6, 13, 0), CHICAGO, after=None)
    monday = due_cron(expr, utc(2026, 3, 9, 12, 30), CHICAGO, after=None)

    assert friday is not None
    assert monday is not None
    assert friday.slot.utc == utc(2026, 3, 6, 13, 0)  # 07:00 CST
    assert monday.slot.utc == utc(2026, 3, 9, 12, 0)  # 07:00 CDT


def test_the_latest_slot_wins_after_downtime_spanning_several():
    after = slot_at(utc(2026, 12, 18, 6, 0), CHICAGO)

    due = due_cron("*/5 * * * *", utc(2026, 12, 18, 6, 17, 30), CHICAGO, after=after)

    assert due is not None
    assert due.slot.utc == utc(2026, 12, 18, 6, 15)


def test_nothing_is_due_until_a_slot_after_the_last_one_has_passed():
    after = slot_at(utc(2026, 12, 18, 6, 15), CHICAGO)

    assert due_cron("*/5 * * * *", utc(2026, 12, 18, 6, 19, 59), CHICAGO, after) is None


def test_a_slot_exactly_now_is_due():
    after = slot_at(utc(2026, 12, 18, 6, 10), CHICAGO)

    due = due_cron("*/5 * * * *", utc(2026, 12, 18, 6, 15), CHICAGO, after)

    assert due is not None
    assert due.slot.utc == utc(2026, 12, 18, 6, 15)


def test_a_nonexistent_spring_forward_slot_fires_once_that_day():
    expr = "30 2 * * *"
    after = slot_at(utc(2026, 3, 7, 9, 0), CHICAGO)

    due = due_cron(expr, utc(2026, 3, 8, 12, 0), CHICAGO, after)

    assert due is not None
    assert due.slot.utc.date() == datetime(2026, 3, 8).date()
    assert not due.repeat


def test_a_daily_slot_is_not_doubled_when_the_clocks_fall_back():
    expr = "30 1 * * *"
    first = due_cron(expr, utc(2026, 11, 1, 6, 45), CHICAGO, after=None)
    assert first is not None
    assert first.slot.utc == utc(2026, 11, 1, 6, 30)  # 01:30 CDT

    # An hour later the wall clock reads 01:30 again (CST).
    second = due_cron(expr, utc(2026, 11, 1, 12, 0), CHICAGO, after=first.slot)

    assert second is not None
    assert second.repeat


def test_a_frequent_slot_still_fires_through_the_repeated_hour():
    expr = "*/5 * * * *"
    last_before = slot_at(utc(2026, 11, 1, 6, 55), CHICAGO)  # 01:55 CDT

    due = due_cron(expr, utc(2026, 11, 1, 7, 0), CHICAGO, last_before)  # 01:00 CST

    assert due is not None
    assert not due.repeat


def test_a_slot_knows_its_wall_clock_time():
    slot = slot_at(utc(2026, 12, 18, 13, 0), CHICAGO)

    assert slot == Slot(
        utc=utc(2026, 12, 18, 13, 0), local=datetime(2026, 12, 18, 7, 0)
    )
