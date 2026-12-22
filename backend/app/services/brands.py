"""Spellings of well-known chains, so that "макдональдс" finds "McDonald's".

Only chains with branches in the Baku data. The key is the name as OSM writes it. The usual name
without its apostrophe or with a hyphen needs no entry, see _key().
"""

from collections.abc import Mapping

from app.services.categories import normalize

# "глория" / "qloriya" and "domino pizza" are left out: other places in Baku have these names.
BRAND_SPELLINGS: Mapping[str, tuple[str, ...]] = {
    "McDonald's": ("макдональдс", "макдоналдс", "makdonalds", "makdonald"),
    "KFC": ("кфс", "кэфси", "kfs"),
    "Burger King": ("бургер кинг", "burqer kinq", "burger kinq"),
    "Starbucks": ("старбакс", "старбакс кофе", "starbaks", "starbucks coffee"),
    "Gloria Jean's": ("глория джинс", "qloriya cins", "gloria jean's coffees"),
    "Costa": ("коста", "коста кофе", "costa coffee"),
    "Domino's": ("доминос", "доминос пицца", "domino's pizza"),
    "Papa John's": ("папа джонс", "papa cons", "papa john's pizza"),
    "Cinnabon": ("синнабон", "sinabon", "sinnabon"),
    "Popeyes": ("попайс", "popays"),
    "Second Cup": ("секонд кап", "sekond kap"),
}


def _key(name: str) -> str:
    """Case, Azerbaijani letters, apostrophes and hyphens make no difference."""
    text = normalize(name.replace("-", " "))
    return "".join(char for char in text if char not in "'’‘`ʼ")


_BRANDS = {
    _key(spelling): brand
    for brand, spellings in BRAND_SPELLINGS.items()
    for spelling in (brand, *spellings)
}


def canonical_brand(name: str) -> str:
    """The usual spelling if the whole name is a known chain, otherwise the name unchanged."""
    return _BRANDS.get(_key(name), name)
