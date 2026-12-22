"""Second chance for "where is X" when the parser finds it unsupported or finds nothing in it.

The parser can't know every small place, but the database does. Only the whole name counts, so
that "where is my phone" doesn't turn into a search.
"""

import re
import unicodedata

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Place
from app.services.brands import canonical_brand
from app.services.categories import normalize
from app.services.enrichment_matching import GENERIC_NAME_WORDS
from app.services.filters import SearchFilters
from app.services.places import normalized, not_closed

_GENERIC = GENERIC_NAME_WORDS | {"кафе", "ресторан", "бар", "паб", "клуб", "чайхана"}
# Kinds of places that are not covered. "Vağzal hardadır" asks for the station, not for one of the
# cafes called "Vağzal Kafe". Normalized, like the words they are compared with.
# fmt: off
_OTHER_KINDS = frozenset({
    "aptek", "bank", "bankomat", "market", "supermarket", "magaza", "bazar", "otel", "mehmanxana",
    "xestexana", "mekteb", "muzey", "teatr", "kino", "park", "metro", "vagzal", "avtovagzal",
    "aeroport", "dayanacaq", "taksi", "benzin", "tualet",
    "аптека", "банк", "банкомат", "магазин", "рынок", "отель", "гостиница", "больница", "школа",
    "музей", "театр", "парк", "метро", "вокзал", "автовокзал", "аэропорт", "такси", "туалет",
    "pharmacy", "atm", "shop", "mall", "hotel", "hospital", "school", "museum", "theatre",
    "cinema", "station", "airport", "taxi", "toilet",
})
# fmt: on

_WHERE_AZ = r"har(?:a)?da(?:d[ıi]r?)?(?: yerl[əe][şs]ir)?"
_WHERE_RU = r"(?:а )?где(?: тут| здесь)?(?: находится)?"
_WHERE_EN = r"where(?: is|['’]?s)"
_WHERE_IS_X = re.compile(
    rf"(?:{_WHERE_AZ}|{_WHERE_RU}|{_WHERE_EN}) (?P<after>.+?)(?: located)?"
    rf"|(?P<before>.+?) (?:{_WHERE_AZ}|{_WHERE_RU})",
    re.IGNORECASE,
)
_WORD = re.compile(r"\w+")


def asked_name(query: str) -> str | None:
    """X, as it was typed, if the whole query asks where X is."""
    match = _WHERE_IS_X.fullmatch(unicodedata.normalize("NFC", query).strip(" ?!.,…"))
    return (match["after"] or match["before"]) if match else None


def find_named_place(session: Session, query: str) -> SearchFilters | None:
    """A name search if the query asks where X is and X is the whole name of a place."""
    asked = asked_name(query)
    if asked is None:
        return None
    asked = canonical_brand(asked)
    words = _name_words(asked)
    if not words or set(words) <= _OTHER_KINDS:
        return None
    without_generic = " ".join(
        word for word in _WORD.findall(asked) if normalize(word) not in _GENERIC
    )
    # The search itself looks for this text inside the names, so it has to be there.
    for name in dict.fromkeys((asked, without_generic)):
        if _is_whole_name(session, name, words):
            return SearchFilters(
                intent="search",
                categories=(),
                attributes=(),
                radius_m=None,
                open_now=False,
                name_query=name,
            )
    return None


def _is_whole_name(session: Session, name: str, words: list[str]) -> bool:
    columns = (Place.name, Place.name_az, Place.name_ru, Place.name_en)
    contains = (func.strpos(normalized(column), normalize(name)) > 0 for column in columns)
    rows = session.execute(select(*columns).where(or_(*contains), not_closed()))
    return any(_name_words(other) == words for row in rows for other in row if other)


def _name_words(name: str) -> list[str]:
    """The words that matter, normalized. Empty if all of them are generic."""
    return [word for word in _WORD.findall(normalize(name)) if word not in _GENERIC]
