"""Which Overture places are good enough, and which of our categories they belong to."""

from collections import Counter
from collections.abc import Iterable

from app.services.categories import CHAYXANA_NAME, HOOKAH_NAME, Category, classify, normalize
from app.services.overture import OverturePlace

# How sure Overture has to be that a place exists. Çayxanas and hookah lounges get lower values
# than the rest, so one high limit would remove most of them. See docs/overture-check.md.
MIN_CONFIDENCE = 0.7
MIN_CONFIDENCE_BY_CATEGORY = {
    Category.CHAYXANA: 0.5,
    Category.HOOKAH_LOUNGE: 0.5,
}
# Checked in DATA_LICENSES.md. Foursquare's Apache-2.0 would need its own notices.
ALLOWED_LICENSES = frozenset({"CDLA-Permissive-2.0", "CC0-1.0"})
# Places without a known position share one point in the middle of a district.
DEFAULT_PIN_PLACES = 10

_FAST_FOOD = frozenset({"fast_food_restaurant", "doner_kebab_restaurant", "food_truck_stand"})
_TOBACCO_SHOPS = frozenset({"tobacco_shop", "smoke_and_vape_store"})
_BARS = frozenset({"lounge", "brewery", "alcoholic_beverage_venue"})
_NOT_COVERED = frozenset({"airport_lounge", "internet_cafe", "winery", "distillery"})
# Here a çayxana or hookah name is enough, whatever the exact type. Not for a "Nargilə Park".
_LEISURE = frozenset({"food_and_drink", "arts_and_entertainment", "sports_and_recreation"})


def is_good_enough(place: OverturePlace, category: Category) -> bool:
    return place.confidence >= MIN_CONFIDENCE_BY_CATEGORY.get(category, MIN_CONFIDENCE)


def is_allowed(place: OverturePlace) -> bool:
    """Its licence is one we follow, and Overture doesn't say that the place has closed."""
    return place.license in ALLOWED_LICENSES and place.operating_status in (None, "open")


def default_pins(places: Iterable[OverturePlace]) -> set[tuple[float, float]]:
    """Points shared by so many places that they can't be real positions."""
    counts = Counter(pin(place) for place in places)
    return {point for point, count in counts.items() if count >= DEFAULT_PIN_PLACES}


def pin(place: OverturePlace) -> tuple[float, float]:
    return round(place.lat, 5), round(place.lng, 5)


def categorize(place: OverturePlace) -> Category | None:
    """None if the place is not one of our categories.

    The type is translated to the OSM tags that mean the same, so that the name rules in
    categories.py work for both sources.
    """
    if place.type in _TOBACCO_SHOPS:
        return Category.TOBACCO_SHOP  # a shop stays a shop, whatever its name says
    names = {
        "name": place.name,
        "name:az": place.name_az,
        "name:ru": place.name_ru,
        "name:en": place.name_en,
    }
    tags = {key: value for key, value in names.items() if value}
    if type_tags := _type_tags(place):
        return classify(tags | type_tags)[0]
    if place.type == "park" or (place.groups and not place.groups & _LEISURE):
        return None
    known_by_name = any(
        pattern.search(normalize(name))
        for name in tags.values()
        for pattern in (CHAYXANA_NAME, HOOKAH_NAME)
    )
    return classify(tags)[0] if known_by_name else None


def _type_tags(place: OverturePlace) -> dict[str, str]:
    """Empty if the type alone doesn't make it one of our categories."""
    if place.type in _NOT_COVERED:
        return {}
    if place.type == "tea_room":
        return {"amenity": "cafe", "cuisine": "tea"}
    if "hookah_bar" in place.groups:
        return {"amenity": "hookah_lounge"}
    if "coffee_shop" in place.groups:
        return {"amenity": "cafe", "cuisine": "coffee_shop"}
    if place.type in _FAST_FOOD:
        return {"amenity": "fast_food"}
    if "bar" in place.groups or place.type in _BARS:
        return {"amenity": "bar"}
    if "cafe" in place.groups or place.type == "bubble_tea_shop":
        return {"amenity": "cafe"}
    if "restaurant" in place.groups or place.type == "diner":
        return {"amenity": "restaurant"}
    return {}
