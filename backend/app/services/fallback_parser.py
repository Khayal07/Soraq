"""Rule-based query parser, used when the LLM is not available.

It finds categories, distances, walking or driving times and "open now". It does not recognize
unsupported requests, place names or attributes other than hookah. Hunger never means "open now".
"""

import re

from app.services.categories import (
    CHAYXANA_NAME,
    COFFEE_NAME,
    HOOKAH_NAME,
    TEA_WORD,
    Category,
    normalize,
)
from app.services.filters import SearchFilters, limit_radius

WALKING_M_PER_MINUTE = 80
DRIVING_M_PER_MINUTE = 400

# All patterns run against normalize()d queries: lowercase, with plain Latin letters.
_TEA = re.compile(rf"{CHAYXANA_NAME.pattern}|{TEA_WORD.pattern}|\btea\b")
# Words for queries only, so that the import keeps classifying names as before.
# "qəhvəyi" is the color brown.
_COFFEE = re.compile(rf"{COFFEE_NAME.pattern}|qehve(?!yi)")
_HOOKAH = re.compile(rf"{HOOKAH_NAME.pattern}|наргил")
_TOBACCO = re.compile(r"tutun|siqaret|sigaret|cigarette|tobacco|\bvape|сигарет|табак|вейп")
_BUY_OR_SELL = re.compile(
    r"\bsat(?:il|is|an|ir)|\bal(?:maq|im|aq|a)\b|magaza|dukan"
    r"|купить|куплю|прода|магазин|\bbuy\b|\bsell|\bsold\b|hookah (?:shop|store)"
)
_OTHER_CATEGORIES = {
    Category.COFFEE_SHOP: _COFFEE,
    Category.CAFE: re.compile(r"\bkafe|\bcafe|кафе"),
    Category.RESTAURANT: re.compile(r"restoran|restaurant|ресторан"),
    Category.FAST_FOOD: re.compile(r"fast ?food|fastfud|фаст ?фуд|\bdoner|burger|бургер|шаурм"),
    Category.BAR: re.compile(
        r"\bbar(?:i|da|lar\w*)?\b|\bpubs?\b|\bpab\b|\bpive|\bbeer\b|\bбар(?:ы|е|а|ов)?\b|\bпаб|\bпив"
    ),
}

_DISTANCE = re.compile(
    r"(?<![\d.,])(\d{1,3}(?: \d{3})+|\d{1,6}(?:[.,]\d{1,3})?)\s*"
    r"(?:(km|км|kilometr\w*|kilometers?|километр\w*)|m|м|metr\w*|meters?|метр\w*)\b"
)
# "1 000 m" and "1,500 m". In kilometers a comma or a dot is always a decimal sign.
_THOUSANDS_SEPARATOR = re.compile(r"[ .,](?=\d{3}\b)")
_MINUTES = re.compile(r"(?<!\d)(\d{1,3})[\s-]*(?:deqiqe|deq\b|минут|мин\b|minute|min\b)")
# "24 saat" and "24 часа" mean open around the clock, not a distance.
_HOURS = re.compile(r"(?<!\d)(?!24\b)(\d{1,2})[\s-]*(?:saat|час|hours?\b)")
_HALF_AN_HOUR = re.compile(r"\byarim saat|полчаса|\bполучас|\bhalf an hour|\bhalf hour")
_AN_HOUR = re.compile(r"\bbir saat|\b(?:an|one) hour|(?<!\d\s)\bчас(?:а|е|ом)?\b")
_DRIVING = re.compile(r"\bmasin|\bavtomobil|на машин|на авто|\bby car\b|\bdriv")
# Hours count as a distance only next to one of these words or a word for driving. Otherwise
# "2 часа ночи" (2 at night) or "2 saat oturmaq" (to sit for 2 hours) would become a radius.
_TRAVEL = re.compile(r"\bpiyada|\bmesafe|пешк|ходьб|расстояни|\bwalk|\bon foot\b|\baway\b")

# "aciq hava" is the open air, and "открытая" / "открытой" describe terraces,
# so those forms count only together with a word for "now".
_OPEN_NOW = re.compile(
    r"\bindi\b.*\baciq(?! hava)|\baciq(?! hava)\w*\b.*\bindi\b|\bhazirda aciq(?! hava)|\baciqdir"
    r"|\bоткрыт[аоы]?\b|\bоткрыт\w* сейчас\b|\bсейчас открыт|\bсейчас работа|\bработа\w+ сейчас\b"
    r"|\bopen (?:right )?now\b|\bnow open\b"
)


def parse_with_rules(query: str) -> SearchFilters:
    text = normalize(query)
    return SearchFilters(
        intent="search",
        categories=_find_categories(text),
        attributes=(),
        radius_m=_find_radius(text),
        open_now=_OPEN_NOW.search(text) is not None,
        name_query=None,
    )


def _find_categories(text: str) -> tuple[Category, ...]:
    found = []
    if _TEA.search(text):
        found.append(Category.CHAYXANA)
    hookah = _HOOKAH.search(text) is not None
    buying_hookah = hookah and _BUY_OR_SELL.search(text) is not None
    if hookah and not buying_hookah:
        found.append(Category.HOOKAH_LOUNGE)
    found += [category for category, words in _OTHER_CATEGORIES.items() if words.search(text)]
    if buying_hookah or _TOBACCO.search(text):
        found.append(Category.TOBACCO_SHOP)
    return tuple(found)


def _find_radius(text: str) -> int | None:
    if match := _DISTANCE.search(text):
        if match[2]:
            meters = float(match[1].replace(" ", "").replace(",", ".")) * 1000
        else:
            meters = float(_THOUSANDS_SEPARATOR.sub("", match[1]).replace(",", "."))
        return limit_radius(round(meters))
    minutes = _find_minutes(text)
    if minutes is None:
        return None
    speed = DRIVING_M_PER_MINUTE if _DRIVING.search(text) else WALKING_M_PER_MINUTE
    return limit_radius(minutes * speed)


def _find_minutes(text: str) -> int | None:
    if match := _MINUTES.search(text):
        return int(match[1])
    if not (_TRAVEL.search(text) or _DRIVING.search(text)):
        return None
    if match := _HOURS.search(text):
        return int(match[1]) * 60
    if _HALF_AN_HOUR.search(text):
        return 30
    if _AN_HOUR.search(text):
        return 60
    return None
