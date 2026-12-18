"""Attributes that a place's OSM tags tell, computed at import.

Only known values are kept: a missing tag means unknown, never false.
"""

from collections.abc import Mapping
from datetime import date

from app.services.filters import Attribute
from app.services.opening_hours import is_late_night

OSM_ATTRIBUTES = (
    Attribute.WIFI,
    Attribute.OUTDOOR_SEATING,
    Attribute.DESSERTS,
    Attribute.LATE_NIGHT,
)
# The attributes that places have data for. The others can be asked for but not applied yet.
# Hookah comes from hookah lounges and from the place_facts table.
ATTRIBUTES_WITH_DATA = (*OSM_ATTRIBUTES, Attribute.HOOKAH)

_INTERNET_ACCESS = {"wlan": True, "yes": True, "wifi": True, "terminal": True, "no": False}
_YES_NO = {"yes": True, "no": False}
_DESSERT_CUISINES = {"cake", "dessert", "ice_cream", "confectionery", "pastry"}


def derive_attributes(tags: Mapping[str, str], week_start: date) -> dict[Attribute, bool]:
    """`week_start` is the first of the 7 days that decide `late_night`."""
    cuisines = {part.strip().lower() for part in tags.get("cuisine", "").split(";")}
    found = {
        Attribute.WIFI: _INTERNET_ACCESS.get(_value(tags, "internet_access")),
        Attribute.OUTDOOR_SEATING: _YES_NO.get(_value(tags, "outdoor_seating")),
        # A cuisine list never says that a place has no desserts.
        Attribute.DESSERTS: True if cuisines & _DESSERT_CUISINES else None,
        Attribute.LATE_NIGHT: is_late_night(tags.get("opening_hours"), week_start),
    }
    return {attribute: value for attribute, value in found.items() if value is not None}


def _value(tags: Mapping[str, str], key: str) -> str:
    return tags.get(key, "").strip().lower()
