"""Facts about places from outside OSM: which venue is which place, and what is known about it."""

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.models import Place, PlaceFact
from app.services.enrichment_files import (
    MATCHES_FILE,
    VENUES_FILE,
    Confidence,
    EnrichmentError,
    LoungeCheck,
    MatchRow,
    Venue,
)
from app.services.enrichment_matching import MatchStatus, OsmPlace, match_venue
from app.services.filters import Attribute

logger = logging.getLogger(__name__)

# Added to the reason of an ambiguous candidate, to help the reviewer.
SAME_STREET_NOTE = "; this one is on the same street"


def load_osm_places(session: Session) -> list[OsmPlace]:
    columns = (Place.osm_type, Place.osm_id, Place.name, Place.category)
    names = (Place.name, Place.name_az, Place.name_ru, Place.name_en)
    street = Place.raw_tags["addr:street"].astext
    query = select(*columns, street, *names).where(Place.source == "osm").order_by(Place.id)
    return [
        OsmPlace(osm_type, osm_id, name, category, tuple(filter(None, names)), street)
        for osm_type, osm_id, name, category, street, *names in session.execute(query)
    ]


def build_match_rows(
    venues: Iterable[Venue], places: Sequence[OsmPlace], previous: Iterable[MatchRow]
) -> list[MatchRow]:
    """One row per candidate. Reviews from the previous rows are kept, or it refuses to go on."""
    rows: list[MatchRow] = []
    for venue in venues:
        match = match_venue(venue.name, venue.address, places)
        if not match.candidates:
            rows.append(MatchRow(venue_name=venue.name, status=match.status, reason=match.reason))
        for item in match.candidates:
            hint = match.status == MatchStatus.AMBIGUOUS and item.same_street
            row = MatchRow(
                venue_name=venue.name,
                osm_type=item.place.osm_type,
                osm_id=item.place.osm_id,
                osm_name=item.place.name,
                category=item.place.category,
                score=item.score,
                status=match.status,
                reason=match.reason + (SAME_STREET_NOTE if hint else ""),
            )
            rows.append(row)

    by_key = {row.key: row for row in rows}
    reviewed = [row for row in previous if row.review]
    lost = [row for row in reviewed if row.key not in by_key]
    if lost:
        listed = ", ".join(row.label for row in lost)
        raise EnrichmentError(
            f"These reviewed rows are no longer candidates: {listed}. Nothing was written. "
            "Clear their review column if that is right."
        )
    for row in reviewed:
        by_key[row.key].review = row.review
    return rows


OsmKey = tuple[str, int]
_CONFIDENCE_ORDER: dict[Confidence, int] = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class FactValues:
    value: bool
    source_url: str
    source_type: str | None
    confidence: Confidence
    checked_at: date
    method: str


@dataclass
class Changes:
    added: int = 0
    updated: int = 0
    removed: int = 0
    unchanged: int = 0


def collect_hookah_facts(
    venues: Iterable[Venue], matches: Iterable[MatchRow], lounges: Iterable[LoungeCheck]
) -> dict[OsmKey, FactValues]:
    """The facts that the files support: clear or accepted matches, and lounges with an answer."""
    by_name = {venue.name: venue for venue in venues}
    matches = list(matches)
    found: defaultdict[OsmKey, list[FactValues]] = defaultdict(list)
    for row in matches:
        venue = by_name.get(row.venue_name)
        if venue is None:
            raise EnrichmentError(
                f"{MATCHES_FILE}: {VENUES_FILE} has no venue called {row.venue_name}. "
                "Run scripts.match_enrichment again."
            )
        clear = row.status == MatchStatus.MATCHED and row.review != "reject"
        if row.osm_type and row.osm_id is not None and (clear or row.review == "accept"):
            found[row.osm_type, row.osm_id].append(
                FactValues(
                    value=True,
                    source_url=venue.source_url,
                    source_type=venue.source_type,
                    confidence=venue.confidence,
                    checked_at=venue.checked_at,
                    method="web_catalog",
                )
            )
    # Without this, a cut-off file would remove facts and a new venue would be forgotten.
    without_row = by_name.keys() - {row.venue_name for row in matches}
    if without_row:
        raise EnrichmentError(
            f"{MATCHES_FILE} has no row for {', '.join(sorted(without_row))}. "
            "Run scripts.match_enrichment again."
        )
    for lounge in lounges:
        if lounge.has_hookah != "unknown" and lounge.source_url and lounge.confidence:
            found[lounge.osm_type, lounge.osm_id].append(
                FactValues(
                    value=lounge.has_hookah == "yes",
                    source_url=lounge.source_url,
                    source_type=None,
                    confidence=lounge.confidence,
                    checked_at=lounge.checked_at,
                    method="manual",
                )
            )
    return {key: _most_reliable(key, facts) for key, facts in found.items()}


def _most_reliable(key: OsmKey, facts: Sequence[FactValues]) -> FactValues:
    best = max(facts, key=lambda fact: (_CONFIDENCE_ORDER[fact.confidence], fact.checked_at))
    if len({fact.value for fact in facts}) > 1:
        logger.warning("Sources disagree about %s/%d, kept %s", *key, best.source_url)
    return best


def save_hookah_facts(session: Session, facts: dict[OsmKey, FactValues]) -> Changes:
    """Make the table say the same as the files, also when a fact is gone. Does not commit."""
    osm_key = tuple_(Place.osm_type, Place.osm_id)
    ids: dict[OsmKey, int] = {
        (osm_type, osm_id): place_id
        for place_id, osm_type, osm_id in session.execute(
            select(Place.id, Place.osm_type, Place.osm_id).where(osm_key.in_(facts))
        )
    }
    for osm_type, osm_id in facts.keys() - ids.keys():
        logger.warning("Skipped %s/%d: not in the database", osm_type, osm_id)

    query = select(PlaceFact).where(PlaceFact.attribute == Attribute.HOOKAH.value)
    stored = {fact.place_id: fact for fact in session.scalars(query)}
    changes = Changes()
    for key, place_id in ids.items():
        values = asdict(facts[key])
        fact = stored.pop(place_id, None)
        if fact is None:
            session.add(PlaceFact(place_id=place_id, attribute=Attribute.HOOKAH.value, **values))
            changes.added += 1
        elif any(getattr(fact, name) != value for name, value in values.items()):
            for name, value in values.items():
                setattr(fact, name, value)
            changes.updated += 1
        else:
            changes.unchanged += 1
    for fact in stored.values():
        session.delete(fact)
        changes.removed += 1
    return changes
