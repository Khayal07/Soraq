"""Is an Overture place already known from OSM?

Checked on real data in docs/overture-check.md: with all positions moved by 2 km, only a handful of
5,331 places still matched.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

from app.services.categories import normalize
from app.services.enrichment_matching import GENERIC_NAME_WORDS, name_score
from app.services.geo import Grid, Point

SAME_NAME_SCORE = 0.95
SIMILAR_NAME_SCORE = 0.8
VAGUE_NAME_SCORE = 0.7
SAME_PHONE_NAME_SCORE = 0.6

SAME_NAME_M = 300
SIMILAR_NAME_M = 100
VAGUE_NAME_M = 60
NEXT_DOOR_NAME_SCORE = 0.6
NEXT_DOOR_M = 30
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
# Dishes and other words that many places have in their name. Sharing only these proves nothing:
# "Old Baku" isn't "Old House", and "King Dönər" isn't the "Dönər" next door.
_COMMON_WORDS = frozenset({
    "old", "king", "royal", "grand", "palace", "gallery", "hollywood", "qedim", "beer", "pizza",
    "sushi", "burger", "steak", "fish", "baliq", "doner", "kabab", "shaurma", "saurma", "park",
    "plaza", "city", "hall", "saray", "1", "2",
})
_KINDS_OF_FOOD_PLACES = GENERIC_NAME_WORDS - {"baku", "baki"}
_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "j", "з": "z",
    "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}
# fmt: on
# "Chay Baghi" is "Çay Bağı"
_SPELLINGS = (("kh", "x"), ("sh", "s"), ("ch", "c"), ("gh", "g"), ("q", "g"), ("y", "i"))
_MIN_JOINED = 5
_WORD = re.compile(r"\d+|[^\W\d_]+")
_LONG_WORD = re.compile(r"[^\W\d_]{3,}")
_PHONE_DIGITS = 9  # without the country code or a leading 0


class Relation(StrEnum):
    SAME = "same"
    DOUBTFUL = "doubtful"


@dataclass(frozen=True)
class Names:
    """The names of one place, prepared for comparing."""

    telling: tuple[str, ...]  # without the words for the kind of place, unless nothing is left
    joined: frozenset[str]  # each whole name as one word in one spelling


@dataclass(frozen=True)
class KnownPlace:
    """A place to compare with. `key` identifies it for the caller."""

    key: int
    point: Point
    names: Names
    phones: frozenset[str]


@dataclass(frozen=True)
class Match:
    place: KnownPlace
    relation: Relation
    score: float
    distance_m: float
    same_phone: bool


@dataclass(frozen=True)
class Likeness:
    score: float
    is_telling: bool  # False if only common words are shared, such as "old" or "dönər"


def comparable_names(names: Collection[str]) -> Names:
    words = [_WORD.findall(_to_latin(name)) for name in names]
    without_kind = (
        " ".join([word for word in item if normalize(word) not in _KIND_WORDS] or item)
        for item in words
    )
    joined = (_one_spelling("".join(normalize(word) for word in item)) for item in words)
    return Names(
        telling=tuple(dict.fromkeys(without_kind)),
        joined=frozenset(name for name in joined if len(name) >= _MIN_JOINED),
    )


def _to_latin(name: str) -> str:
    if re.search("[а-яё]", name.lower()):
        return "".join(_LATIN.get(char, char) for char in name.lower())
    return name


def _one_spelling(name: str) -> str:
    for other, plain in _SPELLINGS:
        name = name.replace(other, plain)
    return name


def phone_keys(phones: str | None) -> frozenset[str]:
    """The digits that identify each number, however it is written."""
    numbers = (re.sub(r"\D", "", part) for part in re.split(r"[;,/]", phones or ""))
    return frozenset(number[-_PHONE_DIGITS:] for number in numbers if len(number) >= _PHONE_DIGITS)


def compare(first: Names, second: Names) -> Likeness:
    """How alike the most similar pair of names is."""
    if first.joined & second.joined:
        return Likeness(1.0, True)
    pairs = [(a, b) for a in first.telling for b in second.telling]
    score = max((_score(a, b) for a, b in pairs), default=0.0)
    return Likeness(
        score, any(_score(a, b) >= SIMILAR_NAME_SCORE and _is_telling(a, b) for a, b in pairs)
    )


@lru_cache(maxsize=200_000)
def _score(first: str, second: str) -> float:
    score = name_score(first, second)
    if score >= SAME_NAME_SCORE:
        return score
    # "145" alone must not connect "145 Çay Evi" with "Restoranoff 145".
    share_a_number = _numbers(first) & _numbers(second)
    return 0.0 if share_a_number and not _long_words(first) & _long_words(second) else score


def _is_telling(first: str, second: str) -> bool:
    words = [
        {normalize(word) for word in _WORD.findall(name)} - _KINDS_OF_FOOD_PLACES
        for name in (first, second)
    ]
    shared = words[0] & words[1]
    # Without a shared word it is one name in two spellings.
    return words[0] == words[1] or not shared or not shared <= _COMMON_WORDS


def _numbers(name: str) -> set[str]:
    return set(re.findall(r"\d+", name))


def _long_words(name: str) -> set[str]:
    return {normalize(word) for word in _LONG_WORD.findall(name)}


def find_matches(
    point: Point, names: Names, phones: frozenset[str], known: Grid[KnownPlace]
) -> list[Match]:
    """The known places that are, or may be, this one. The best first."""
    found: list[Match] = []
    for distance, place in known.near(point, DOUBTFUL_M):
        likeness = compare(names, place.names)
        same_phone = distance <= SAME_NAME_M and bool(phones & place.phones)
        relation = _relation(likeness, distance, same_phone)
        if relation:
            found.append(Match(place, relation, likeness.score, distance, same_phone))
    return sorted(
        found,
        key=lambda item: (
            item.relation != Relation.SAME,
            -item.score,
            item.distance_m,
            item.place.key,
        ),
    )


def _relation(likeness: Likeness, distance_m: float, same_phone: bool) -> Relation | None:
    score = likeness.score
    if score >= SAME_PHONE_NAME_SCORE and same_phone:
        return Relation.SAME
    if likeness.is_telling:
        if score >= SAME_NAME_SCORE and distance_m <= SAME_NAME_M:
            return Relation.SAME
        if score >= SIMILAR_NAME_SCORE and distance_m <= SIMILAR_NAME_M:
            return Relation.SAME
        if score >= SIMILAR_NAME_SCORE:
            return Relation.DOUBTFUL
    if (
        same_phone  # two restaurants in one hotel, or a place with a new name
        or (score >= SIMILAR_NAME_SCORE and distance_m <= SIMILAR_NAME_M)
        or (score >= VAGUE_NAME_SCORE and distance_m <= VAGUE_NAME_M)
        or (score >= NEXT_DOOR_NAME_SCORE and distance_m <= NEXT_DOOR_M)
    ):
        return Relation.DOUBTFUL
    return None


def is_duplicate(
    point: Point,
    names: Names,
    phones: frozenset[str],
    taken: Grid[KnownPlace],
    own_key: int,
) -> bool:
    """Overture has some places twice, usually from two Facebook pages."""
    for distance, place in taken.near(point, SAME_NAME_M):
        if place.key == own_key:
            continue
        likeness = compare(names, place.names)
        if likeness.score >= SAME_PHONE_NAME_SCORE and phones & place.phones:
            return True
        if likeness.is_telling and likeness.score >= SAME_NAME_SCORE and distance <= DUPLICATE_M:
            return True
    return False
