"""What the Overture import changed, as a Markdown report."""

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import RowMapping, cast, func, select
from sqlalchemy.orm import Session

from app.models import Place, PlaceCheck
from app.services.categories import Category
from app.services.confirmation import confirm_row
from app.services.overture_import import Changes, Selection

# The OSM node of the station
METRO_28_MAY = (40.3798619, 49.8486359)
NEAR_M = 1000


def build_overture_report(
    session: Session, release: str, selection: Selection, changes: Changes, at: datetime
) -> str:
    lat, lng = METRO_28_MAY
    station = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
    query = (
        select(
            Place.category,
            Place.source,
            Place.source_updated_at,
            Place.phone,
            Place.filled_contacts,
            PlaceCheck.status.label("check_status"),
            PlaceCheck.checked_at,
            func.ST_DWithin(Place.geom, station, NEAR_M).label("is_near"),
        )
        .outerjoin(PlaceCheck, PlaceCheck.place_id == Place.id)
        .where(func.coalesce(PlaceCheck.status, "") != "closed")
    )
    places = session.execute(query).mappings().all()
    osm = [place for place in places if place["source"] == "osm"]
    used = [*selection.new, *(candidate for candidate, _ in selection.same)]
    # Every one of them needs its line in DATA_LICENSES.md and on the credits page.
    datasets = sorted({f"{item.place.dataset} ({item.place.license})" for item in used})
    with_phone = sum(place["phone"] is not None for place in osm)
    return "\n".join(
        [
            "# Data report: OpenStreetMap and Overture",
            "",
            f"- Overture release: {release}",
            f"- Written on: {at.date()}",
            "- Sources: © OpenStreetMap contributors, ODbL; Overture Maps Foundation, see "
            "[DATA_LICENSES.md](../DATA_LICENSES.md)",
            f"- Overture's own sources in use: {', '.join(datasets) or 'none'}",
            "- Places that a person found closed are not counted",
            "",
            "## Baku",
            "",
            *_category_table(places, at),
            "",
            "## Within 1 km of the 28 May metro station",
            "",
            *_category_table([place for place in places if place["is_near"]], at),
            "",
            "## What the import did",
            "",
            "| Overture places | Count |",
            "|---|---:|",
            f"| Imported as new places | {len(selection.new)} |",
            f"| Already known from OpenStreetMap | {len(selection.same)} |",
            f"| Doubtful, not imported | {len(selection.doubtful)} |",
            *(
                f"| Left out: {reason} | {count} |"
                for reason, count in sorted(selection.left_out.items())
            ),
            f"| Not in this release or no longer good enough, removed | {changes.removed} |",
            f"| The same, but kept because of a hand check or a fact | {changes.kept} |",
            "",
            "## Contacts of OpenStreetMap places",
            "",
            "| | Before | Gained from Overture |",
            "|---|---:|---:|",
            f"| Phone | {with_phone} | {changes.phones_filled} |",
            f"| Website or social page | {_websites(session)} | {changes.websites_filled} |",
            "",
        ]
    )


def _websites(session: Session) -> int:
    query = select(func.count()).where(Place.source == "osm", Place.website.is_not(None))
    return session.scalar(query) or 0


def _category_table(places: Sequence[RowMapping], at: datetime) -> list[str]:
    lines = [
        "| Category | Before (OSM) | From Overture | After | Confirmed by hand |"
        " Edited in OSM lately | Unconfirmed |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for category in Category:
        members = [place for place in places if place["category"] == category.value]
        lines.append(f"| {category.value} | {_cells(members, at)} |")
    lines.append(f"| **All** | {_cells(places, at)} |")
    return lines


def _cells(places: Iterable[Any], at: datetime) -> str:
    places = list(places)
    sources = Counter(place["source"] for place in places)
    evidence = Counter(confirm_row(place, at).confirmed_by for place in places)
    counts = (
        sources["osm"],
        sources["overture"],
        len(places),
        evidence["hand_check"],
        evidence["osm_edit"],
        evidence[None],
    )
    return " | ".join(map(str, counts))
