from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Place
from app.services.categories import NAME_KEYS, Category, CategorySource, classify, normalize
from app.services.overpass import Area

_BATCH_SIZE = 500


@dataclass(frozen=True)
class PlaceRow:
    osm_type: str
    osm_id: int
    name: str | None
    name_az: str | None
    name_ru: str | None
    name_en: str | None
    category: Category
    category_source: CategorySource
    raw_tags: dict[str, str]
    lat: float
    lng: float
    address: str | None
    opening_hours: str | None
    phone: str | None
    website: str | None


def parse_elements(elements: Iterable[Mapping[str, Any]]) -> tuple[list[PlaceRow], int]:
    """Turn Overpass elements into rows. Also returns how many had no coordinates."""
    rows: dict[tuple[str, int], PlaceRow] = {}
    skipped = 0
    for element in elements:
        if element["type"] not in ("node", "way"):
            continue
        position = element.get("center", element)  # ways carry their position in "center"
        if "lat" not in position or "lon" not in position:
            skipped += 1
            continue
        row = _to_row(element, position["lat"], position["lon"])
        rows[row.osm_type, row.osm_id] = row
    return list(rows.values()), skipped


def _to_row(element: Mapping[str, Any], lat: float, lng: float) -> PlaceRow:
    tags: dict[str, str] = element["tags"]
    category, source = classify(tags)
    return PlaceRow(
        osm_type=element["type"],
        osm_id=element["id"],
        name=_first(tags, "name", "name:az", "name:en", "name:ru"),
        name_az=tags.get("name:az"),
        name_ru=tags.get("name:ru"),
        name_en=tags.get("name:en"),
        category=category,
        category_source=source,
        raw_tags=tags,
        lat=lat,
        lng=lng,
        address=_address(tags),
        opening_hours=tags.get("opening_hours"),
        phone=_first(tags, "phone", "contact:phone", "contact:mobile"),
        website=_first(tags, "website", "contact:website", "url"),
    )


def _first(tags: Mapping[str, str], *keys: str) -> str | None:
    return next((tags[key] for key in keys if tags.get(key)), None)


def _address(tags: Mapping[str, str]) -> str | None:
    if full := tags.get("addr:full"):
        return full
    street = tags.get("addr:street")
    if not street:
        return None  # a city or a house number alone does not help anyone find the place
    line = " ".join(filter(None, (street, tags.get("addr:housenumber"))))
    return ", ".join(filter(None, (line, tags.get("addr:city"))))


def upsert_places(session: Session, rows: Sequence[PlaceRow]) -> None:
    """Insert new places and update known ones, matched by OSM type and id. Does not commit."""
    for batch in batched(rows, _BATCH_SIZE):
        statement = insert(Place).values([_to_values(row) for row in batch])
        updates = {
            column: statement.excluded[column]
            for column in _to_values(batch[0])
            if column not in ("osm_type", "osm_id")
        }
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["osm_type", "osm_id"], set_=updates | {"updated_at": func.now()}
            )
        )


def _to_values(row: PlaceRow) -> dict[str, Any]:
    return {
        "osm_type": row.osm_type,
        "osm_id": row.osm_id,
        "name": row.name,
        "name_az": row.name_az,
        "name_ru": row.name_ru,
        "name_en": row.name_en,
        "category": row.category.value,
        "raw_tags": row.raw_tags,
        "geom": f"SRID=4326;POINT({row.lng} {row.lat})",
        "address": row.address,
        "opening_hours": row.opening_hours,
        "phone": row.phone,
        "website": row.website,
    }


_AREA_LABELS: dict[Area, str] = {
    "raions": "the 12 raions of Baku",
    "bbox": "fallback bounding box (approximate, includes places outside Baku)",
}


def build_report(
    rows: Sequence[PlaceRow], *, area: Area, data_timestamp: str | None, skipped: int
) -> str:
    """Describe in Markdown how much usable data there is, overall and per category."""
    total = len(rows)

    def line(label: str, count: int) -> str:
        return f"| {label} | {count} | {_percent(count, total)} |"

    lines = [
        "# OSM data report: Baku",
        "",
        f"- Area: {_AREA_LABELS[area]}",
        f"- OSM data as of: {data_timestamp or 'unknown'}",
        f"- Skipped, no coordinates: {skipped}",
        "- Source: © OpenStreetMap contributors, ODbL",
        "",
        "## Totals",
        "",
        "| | Count | Share |",
        "|---|---:|---:|",
        line("Places", total),
        line("With a `name` tag", sum("name" in row.raw_tags for row in rows)),
        line("With a name in any language", sum(row.name is not None for row in rows)),
        line("With `opening_hours`", sum(row.opening_hours is not None for row in rows)),
        line("Category from tags", sum(row.category_source == "tags" for row in rows)),
        line("Category from name matching", sum(row.category_source == "name" for row in rows)),
        "",
        "## By category",
        "",
        '"Named" means a name in any language.',
        "",
        "| Category | Places | Named | `opening_hours` | From tags | From name |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    by_category = {
        category: [row for row in rows if row.category == category] for category in Category
    }
    for category, members in sorted(by_category.items(), key=lambda item: -len(item[1])):
        count = len(members)
        named = _percent(sum(row.name is not None for row in members), count)
        hours = _percent(sum(row.opening_hours is not None for row in members), count)
        from_tags = sum(row.category_source == "tags" for row in members)
        lines.append(
            f"| {category} | {count} | {named} | {hours} | {from_tags} | {count - from_tags} |"
        )
    return "\n".join([*lines, "", *_lounge_review(rows)]) + "\n"


def _lounge_review(rows: Sequence[PlaceRow]) -> list[str]:
    """List places with "lounge" in the name that nothing else marks as a hookah lounge."""
    lounges = [
        row
        for row in rows
        if row.category not in (Category.HOOKAH_LOUNGE, Category.CHAYXANA)
        and _lounge_name(row) is not None
    ]
    lines = [
        '## "Lounge" places to review',
        "",
        f'{len(lounges)} places have "lounge" in their name and nothing else that points to',
        "hookah. They keep the category given by the other rules. Check by hand which serve it.",
        "",
        "| Name | Category now | OSM id |",
        "|---|---|---|",
    ]
    for row in sorted(lounges, key=lambda row: (row.category, normalize(row.name or ""))):
        osm_id = f"{row.osm_type}/{row.osm_id}"
        link = f"[{osm_id}](https://www.openstreetmap.org/{osm_id})"
        name, matched = row.name or "-", _lounge_name(row)
        label = name if name == matched else f"{name} ({matched})"
        lines.append(f"| {_escape(label)} | {row.category} | {link} |")
    return lines


def _lounge_name(row: PlaceRow) -> str | None:
    """The name that contains "lounge"; it may be a translation rather than the main name."""
    names = [row.name, *(row.raw_tags.get(key) for key in NAME_KEYS)]
    return next((name for name in names if name and "lounge" in normalize(name)), None)


def _percent(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "-"


def _escape(text: str) -> str:
    """Keep names from breaking the Markdown table."""
    return text.replace("\\", "\\\\").replace("|", "\\|")
