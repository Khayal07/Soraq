"""Facts about places from outside OSM: which venue is which place, and what is known about it."""

from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Place
from app.services.enrichment_files import EnrichmentError, MatchRow, Venue
from app.services.enrichment_matching import MatchStatus, OsmPlace, match_venue

# Added to the reason of an ambiguous candidate, to help the reviewer.
SAME_STREET_NOTE = "; this one is on the same street"


def load_osm_places(session: Session) -> list[OsmPlace]:
    columns = (Place.osm_type, Place.osm_id, Place.name, Place.category)
    names = (Place.name, Place.name_az, Place.name_ru, Place.name_en)
    street = Place.raw_tags["addr:street"].astext
    query = select(*columns, street, *names).order_by(Place.id)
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
        listed = ", ".join(f"{row.venue_name} -> {row.osm_type}/{row.osm_id}" for row in lost)
        raise EnrichmentError(
            f"These reviewed rows are no longer candidates: {listed}. Nothing was written. "
            "Clear their review column if that is right."
        )
    for row in reviewed:
        by_key[row.key].review = row.review
    return rows
