from datetime import UTC, date, datetime

import pytest

from app.services.opening_hours import BAKU, is_late_night, open_status, parse_hours

THURSDAY = date(2026, 12, 17)
WEEK_START = date(2026, 12, 14)  # a Monday


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A time in Baku in the week of 14 December 2026: day 14 is a Monday."""
    return datetime(2026, 12, day, hour, minute, tzinfo=BAKU)


# Taken from the Baku data, with their mistakes.
REAL_FORMATS = [
    "24/7",
    "Mo-Su 08:00-23:00",
    "Mo-Su 12:00-02:00",
    "Mo-Su 12:00-24:00",
    "Mo-Su 11:00-5:00",
    "mo-su 8:00-23:00",
    "08:00-22:00",
    "Mo-Th 12:00-00:00; Fr-Su 12:00-02:00",
    "Mo-Th,Su 09:00-00:00; Fr-Sa 09:00-02:00",
    "Mo-Sa 09:00-14:00, 15:00-19:00",
    "Mo-Sa 08:30-23:00, su 10:00-23:00",
    "Su-Th 16:00-01:00; Fr-Sa 16:00-03:30",
    "Mo-Fr 16:00-24:00; Sa,Su 00:00-02:00,16:00-24:00",
    "Su, Tu-Fr 08:30-00:00; Mo, Sa 09:00-00:00",
    "PH,Mo-Su 08:00-01:00",
    "May-Sep PH,Mo-Su 08:00-18:00",
]
BROKEN_FORMATS = [
    "Mo-Tu 11:00-01:00; We-Th 11:00-02:00; Fr-Sa-11:00-03:00; Su 11:00-02:00",
    "Mo-Su 09:00-09:00, 24:00-00:00",
    "Mo-We 10:00-23:59,\nTh-Su 09:00-23:59",
    "All week 08:30 - 00:00",
    "по будням",
    "\x00",
    "   ",
    '"call us"',
]


@pytest.mark.parametrize("hours", REAL_FORMATS)
def test_real_formats_are_understood(hours: str) -> None:
    assert parse_hours(hours) is not None
    assert open_status(hours, at(17, 12)) in ("open", "closed")


@pytest.mark.parametrize("hours", [*BROKEN_FORMATS, "", None])
def test_missing_or_broken_hours_are_unknown(hours: str | None) -> None:
    assert open_status(hours, at(17, 12)) == "unknown"
    assert is_late_night(hours, WEEK_START) is None


@pytest.mark.parametrize(
    ("hours", "when", "expected"),
    [
        ("Mo-Su 10:00-22:00", at(17, 9, 59), "closed"),
        ("Mo-Su 10:00-22:00", at(17, 10), "open"),
        ("Mo-Su 10:00-22:00", at(17, 21, 59), "open"),
        ("Mo-Su 10:00-22:00", at(17, 22), "closed"),  # the closing minute
        ("Mo-Su 12:00-02:00", at(17, 1, 30), "open"),  # from the evening before
        ("Mo-Su 12:00-02:00", at(17, 2), "closed"),
        ("Th-Sa 21:00-02:00", at(17, 0, 30), "closed"),  # Wednesday night: closed
        ("Th-Sa 21:00-02:00", at(18, 0, 30), "open"),  # Thursday night
        ("Mo-Fr 09:00-18:00; Sa 10:00-14:00", at(19, 15), "closed"),  # Saturday
        ("Mo-Fr 09:00-18:00; Sa 10:00-14:00", at(19, 13), "open"),
        ("Mo-Sa 09:00-21:00", at(20, 12), "closed"),  # Sunday
        ("24/7", at(17, 4), "open"),
        ("May-Sep PH,Mo-Su 08:00-18:00", at(17, 12), "closed"),  # out of season
    ],
)
def test_open_status(hours: str, when: datetime, expected: str) -> None:
    assert open_status(hours, when) == expected


def test_times_in_other_zones_are_converted_to_baku() -> None:
    # Baku is UTC+4: 17:30 UTC is 21:30 there, 18:30 UTC is 22:30.
    assert open_status("Mo-Su 10:00-22:00", datetime(2026, 12, 17, 17, 30, tzinfo=UTC)) == "open"
    assert open_status("Mo-Su 10:00-22:00", datetime(2026, 12, 17, 18, 30, tzinfo=UTC)) == "closed"


def test_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        open_status("24/7", datetime(2026, 12, 17, 12))


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        ("Mo-Su 12:00-02:00", True),
        ("Mo-Su 11:00-5:00", True),
        ("24/7", True),
        ("Th-Sa 21:00-02:00", True),
        ("Mo-Fr 16:00-24:00; Sa,Su 00:00-02:00,16:00-24:00", True),
        ("Mo-Th 12:00-00:00; Fr-Su 12:00-02:00", True),  # only on weekends
        ("Mo-Su 08:00-23:30", False),  # late, but closed before midnight
        ("Mo-Su 08:00-24:00", False),  # closing at midnight is not late night
        ("Mo-Su 08:00-00:00", False),
        ("Mo-Su 06:00-23:00", False),
    ],
)
def test_late_night(hours: str, expected: bool) -> None:
    assert is_late_night(hours, WEEK_START) is expected
