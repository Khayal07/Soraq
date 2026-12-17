"""Search for a parsed request: candidates, open status, ranking and a wider radius if needed."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.services.categories import Category
from app.services.filters import Attribute, SearchFilters
from app.services.opening_hours import open_status
from app.services.place_attributes import ATTRIBUTES_WITH_DATA
from app.services.places import find_nearby
from app.services.ranking import ranking_key, score_place

DEFAULT_RADIUS_M = 1000
WIDER_RADII_M = (3000, 10_000)
ENOUGH_RESULTS = 3  # for a name search, one is enough


@dataclass(frozen=True)
class SearchOutcome:
    results: list[dict[str, Any]]
    categories: tuple[Category, ...]
    radius_m: int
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
    without_data = tuple(
        item
        for item in filters.attributes
        if item not in ATTRIBUTES_WITH_DATA
        # The hookah lounge category already gives what "hookah" asks for.
        and not (item == Attribute.HOOKAH and Category.HOOKAH_LOUNGE in categories)
    )
    # A radius the person gave is never exceeded.
    first, *wider = (filters.radius_m,) if filters.radius_m else (DEFAULT_RADIUS_M, *WIDER_RADII_M)
    enough = 1 if filters.name_query else ENOUGH_RESULTS

    def ranked(radius_m: int) -> list[dict[str, Any]]:
        return _ranked(session, filters, categories, lat, lng, radius_m, applied, at)

    radius = first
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
    radius_m: int,
    applied: Sequence[Attribute],
    at: datetime,
) -> list[dict[str, Any]]:
    rows = find_nearby(session, lat, lng, radius_m, None, categories, filters.name_query)
    ranked = []
    for row in rows:
        status = open_status(row.opening_hours, at)
        if filters.open_now and status == "closed":
            continue
        score = score_place(
            distance_m=row.distance_m,
            radius_m=radius_m,
            attributes=row.attributes,
            requested=applied,
            open_now=filters.open_now,
            status=status,
        )
        extra = {"open_status": status, "score": score.points, "match_reasons": score.reasons}
        ranked.append(row._asdict() | extra)
    ranked.sort(key=lambda item: ranking_key(item["score"], item["distance_m"], item["id"]))
    return ranked
