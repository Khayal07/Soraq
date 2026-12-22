"""Search for a parsed request: candidates, open status, ranking and a wider radius if needed."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Row
from sqlalchemy.orm import Session

from app.services.categories import Category
from app.services.confirmation import confirm_row
from app.services.filters import MAX_RADIUS_M, Attribute, SearchFilters
from app.services.opening_hours import open_status
from app.services.place_attributes import ATTRIBUTES_WITH_DATA
from app.services.places import find_nearby
from app.services.ranking import ranking_key, score_place

DEFAULT_RADIUS_M = 1000
WIDER_RADII_M = (3000, MAX_RADIUS_M)
WHOLE_CITY = None  # instead of a radius: every place in the database
ENOUGH_RESULTS = 5  # for a name search, one is enough


@dataclass(frozen=True)
class SearchOutcome:
    results: list[dict[str, Any]]
    categories: tuple[Category, ...]
    radius_m: int | None  # None: all of Baku was searched
    radius_expanded: bool
    applied_attributes: tuple[Attribute, ...]
    attributes_without_data: tuple[Attribute, ...]


def run_search(
    session: Session, filters: SearchFilters, lat: float, lng: float, limit: int, at: datetime
) -> SearchOutcome:
    """`at` decides what is open. Requested attributes without data change nothing."""
    # A wrong category from the parser must never hide the place the person named.
    categories = () if filters.name_query else filters.categories
    applied = tuple(item for item in filters.attributes if item in ATTRIBUTES_WITH_DATA)
    without_data = tuple(item for item in filters.attributes if item not in ATTRIBUTES_WITH_DATA)
    # A radius the person gave is never exceeded. Whoever asks for a place by its name wants to
    # know where it is, however far. Any other request is about places nearby.
    wider: tuple[int | None, ...] = ()
    if not filters.radius_m:
        wider = (*WIDER_RADII_M, WHOLE_CITY) if filters.name_query else WIDER_RADII_M
    first = filters.radius_m or DEFAULT_RADIUS_M
    enough = 1 if filters.name_query else ENOUGH_RESULTS

    def ranked(radius_m: int | None) -> list[dict[str, Any]]:
        return _ranked(session, filters, categories, lat, lng, radius_m, applied, at)

    radius: int | None = first
    results = ranked(radius)
    for radius_m in wider:
        if len(results) >= enough:
            break
        radius = radius_m
        results = ranked(radius)
    return SearchOutcome(
        results[:limit], categories, radius, radius != first, applied, without_data
    )


def _ranked(
    session: Session,
    filters: SearchFilters,
    categories: Sequence[Category],
    lat: float,
    lng: float,
    radius_m: int | None,
    applied: Sequence[Attribute],
    at: datetime,
) -> list[dict[str, Any]]:
    # Whoever wants a hookah lounge is also served by any other place known to have hookah.
    known_for = Attribute.HOOKAH if Category.HOOKAH_LOUNGE in categories else None
    rows = find_nearby(session, lat, lng, radius_m, None, categories, filters.name_query, known_for)
    ranked = []
    for row in rows:
        status = open_status(row.opening_hours, at)
        if filters.open_now and status == "closed":
            continue
        attributes, sources = _known_attributes(row)
        confirmation = confirm_row(row._mapping, at)
        score = score_place(
            distance_m=row.distance_m,
            radius_m=radius_m,
            confirmed=confirmation.confirmed,
            attributes=attributes,
            requested=applied,
            open_now=filters.open_now,
            status=status,
        )
        ranked.append(
            row._asdict()
            | asdict(confirmation)
            | {
                "open_status": status,
                "attributes": attributes,
                "score": score.points,
                "match_reasons": score.reasons,
                "sources": sources,
            }
        )
    ranked.sort(key=lambda item: ranking_key(item["score"], item["distance_m"], item["id"]))
    return ranked


def _known_attributes(row: Row[Any]) -> tuple[dict[str, bool], list[dict[str, Any]]]:
    """What is known about a place, and where the stored facts come from. A fact wins over OSM."""
    facts: dict[str, dict[str, Any]] = row.facts or {}
    from_osm = dict(row.attributes)
    if row.category == Category.HOOKAH_LOUNGE.value:
        from_osm[Attribute.HOOKAH.value] = True
    attributes = from_osm | {name: fact["value"] for name, fact in facts.items()}
    sources = [
        {"attribute": name, "source_url": fact["source_url"], "confidence": fact["confidence"]}
        for name, fact in facts.items()
    ]
    return attributes, sources
