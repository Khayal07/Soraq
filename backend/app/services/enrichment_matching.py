"""Find the OSM place for a venue that was found on the web.

A wrong match would claim something about the wrong place, so only a clear one counts as matched.
Everything doubtful is ambiguous and waits for a person.
"""

import re
import unicodedata
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from functools import lru_cache

from app.services.categories import normalize

STRONG_SCORE = 0.95
WEAK_SCORE = 0.8
MAX_CANDIDATES = 5
MAX_REJECTED_SHOWN = 5
SAME_STREET_SCORE = 0.8

# Compared after normalize(), which turns "restoranı" into "restorani".
# fmt: off
_GENERIC_NAME_WORDS = frozenset({
    "cafe", "kafe", "restaurant", "restoran", "restorani", "lounge", "lounges", "club", "klub",
    "bar", "pub", "dining", "cayxana", "hookah", "shisha", "qelyan", "and", "ve", "the", "baku",
    "baki",
})
_GENERIC_STREET_WORDS = frozenset({
    "street", "st", "kuce", "kucesi", "kuc", "avenue", "ave", "prospekt", "prospekti", "pr",
    "highway", "sossesi", "yolu", "yoku", "akademik", "baku", "baki",
})
# fmt: on
# Brands with several branches: even a perfect name doesn't say which branch is meant.
_CHAIN_WORDS = frozenset({"hollywood", "papaq", "145"})

# English and Azerbaijani spellings of the same sound: Khojaly and Xocalı, Chinar and Çınar.
_SPELLINGS = (
    ("kh", "x"),
    ("sh", "s"),
    ("ch", "c"),
    ("gh", "g"),
    ("j", "c"),
    ("y", "i"),
    ("q", "g"),
    ("w", "v"),
)
_WORD = re.compile(r"\d+|[^\W\d_]+")  # "145Çay" is two words
_IN_BRACKETS = re.compile(r"\(.*?\)")
_VENUE_STREET = re.compile(
    r"\s*(?:\d+\w?(?:/\d+)?\s+)?(.+?)\s+(?:St|Street|Ave|Avenue)\b", re.IGNORECASE
)
_CYRILLIC = re.compile("[а-яё]", re.IGNORECASE)

Words = tuple[str, ...]


class MatchStatus(StrEnum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class OsmPlace:
    osm_type: str
    osm_id: int
    name: str | None
    category: str
    names: tuple[str, ...]  # in every language
    street: str | None


@dataclass(frozen=True)
class Candidate:
    place: OsmPlace
    score: float
    same_street: bool | None  # None: at least one of the two streets is unknown
    has_full_name: bool  # every word of the venue's name is in the place's name


@dataclass(frozen=True)
class VenueMatch:
    status: MatchStatus
    reason: str
    candidates: tuple[Candidate, ...]  # the best first; none for no_match


def match_venue(name: str, address: str, places: Iterable[OsmPlace]) -> VenueMatch:
    candidates: list[Candidate] = []
    rejected: list[Candidate] = []
    street = venue_street(address)
    for place in places:
        score = max((name_score(name, other) for other in place.names), default=0.0)
        if score < WEAK_SCORE:
            continue
        same_street = streets_agree(street, place.street)
        has_full_name = any(_contains_name(other, name) for other in place.names)
        candidate = Candidate(place, round(score, 2), same_street, has_full_name)
        (rejected if same_street is False else candidates).append(candidate)
    candidates.sort(key=lambda item: (-item.score, not item.same_street, item.place.osm_id))

    status, reason, shown = _decide(name, candidates)
    if len(shown) > MAX_CANDIDATES:
        reason += f"; {MAX_CANDIDATES} of {len(shown)} shown"
    if rejected:
        reason += f"; on another street: {_describe(rejected)}"
    return VenueMatch(status, reason, tuple(shown[:MAX_CANDIDATES]))


def _decide(
    name: str, candidates: Sequence[Candidate]
) -> tuple[MatchStatus, str, Sequence[Candidate]]:
    if not candidates:
        return MatchStatus.NO_MATCH, "no place with a similar name", ()

    strong = [item for item in candidates if item.score >= STRONG_SCORE]
    # Places that could be the venue by name. The others only share a part of it.
    rivals = [item for item in candidates if item in strong or item.has_full_name]
    if _CHAIN_WORDS & set(_words(name)):
        return MatchStatus.AMBIGUOUS, "chain with several branches", rivals or candidates

    confirmed = [item for item in strong if item.same_street]
    if len(confirmed) == 1:
        return MatchStatus.MATCHED, "same name, same street", confirmed
    if len(strong) == len(rivals) == 1:
        return MatchStatus.MATCHED, "same name, the only one; street not known", strong
    if len(rivals) > 1:
        return MatchStatus.AMBIGUOUS, "several places with this name", rivals
    return MatchStatus.AMBIGUOUS, "only a part of the name matches", rivals or candidates


def _describe(rejected: Sequence[Candidate]) -> str:
    shown = [f"{item.place.name} ({item.place.street})" for item in rejected[:MAX_REJECTED_SHOWN]]
    more = len(rejected) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more else "")


# --- names ---


def name_score(first: str, second: str) -> float:
    """How alike two names are, from 0 to 1, whatever the spelling, word order and generic words."""
    return max(_score(a, b) for a in _name_spellings(first) for b in _name_spellings(second))


def _score(first: Words, second: Words) -> float:
    if sorted(first) == sorted(second):
        return 1.0
    score = _ratio("".join(first), "".join(second))
    shorter = min(first, second, key=lambda words: len("".join(words)))
    one_contains_the_other = set(first) <= set(second) or set(second) <= set(first)
    if one_contains_the_other and len("".join(shorter)) > 2:
        score = max(score, WEAK_SCORE)
    return score


def _contains_name(place_name: str, venue_name: str) -> bool:
    return any(
        set(venue) <= set(place)
        for venue in _name_spellings(venue_name)
        for place in _name_spellings(place_name)
    )


def _name_spellings(name: str) -> tuple[Words, ...]:
    return _spellings(_IN_BRACKETS.sub(" ", name), _GENERIC_NAME_WORDS)


@lru_cache(maxsize=20_000)
def _spellings(text: str, generic: Collection[str]) -> tuple[Words, ...]:
    """The words that matter, spelled in one way. Two versions: English writes "ə" as "e" or "a"."""
    text = unicodedata.normalize("NFC", text)
    words = _WORD.findall(text)
    words = [word for word in words if normalize(word) not in generic] or words
    versions = (words, [word.replace("ə", "a").replace("Ə", "a") for word in words])
    return tuple(dict.fromkeys(tuple(_fold(word) for word in version) for version in versions))


def _words(text: str) -> list[str]:
    return [normalize(word) for word in _WORD.findall(unicodedata.normalize("NFC", text))]


def _fold(word: str) -> str:
    word = normalize(word)
    for spelling, sound in _SPELLINGS:
        word = word.replace(spelling, sound)
    return word


def _ratio(first: str, second: str) -> float:
    return SequenceMatcher(None, first, second, autojunk=False).ratio()


# --- streets ---


def venue_street(address: str) -> str | None:
    """ "1A Mehdi Hüseyn St, Flame Towers" -> "Mehdi Hüseyn". None for landmarks and no address."""
    match = _VENUE_STREET.match(address)
    return match[1] if match else None


def streets_agree(first: str | None, second: str | None) -> bool | None:
    """None if that can't be told: a street is missing, or the names only overlap."""
    if not first or not second or _CYRILLIC.search(first + second):
        return None
    answers = {
        _same_street(a, b)
        for a in _street_spellings(first)
        for b in _street_spellings(second)
        if a and b
    }
    if True in answers:
        return True
    return None if None in answers or not answers else False


def _street_spellings(street: str) -> tuple[Words, ...]:
    without_numbers = re.sub(r"\d+", " ", street)
    return _spellings(without_numbers, _GENERIC_STREET_WORDS)


def _same_street(first: Words, second: Words) -> bool | None:
    """Most streets are named after people: the surname comes last, first names may be initials."""
    if not _alike(first[-1], second[-1]):
        return None if set(first) & set(second) else False
    if len(first) == 1 or len(second) == 1:
        return True
    return any(
        a[0] == b[0] if 1 in (len(a), len(b)) else _alike(a, b)
        for a in first[:-1]
        for b in second[:-1]
    )


def _alike(first: str, second: str) -> bool:
    return _ratio(first, second) >= SAME_STREET_SCORE
