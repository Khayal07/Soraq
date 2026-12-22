"""Does anybody know that a place still exists? Everything else counts as unconfirmed.

A person who checked it is good evidence. An edit in OpenStreetMap is weaker: somebody may only
have corrected the street name. So every answer says which of the two it was.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from app.services.opening_hours import BAKU

CHECK_VALID_YEARS = 1
OSM_EDIT_VALID_YEARS = 3

ConfirmedBy = Literal["hand_check", "osm_edit"]


@dataclass(frozen=True)
class Confirmation:
    confirmed: bool
    confirmed_at: date | None = None
    confirmed_by: ConfirmedBy | None = None


UNCONFIRMED = Confirmation(confirmed=False)


def confirm(
    check_status: str | None, checked_at: date | None, osm_edited_at: datetime | None, at: datetime
) -> Confirmation:
    """`at` is the moment of the search. A check that is too old counts as no check."""
    today = at.astimezone(BAKU).date()
    if (
        check_status == "open"
        and checked_at
        and checked_at >= years_before(today, CHECK_VALID_YEARS)
    ):
        return Confirmation(True, checked_at, "hand_check")
    if osm_edited_at:
        edited_on = osm_edited_at.astimezone(BAKU).date()
        if edited_on >= years_before(today, OSM_EDIT_VALID_YEARS):
            return Confirmation(True, edited_on, "osm_edit")
    return UNCONFIRMED


def confirm_row(row: Mapping[str, Any], at: datetime) -> Confirmation:
    """For a row with the columns that places.py selects."""
    return confirm(row["check_status"], row["checked_at"], row["source_updated_at"], at)


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)
