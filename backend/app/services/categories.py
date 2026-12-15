import re
import unicodedata
from collections.abc import Mapping
from enum import StrEnum
from typing import Literal


class Category(StrEnum):
    CHAYXANA = "chayxana"
    HOOKAH_LOUNGE = "hookah_lounge"
    COFFEE_SHOP = "coffee_shop"
    CAFE = "cafe"
    RESTAURANT = "restaurant"
    FAST_FOOD = "fast_food"
    BAR = "bar"
    TOBACCO_SHOP = "tobacco_shop"


CategorySource = Literal["tags", "name"]

NAME_KEYS = ("name", "name:az", "name:ru", "name:en")

_TO_PLAIN_LATIN = str.maketrans("çəğıöşü", "cegiosu")

# Patterns run against normalize()d names, so they are lowercase and use plain Latin letters.
_CHAYXANA_NAME = re.compile(
    r"cayxana|chayxana|cay evi|cay bagi|tea house|chaihona|чайхана|чайхона|чайная"
)
_HOOKAH_NAME = re.compile(
    r"qelyan(?! ?alti)"  # "qəlyanaltı" is breakfast or a snack
    r"|nargile(?! dairesi)"  # "Nargilə dairəsi" is a location that branches are named after
    r"|kalyan|кальян|hookah|shisha"
)
_COFFEE_NAME = re.compile(r"coffee|kofe|кофе")

_BY_AMENITY = {
    "cafe": Category.CAFE,
    "restaurant": Category.RESTAURANT,
    "fast_food": Category.FAST_FOOD,
    "bar": Category.BAR,
    "pub": Category.BAR,
}
_TOBACCO_SHOPS = {"tobacco", "e-cigarette"}


def normalize(text: str) -> str:
    """Lowercase, fold Azerbaijani letters to plain Latin and collapse whitespace."""
    # NFC first: "ç" may be stored as "c" plus a combining mark. "İ" needs its own step
    # because lower() turns it into "i" plus a combining dot.
    text = unicodedata.normalize("NFC", text).replace("İ", "i").lower()
    return " ".join(text.translate(_TO_PLAIN_LATIN).split())


def classify(tags: Mapping[str, str]) -> tuple[Category, CategorySource]:
    """Return the category and whether the tags alone were enough or the name was needed.

    The order of the checks matters: the first match wins.
    """
    amenity = tags.get("amenity")
    cuisines = {value.strip().lower() for value in tags.get("cuisine", "").split(";")}
    names = [normalize(tags[key]) for key in NAME_KEYS if key in tags]

    def named(pattern: re.Pattern[str]) -> bool:
        return any(pattern.search(name) for name in names)

    if amenity == "cafe" and "tea" in cuisines:
        return Category.CHAYXANA, "tags"
    if named(_CHAYXANA_NAME):
        return Category.CHAYXANA, "name"

    if amenity == "hookah_lounge":
        return Category.HOOKAH_LOUNGE, "tags"
    if named(_HOOKAH_NAME):
        return Category.HOOKAH_LOUNGE, "name"

    if amenity == "cafe" and "coffee_shop" in cuisines:
        return Category.COFFEE_SHOP, "tags"
    if named(_COFFEE_NAME):
        return Category.COFFEE_SHOP, "name"

    if amenity in _BY_AMENITY:
        return _BY_AMENITY[amenity], "tags"
    if tags.get("shop") in _TOBACCO_SHOPS:
        return Category.TOBACCO_SHOP, "tags"

    raise ValueError(f"no category for amenity={amenity!r}, shop={tags.get('shop')!r}")


def map_category(tags: Mapping[str, str]) -> str:
    return classify(tags)[0].value
