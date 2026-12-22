"""Add Overture places to the database, next to the OSM ones.

Only rows of the source "overture" and the column `filled_contacts` are written, so the two imports
can run in any order and never undo each other's work.
"""

import csv
import io
import logging
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import batched
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import cast, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Place, PlaceCheck, PlaceFact
from app.services.categories import Category
from app.services.geo import Grid
from app.services.overpass import Line
from app.services.overture import Box, OverturePlace
from app.services.overture_matching import (
    KnownPlace,
    Match,
    Relation,
    comparable_names,
    find_matches,
    is_duplicate,
    phone_keys,
)
from app.services.overture_rules import categorize, default_pins, is_allowed, is_good_enough, pin

logger = logging.getLogger(__name__)

SOURCE = "overture"
_BATCH_SIZE = 500
_CONTACTS = ("phone", "website")
_NEW_KEY = 0  # places from the file have no database id yet
_NAME_TAGS = ("alt_name", "old_name", "short_name", "official_name", "brand")
_LANGUAGES = ("", ":az", ":ru", ":en")


class TooManyRemovedError(RuntimeError):
    pass


@dataclass(frozen=True)
class Candidate:
    place: OverturePlace
    category: Category


@dataclass
class Selection:
    """What to do with the Overture places of one release."""

    new: list[Candidate] = field(default_factory=list)
    same: list[tuple[Candidate, Match]] = field(default_factory=list)
    doubtful: list[tuple[Candidate, Match]] = field(default_factory=list)
    left_out: Counter[str] = field(default_factory=Counter)  # why, and how many


@dataclass(frozen=True)
class Changes:
    added: int
    updated: int
    removed: int
    kept: int  # gone from the selection, but checked by hand or with a stored fact
    phones_filled: int
    websites_filled: int


def bounding_box(raions: Iterable[Iterable[Line]]) -> Box:
    points = [point for lines in raions for line in lines for point in line]
    lngs, lats = zip(*points, strict=True)
    return min(lats), min(lngs), max(lats), max(lngs)


def keep_inside(
    session: Session, raions: Sequence[Sequence[Line]], places: Sequence[OverturePlace]
) -> list[OverturePlace]:
    """The places inside one of the raions. Their borders come in pieces, PostGIS joins them."""
    borders = [
        f"MULTILINESTRING({','.join(f'({_wkt(line)})' for line in lines)})" for lines in raions
    ]
    query = text(
        """
        WITH raion AS (
            SELECT ST_Subdivide(ST_BuildArea(ST_GeomFromText(border, 4326))) AS area
            FROM unnest(CAST(:borders AS text[])) AS border
        )
        SELECT DISTINCT position
        FROM unnest(CAST(:lngs AS float8[]), CAST(:lats AS float8[]))
             WITH ORDINALITY AS point(lng, lat, position)
        JOIN raion ON ST_Intersects(area, ST_SetSRID(ST_MakePoint(lng, lat), 4326))
        """
    )
    inside = session.scalars(
        query,
        {
            "borders": borders,
            "lngs": [place.lng for place in places],
            "lats": [place.lat for place in places],
        },
    )
    return [places[position - 1] for position in sorted(inside)]


def _wkt(line: Line) -> str:
    return ",".join(f"{lng} {lat}" for lng, lat in line)


def select_places(session: Session, places: Sequence[OverturePlace]) -> Selection:
    """Sort the places of a release into new ones, known ones and doubtful ones."""
    selection = Selection()
    pins = default_pins(places)
    candidates: list[Candidate] = []
    for place in places:
        category = categorize(place)
        if category is None:
            reason = "another kind of place"
        elif not is_allowed(place):
            reason = "licence or closed"
        elif not is_good_enough(place, category):
            reason = "low confidence"
        elif pin(place) in pins:
            reason = "default pin"
        else:
            candidates.append(Candidate(place, category))
            continue
        selection.left_out[reason] += 1

    osm = _known_places(session, Place.source == "osm")
    # Places that somebody checked stay, so a second entry for them is a duplicate.
    protected = _protected_ids(session)
    taken = _known_places(session, Place.id.in_(protected.values()))
    candidates.sort(
        key=lambda item: (item.place.id not in protected, -item.place.confidence, item.place.id)
    )
    for candidate in candidates:
        place = candidate.place
        names, phones = comparable_names(place.names), phone_keys(place.phone)
        if is_duplicate(place.point, names, phones, taken, protected.get(place.id, _NEW_KEY)):
            selection.left_out["duplicate"] += 1
            continue
        # Known places count too: a duplicate of a place that OSM has is not new either.
        taken.add(place.point, KnownPlace(-1, place.point, names, phones))
        matches = find_matches(place.point, names, phones, osm)
        if not matches:
            selection.new.append(candidate)
        elif matches[0].relation == Relation.SAME:
            selection.same.append((candidate, matches[0]))
        else:
            selection.doubtful.append((candidate, matches[0]))
    return selection


def _known_places(session: Session, condition: Any) -> Grid[KnownPlace]:  # noqa: ANN401
    point = cast(Place.geom, Geometry)
    query = select(
        Place.id,
        func.ST_Y(point),
        func.ST_X(point),
        Place.phone,
        Place.raw_tags,
        Place.name,
        Place.name_az,
        Place.name_ru,
        Place.name_en,
    ).where(condition)
    grid: Grid[KnownPlace] = Grid()
    for place_id, lat, lng, phone, tags, *names in session.execute(query):
        other_names = (tags.get(tag + language) for tag in _NAME_TAGS for language in _LANGUAGES)
        known = KnownPlace(
            key=place_id,
            point=(lat, lng),
            names=comparable_names(list(filter(None, (*names, *other_names)))),
            phones=phone_keys(phone),
        )
        grid.add(known.point, known)
    return grid


def _protected_ids(session: Session) -> dict[str, int]:
    """Overture places that a person checked or that have a stored fact: source id to id."""
    has_check = select(PlaceCheck.place_id).where(PlaceCheck.place_id == Place.id).exists()
    has_fact = select(PlaceFact.place_id).where(PlaceFact.place_id == Place.id).exists()
    query = select(Place.source_id, Place.id).where(
        Place.source == SOURCE, or_(has_check, has_fact)
    )
    return {source_id: place_id for source_id, place_id in session.execute(query)}


def save_places(session: Session, selection: Selection, *, force: bool = False) -> Changes:
    """Make the Overture places say the same as the selection. Does not commit."""
    stored = set(session.scalars(select(Place.source_id).where(Place.source == SOURCE)))
    protected = _protected_ids(session)
    wanted = {candidate.place.id for candidate in selection.new}
    gone = stored - wanted - protected.keys()
    if len(gone) * 2 > len(stored) and not force:
        raise TooManyRemovedError(
            f"This would remove {len(gone)} of {len(stored)} Overture places, so nothing was "
            "changed. If the release is complete and that is right, add --force."
        )
    kept = protected.keys() & (stored - wanted)
    known = {candidate.place.id for candidate, _ in (*selection.same, *selection.doubtful)}
    for source_id in sorted(kept & known):
        logger.warning("Kept overture/%s: it was checked by hand, but OSM has it too", source_id)

    for batch in batched(selection.new, _BATCH_SIZE):
        statement = insert(Place).values([_to_values(candidate) for candidate in batch])
        updates = {
            column: statement.excluded[column]
            for column in _to_values(batch[0])
            if column not in ("source", "source_id")
        }
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["source", "source_id"], set_=updates | {"updated_at": func.now()}
            )
        )
    session.execute(delete(Place).where(Place.source == SOURCE, Place.source_id.in_(gone)))
    phones, websites = _fill_contacts(session, selection.same)
    return Changes(
        added=len(wanted - stored),
        updated=len(wanted & stored),
        removed=len(gone),
        kept=len(kept),
        phones_filled=phones,
        websites_filled=websites,
    )


def _to_values(candidate: Candidate) -> dict[str, Any]:
    place = candidate.place
    return {
        "source": SOURCE,
        "source_id": place.id,
        "name": place.name,
        "name_az": place.name_az,
        "name_ru": place.name_ru,
        "name_en": place.name_en,
        "category": candidate.category.value,
        "raw_tags": {
            "type": place.type,
            "confidence": round(place.confidence, 3),
            "dataset": place.dataset,
            "license": place.license,
        },
        "geom": f"SRID=4326;POINT({place.lng} {place.lat})",
        "address": place.address,
        "phone": place.phone,
        "website": place.website,
    }


def _fill_contacts(session: Session, same: Iterable[tuple[Candidate, Match]]) -> tuple[int, int]:
    """Note the phone and website that OSM lacks. The OSM columns themselves stay as they are."""
    by_place: dict[int, list[tuple[Candidate, Match]]] = {}
    for candidate, match in same:
        by_place.setdefault(match.place.key, []).append((candidate, match))

    query = select(Place.id, Place.phone, Place.website, Place.filled_contacts).where(
        Place.source == "osm"
    )
    counts: Counter[str] = Counter()
    for place_id, phone, website, before in session.execute(query).all():
        own = {"phone": phone, "website": website}
        found = sorted(
            by_place.get(place_id, ()),
            key=lambda pair: (-pair[1].score, pair[1].distance_m, pair[0].place.id),
        )
        filled: dict[str, dict[str, str]] = {}
        for contact in _CONTACTS:
            giver = next((c.place for c, _ in found if getattr(c.place, contact)), None)
            if giver and not own[contact]:
                filled[contact] = {
                    "value": getattr(giver, contact),
                    "source": SOURCE,
                    "source_id": giver.id,
                }
        counts.update(filled.keys())
        if filled != before:
            session.execute(
                update(Place).where(Place.id == place_id).values(filled_contacts=filled)
            )
    return counts["phone"], counts["website"]


# fmt: off
DOUBTFUL_COLUMNS = (
    "overture_id", "overture_name", "category", "confidence", "address", "phone", "website",
    "place_id", "known_name", "distance_m", "score", "same_phone",
)
# fmt: on


def doubtful_csv(session: Session, selection: Selection) -> str:
    """The pairs that a person has to decide on, as a CSV file."""
    ids = {match.place.key for _, match in selection.doubtful}
    names = dict(session.execute(select(Place.id, Place.name).where(Place.id.in_(ids))).all())
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(DOUBTFUL_COLUMNS)
    for candidate, match in sorted(selection.doubtful, key=lambda pair: pair[0].place.id):
        place = candidate.place
        writer.writerow(
            [
                place.id,
                place.name,
                candidate.category.value,
                f"{place.confidence:.2f}",
                place.address,
                place.phone,
                place.website,
                match.place.key,
                names[match.place.key],
                round(match.distance_m),
                f"{match.score:.2f}",
                "yes" if match.same_phone else "no",
            ]
        )
    return stream.getvalue()
