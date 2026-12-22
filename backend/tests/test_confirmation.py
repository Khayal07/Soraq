from datetime import UTC, date, datetime

import pytest

from app.services.confirmation import confirm, years_before

AT = datetime(2026, 12, 22, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("status", "checked_at", "edited_on", "expected"),
    [
        (None, None, None, (False, None, None)),
        ("open", date(2026, 12, 1), None, (True, date(2026, 12, 1), "hand_check")),
        ("open", date(2025, 12, 22), None, (True, date(2025, 12, 22), "hand_check")),
        ("open", date(2025, 12, 21), None, (False, None, None)),  # the check is too old
        (None, None, date(2023, 12, 22), (True, date(2023, 12, 22), "osm_edit")),
        (None, None, date(2023, 12, 21), (False, None, None)),
        # A person beats an edit, but an old check doesn't take anything away
        ("open", date(2026, 1, 1), date(2026, 12, 1), (True, date(2026, 1, 1), "hand_check")),
        ("open", date(2024, 1, 1), date(2025, 6, 1), (True, date(2025, 6, 1), "osm_edit")),
    ],
)
def test_who_confirms_a_place(
    status: str | None, checked_at: date | None, edited_on: date | None, expected: tuple[object]
) -> None:
    edited_at = datetime(*edited_on.timetuple()[:3], 12, tzinfo=UTC) if edited_on else None

    result = confirm(status, checked_at, edited_at, AT)

    assert (result.confirmed, result.confirmed_at, result.confirmed_by) == expected


def test_dates_are_those_in_baku() -> None:
    edited_at = datetime(2026, 5, 31, 22, tzinfo=UTC)  # already June in Baku

    assert confirm(None, None, edited_at, AT).confirmed_at == date(2026, 6, 1)


def test_a_leap_day_has_an_anniversary() -> None:
    assert years_before(date(2028, 2, 29), 1) == date(2027, 2, 28)
