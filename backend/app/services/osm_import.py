import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from itertools import batched
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Place
from app.services.categories import (
    NAME_KEYS,
    TEA_WORD,
    Category,
    CategorySource,
    classify,
    is_chayxana_by_tea_word_only,
    normalize,
)
from app.services.filters import Attribute
from app.services.opening_hours import BAKU, parse_hours
from app.services.overpass import Area
from app.services.place_attributes import OSM_ATTRIBUTES, derive_attributes

_BATCH_SIZE = 500
_LOUNGE = re.compile("lounge")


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
    attributes: dict[Attribute, bool]
    edited_at: datetime | None  # the last edit in OSM


def parse_elements(
    elements: Iterable[Mapping[str, Any]], week_start: date | None = None
) -> tuple[list[PlaceRow], int]:
    """Turn Overpass elements into rows. Also returns how many had no coordinates.

    `late_night` is decided on the 7 days from `week_start`, by default from today in Baku.
    """
    week_start = week_start or datetime.now(BAKU).date()
    rows: dict[tuple[str, int], PlaceRow] = {}
    skipped = 0
    for element in elements:
        if element["type"] not in ("node", "way"):
            continue
        position = element.get("center", element)  # ways carry their position in "center"
        if "lat" not in position or "lon" not in position:
            skipped += 1
            continue
        row = _to_row(element, position["lat"], position["lon"], week_start)
        rows[row.osm_type, row.osm_id] = row
    return list(rows.values()), skipped


def _to_row(element: Mapping[str, Any], lat: float, lng: float, week_start: date) -> PlaceRow:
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
        attributes=derive_attributes(tags, week_start),
        edited_at=datetime.fromisoformat(element["timestamp"]) if "timestamp" in element else None,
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
    """Insert new places and update known ones, matched by OSM type and id. Does not commit.

    Places from other sources and `filled_contacts` are not touched.
    """
    for batch in batched(rows, _BATCH_SIZE):
        statement = insert(Place).values([_to_values(row) for row in batch])
        updates = {
            column: statement.excluded[column]
            for column in _to_values(batch[0])
            if column not in ("source", "source_id", "osm_type", "osm_id")
        }
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["source", "source_id"], set_=updates | {"updated_at": func.now()}
            )
        )


def _to_values(row: PlaceRow) -> dict[str, Any]:
    return {
        "source": "osm",
        "source_id": f"{row.osm_type}/{row.osm_id}",
        "source_updated_at": row.edited_at,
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
        "attributes": {attribute.value: value for attribute, value in row.attributes.items()},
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
    return "\n".join([*lines, "", *_review_section(rows)]) + "\n"


def _review_section(rows: Sequence[PlaceRow]) -> list[str]:
    """List the places whose category rests on a weak hint in the name, to be checked by hand."""
    lounges = [
        row
        for row in rows
        if row.category not in (Category.HOOKAH_LOUNGE, Category.CHAYXANA)
        and _matching_name(row, _LOUNGE) is not None
    ]
    tea_words = [row for row in rows if is_chayxana_by_tea_word_only(row.raw_tags)]
    return [
        "## Places to review",
        "",
        '### "Lounge" in the name',
        "",
        f"{len(lounges)} places. Nothing else points to hookah, so the other rules apply.",
        "Check which ones serve hookah.",
        "",
        *_review_table(lounges, _LOUNGE),
        "",
        '### "Çay" as a separate word in the name',
        "",
        f"{len(tea_words)} places. These cafes count as chayxana only because of this word.",
        "Check which ones are not.",
        "",
        *_review_table(tea_words, TEA_WORD),
    ]


def _review_table(rows: Sequence[PlaceRow], pattern: re.Pattern[str]) -> list[str]:
    lines = ["| Name | Category now | OSM id |", "|---|---|---|"]
    for row in sorted(rows, key=lambda row: (row.category, normalize(row.name or ""))):
        osm_id = f"{row.osm_type}/{row.osm_id}"
        link = f"[{osm_id}](https://www.openstreetmap.org/{osm_id})"
        name, matched = row.name or "-", _matching_name(row, pattern)
        label = name if name == matched else f"{name} ({matched})"
        lines.append(f"| {escape_cell(label)} | {row.category} | {link} |")
    return lines


def _matching_name(row: PlaceRow, pattern: re.Pattern[str]) -> str | None:
    """The name that matches; it may be a translation rather than the main name."""
    names = [row.name, *(row.raw_tags.get(key) for key in NAME_KEYS)]
    return next((name for name in names if name and pattern.search(normalize(name))), None)


_ATTRIBUTE_SOURCES = {
    Attribute.WIFI: "`internet_access`",
    Attribute.OUTDOOR_SEATING: "`outdoor_seating`",
    Attribute.DESSERTS: "`cuisine`: cake, dessert, ice_cream, confectionery, pastry",
    Attribute.LATE_NIGHT: "`opening_hours`: open between 00:00 and 05:00",
}


def build_attribute_report(rows: Sequence[PlaceRow]) -> str:
    """Describe in Markdown how many places have each attribute from their tags."""
    total = len(rows)

    def share(count: int) -> str:
        return f"{count} ({_percent(count, total)})"

    lines = [
        "# Attribute data report: Baku",
        "",
        "Attributes computed from OSM tags at import. A missing tag means unknown, never no.",
        "",
        f"- Places: {total}",
        "- Source: © OpenStreetMap contributors, ODbL",
        "",
        "## Attributes",
        "",
        "| Attribute | From | Yes | No | Unknown |",
        "|---|---|---:|---:|---:|",
    ]
    for attribute in OSM_ATTRIBUTES:
        values = [row.attributes.get(attribute) for row in rows]
        yes, no = values.count(True), values.count(False)
        lines.append(
            f"| {attribute} | {_ATTRIBUTE_SOURCES[attribute]} | {share(yes)} | {share(no)} "
            f"| {share(total - yes - no)} |"
        )

    lines += [
        "",
        "Places with the attribute, by category:",
        "",
        "| Category | Places | " + " | ".join(OSM_ATTRIBUTES) + " |",
        "|---|---:|" + "---:|" * len(OSM_ATTRIBUTES),
    ]
    by_category = Counter(row.category for row in rows)
    for category, count in by_category.most_common():
        members = [row for row in rows if row.category == category]
        cells = [
            str(sum(row.attributes.get(attribute) is True for row in members))
            for attribute in OSM_ATTRIBUTES
        ]
        lines.append(f"| {category} | {count} | " + " | ".join(cells) + " |")

    hours = [row.opening_hours for row in rows if row.opening_hours]
    broken = Counter(text for text in hours if parse_hours(text) is None)
    lines += [
        "",
        "## Opening hours",
        "",
        "Every search result gets `open_status`: open, closed or unknown. Unknown is never treated",
        "as closed.",
        "",
        "| | Places | Share |",
        "|---|---:|---:|",
        f"| With `opening_hours` | {len(hours)} | {_percent(len(hours), total)} |",
        f"| Understood | {len(hours) - broken.total()} "
        f"| {_percent(len(hours) - broken.total(), total)} |",
        f"| Not understood, status unknown | {broken.total()} "
        f"| {_percent(broken.total(), total)} |",
        "",
        "Not understood:",
        "",
        *(
            f"- `{text.replace(chr(10), chr(92) + 'n')}` ({count})"
            for text, count in sorted(broken.items(), key=lambda item: (-item[1], item[0]))
        ),
    ]
    return "\n".join(lines) + "\n"


def _percent(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "-"


def escape_cell(text: str) -> str:
    """Keep names from breaking the Markdown table."""
    return text.replace("\\", "\\\\").replace("|", "\\|")
