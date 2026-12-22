"""Is an Overture place already known from OSM?

Checked on real data in docs/overture-check.md: with all positions moved by 2 km, only a handful of
5,331 places still matched.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

from app.services.categories import normalize
from app.services.enrichment_matching import name_score
from app.services.geo import Grid, Point

SAME_NAME_SCORE = 0.95
SIMILAR_NAME_SCORE = 0.8
VAGUE_NAME_SCORE = 0.7
SAME_PHONE_NAME_SCORE = 0.6

SAME_NAME_M = 300
SIMILAR_NAME_M = 100
VAGUE_NAME_M = 60
DOUBTFUL_M = 400
DUPLICATE_M = 150

# Words that say what a place is, not what it is called. Compared after normalize().
# fmt: off
_KIND_WORDS = frozenset({
    "cay", "chay", "chai", "evi", "tea", "house", "club", "coffee", "kofe", "kafe", "kafesi",
    "cafesi", "lounge", "shisha", "nargile", "grill", "food", "kebab", "restaurants", "restoran",
    "restorant", "pab", "caixana", "chaixana", "cayevi", "bagi", "sadliq", "sarayi", "filial",
    "filiali", "azerbaijan", "bakida",
})
_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "j", "з": "z",
    "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}
# fmt: on
_WORD = re.compile(r"\d+|[^\W\d_]+")
_LONG_WORD = re.compile(r"[^\W\d_]{3,}")
_PHONE_DIGITS = 9  # without the country code or a leading 0


class Relation(StrEnum):
    SAME = "same"
    DOUBTFUL = "doubtful"


@dataclass(frozen=True)
class KnownPlace:
    """A place to compare with. `key` identifies it for the caller."""

    key: int
    point: Point
    names: tuple[str, ...]  # prepared with comparable_names()
    phones: frozenset[str]


@dataclass(frozen=True)
class Match:
    place: KnownPlace
    relation: Relation
    score: float
    distance_m: float
    same_phone: bool


def comparable_names(names: Collection[str]) -> tuple[str, ...]:
    """Without the words for the kind of place, unless nothing else is left."""
    return tuple(dict.fromkeys(_without_kind(name) for name in names))


def _without_kind(name: str) -> str:
    if re.search("[а-яё]", name.lower()):
        name = "".join(_LATIN.get(char, char) for char in name.lower())
    words = _WORD.findall(name)
    return " ".join([word for word in words if normalize(word) not in _KIND_WORDS] or words)


def phone_keys(phones: str | None) -> frozenset[str]:
    """The digits that identify each number, however it is written."""
    numbers = (re.sub(r"\D", "", part) for part in re.split(r"[;,/]", phones or ""))
    return frozenset(number[-_PHONE_DIGITS:] for number in numbers if len(number) >= _PHONE_DIGITS)


def best_score(first: Collection[str], second: Collection[str]) -> float:
    return max((_score(a, b) for a in first for b in second), default=0.0)


@lru_cache(maxsize=200_000)
def _score(first: str, second: str) -> float:
    score = name_score(first, second)
    if score >= SAME_NAME_SCORE:
        return score
    # "145" alone must not connect "145 Çay Evi" with "Restoranoff 145".
    share_a_number = _numbers(first) & _numbers(second)
    return 0.0 if share_a_number and not _long_words(first) & _long_words(second) else score


def _numbers(name: str) -> set[str]:
    return set(re.findall(r"\d+", name))


def _long_words(name: str) -> set[str]:
    return {normalize(word) for word in _LONG_WORD.findall(name)}


def find_matches(
    point: Point, names: Collection[str], phones: frozenset[str], known: Grid[KnownPlace]
) -> list[Match]:
    """The known places that are, or may be, this one. The best first."""
    found: list[Match] = []
    for distance, place in known.near(point, DOUBTFUL_M):
        score = best_score(names, place.names)
        same_phone = distance <= SAME_NAME_M and bool(phones & place.phones)
        relation = _relation(score, distance, same_phone)
        if relation:
            found.append(Match(place, relation, score, distance, same_phone))
    return sorted(
        found,
        key=lambda item: (
            item.relation != Relation.SAME,
            -item.score,
            item.distance_m,
            item.place.key,
        ),
    )


def _relation(score: float, distance_m: float, same_phone: bool) -> Relation | None:
    if (
        (score >= SAME_NAME_SCORE and distance_m <= SAME_NAME_M)
        or (score >= SIMILAR_NAME_SCORE and distance_m <= SIMILAR_NAME_M)
        or (score >= SAME_PHONE_NAME_SCORE and same_phone)
    ):
        return Relation.SAME
    if (
        score >= SIMILAR_NAME_SCORE
        or (score >= VAGUE_NAME_SCORE and distance_m <= VAGUE_NAME_M)
        or same_phone  # two restaurants in one hotel, or a place with a new name
    ):
        return Relation.DOUBTFUL
    return None


def is_duplicate(point: Point, names: Sequence[str], taken: Grid[KnownPlace], own_key: int) -> bool:
    """Overture has some places twice, usually from two Facebook pages."""
    return any(
        place.key != own_key and best_score(names, place.names) >= SAME_NAME_SCORE
        for _, place in taken.near(point, DUPLICATE_M)
    )
