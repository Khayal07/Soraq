"""Open, closed or unknown, from the OSM `opening_hours` tag.

Unknown hours are never treated as closed: a missing or unparseable tag gives "unknown".
"""

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from opening_hours import OpeningHours, State

BAKU = ZoneInfo("Asia/Baku")
OpenStatus = Literal["open", "closed", "unknown"]

_STATUS: dict[State, OpenStatus] = {
    State.OPEN: "open",
    State.CLOSED: "closed",
    State.UNKNOWN: "unknown",
}
# "Late night" means open after midnight, at some time before this hour.
_NIGHT_ENDS = time(5)


@lru_cache(maxsize=4096)
def parse_hours(hours: str) -> OpeningHours | None:
    """None if the text doesn't follow the OSM syntax or says nothing about the hours.

    No country is given: the library has no public holidays for Azerbaijan, so "PH" never applies.
    """
    text = hours.strip()
    # The library reads a blank text or a lone comment such as "call us" as open all the time.
    if not text or (len(text) > 1 and text.startswith('"') and text.endswith('"')):
        return None
    try:
        return OpeningHours(hours, timezone=BAKU)
    except Exception:  # any text from OSM can fail, in any way
        return None


def open_status(hours: str | None, at: datetime) -> OpenStatus:
    if at.tzinfo is None:
        raise ValueError("at needs a time zone")
    parsed = parse_hours(hours) if hours else None
    if parsed is None:
        return "unknown"
    state, _comment = parsed.state(at.astimezone(BAKU))
    return _STATUS[state]


def is_late_night(hours: str | None, week_start: date) -> bool | None:
    """Open between 00:00 and 05:00 on at least one of the 7 days from `week_start`.

    Closing at midnight is not late night. None if the hours are missing or unparseable, or if
    they don't say whether the place is open at night.
    """
    parsed = parse_hours(hours) if hours else None
    if parsed is None:
        return None
    first_night = datetime.combine(week_start, time(0), BAKU)
    unknown = False
    for day in range(7):
        night = first_night + timedelta(days=day)
        night_ends = datetime.combine(night.date(), _NIGHT_ENDS, BAKU)
        for _start, _end, state, _comment in parsed.intervals(night, night_ends):
            if state == State.OPEN:
                return True
            unknown = unknown or state == State.UNKNOWN
    return None if unknown else False
