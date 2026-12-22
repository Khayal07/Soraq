"""Hand checks: whether a place is still there, seen by a person."""

import csv
import io
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Row, delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Place, PlaceCheck
from app.services.categories import Category
from app.services.confirmation import confirm_row
from app.services.enrichment_files import (
    CHECK_HELP_COLUMNS,
    CHECKS_FILE,
    CheckRow,
    EnrichmentError,
)
from app.services.places import find_nearby


@dataclass(frozen=True)
class CheckCounts:
    open: int
    closed: int
    removed: int  # checks that are no longer in the file
    not_checked: int  # rows without a status


def save_checks(session: Session, rows: Mapping[int, CheckRow]) -> CheckCounts:
    """Make the stored checks say the same as the file. `rows` are by line. Does not commit."""
    checks = {line: row for line, row in rows.items() if row.status}
    # Rows that nobody has filled in yet may name a place that is gone by now.
    query = select(Place.source, Place.source_id, Place.id).where(
        tuple_(Place.source, Place.source_id).in_([row.key for row in checks.values()])
    )
    ids = {(source, source_id): place_id for source, source_id, place_id in session.execute(query)}
    unknown = [
        f"{CHECKS_FILE}, line {line}: there is no place {row.source} {row.source_id} ({row.name})"
        for line, row in checks.items()
        if row.key not in ids
    ]
    if unknown:
        raise EnrichmentError("\n".join(unknown))

    gone = delete(PlaceCheck).where(PlaceCheck.place_id.not_in(ids.values()))
    removed = len(session.scalars(gone.returning(PlaceCheck.place_id)).all())
    if checks:
        statement = insert(PlaceCheck).values(
            [
                {
                    "place_id": ids[row.key],
                    "status": row.status,
                    "checked_at": row.checked_at,
                    "note": row.note,
                }
                for row in checks.values()
            ]
        )
        columns = ("status", "checked_at", "note")
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["place_id"],
                set_={column: statement.excluded[column] for column in columns},
            )
        )
    statuses = [row.status for row in checks.values()]
    return CheckCounts(
        open=statuses.count("open"),
        closed=statuses.count("closed"),
        removed=removed,
        not_checked=len(rows) - len(checks),
    )


def find_unchecked(
    session: Session, lat: float, lng: float, radius_m: int, category: Category | None, at: datetime
) -> list[Row[Any]]:
    """Places without a valid hand check: the unconfirmed ones first, each group closest first."""
    rows = find_nearby(session, lat, lng, radius_m, None, [category] if category else [])
    evidence = [(confirm_row(row._mapping, at), row) for row in rows]
    unchecked = [item for item in evidence if item[0].confirmed_by != "hand_check"]
    return [row for _, row in sorted(unchecked, key=lambda item: item[0].confirmed)]


def unchecked_csv(rows: list[Row[Any]]) -> str:
    """In the format of place_checks.csv, with columns that help to find the place."""
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow([*CheckRow.model_fields, *CHECK_HELP_COLUMNS])
    for row in rows:
        link = f"https://www.google.com/maps/search/?api=1&query={row.lat:.6f},{row.lng:.6f}"
        check = (row.source, row.source_id, row.name, "", "", "")
        help_cells = (row.address, row.phone, row.website, round(row.distance_m), link)
        writer.writerow([*check, *help_cells])
    return stream.getvalue()
