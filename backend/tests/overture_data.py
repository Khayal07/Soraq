"""Overture places for tests, without a download."""

from typing import Any

from app.services.overture import OverturePlace
from tests.test_places_api import LAT, LNG, METERS_PER_DEGREE_LAT

_GROUPS = {
    "tea_room": ("food_and_drink", "non_alcoholic_beverage_venue"),
    "cafe": ("food_and_drink", "casual_eatery"),
    "coffee_shop": ("food_and_drink", "non_alcoholic_beverage_venue"),
    "restaurant": ("food_and_drink",),
    "pizza_restaurant": ("food_and_drink", "restaurant"),
    "fast_food_restaurant": ("food_and_drink", "casual_eatery"),
    "pub": ("food_and_drink", "alcoholic_beverage_venue", "bar"),
    "hookah_bar": ("food_and_drink", "alcoholic_beverage_venue", "bar"),
    "lounge": ("food_and_drink", "alcoholic_beverage_venue"),
    "airport_lounge": ("food_and_drink", "alcoholic_beverage_venue", "lounge"),
    "internet_cafe": ("food_and_drink", "casual_eatery", "cafe"),
    "bakery": ("food_and_drink", "casual_eatery"),
    "tobacco_shop": ("shopping",),
    "smoke_and_vape_store": ("shopping",),
    "pool_billiards": ("sports_and_recreation",),
    "park": ("sports_and_recreation",),
    "car_wash": ("services_and_business",),
}


def overture(
    place_id: str,
    name: str,
    kind: str | None = "tea_room",
    meters_north: float = 0,
    **changes: Any,  # noqa: ANN401
) -> OverturePlace:
    values: dict[str, Any] = {
        "id": place_id,
        "lat": LAT + meters_north / METERS_PER_DEGREE_LAT,
        "lng": LNG,
        "confidence": 0.9,
        "name": name,
        "name_az": None,
        "name_ru": None,
        "name_en": None,
        "names": (name,),
        "type": kind,
        "groups": frozenset({kind, *_GROUPS[kind]}) if kind else frozenset(),
        "dataset": "meta",
        "license": "CDLA-Permissive-2.0",
        "phone": None,
        "website": None,
        "address": None,
        "operating_status": None,
    }
    return OverturePlace(**(values | changes))


def raw_row(place_id: str, name: str | None, **changes: Any) -> dict[str, Any]:  # noqa: ANN401
    """A record as Overture writes it."""
    source = {"property": "", "dataset": "meta", "license": "CDLA-Permissive-2.0"}
    values = {
        "id": place_id,
        "bbox": {"xmin": LNG, "ymin": LAT, "xmax": LNG, "ymax": LAT},
        "confidence": 0.9,
        "names": {"primary": name, "common": None},
        "taxonomy": {
            "primary": "tea_room",
            "hierarchy": ["food_and_drink", "non_alcoholic_beverage_venue", "tea_room"],
        },
        "sources": [source | {"property": "/properties/confidence", "dataset": "Overture"}, source],
        "phones": None,
        "websites": None,
        "socials": None,
        "addresses": [{"freeform": ""}],
        "operating_status": None,
    }
    return values | changes
