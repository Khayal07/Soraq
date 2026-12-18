"""Small versions of the enrichment files for tests."""

import csv
from pathlib import Path
from typing import Any

VENUE = {
    "name": "Xurma",
    "address": "",
    "source_url": "https://example.com/xurma",
    "source_type": "venue catalog",
    "confidence": "medium",
    "also_mentions": "wifi",
    "notes": "",
    "checked_at": "2026-12-18",
}
LOUNGE = {
    "osm_type": "node",
    "osm_id": "1",
    "osm_url": "https://www.openstreetmap.org/node/1",
    "name": "Absheron Lounge",
    "current_category": "bar",
    "searched": "yes",
    "has_hookah": "unknown",
    "confidence": "",
    "source_url": "",
    "evidence": "No relevant web result.",
    "lead": "",
    "checked_at": "2026-12-18",
}
MATCH = {
    "venue_name": "Xurma",
    "osm_type": "node",
    "osm_id": "1",
    "osm_name": "Xurma",
    "category": "bar",
    "score": "1.0",
    "status": "matched",
    "reason": "same name",
    "review": "",
}

VENUES_FILE = "web_hookah_venues.csv"
LOUNGES_FILE = "lounge_hookah_check.csv"
MATCHES_FILE = "hookah_matches.csv"
_TEMPLATES = {VENUES_FILE: VENUE, LOUNGES_FILE: LOUNGE, MATCHES_FILE: MATCH}


def write(folder: Path, file: str, *rows: dict[str, Any]) -> Path:
    """Write the rows, each filled up with default values. No rows: only the header."""
    template = _TEMPLATES[file]
    path = folder / file
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, template.keys())
        writer.writeheader()
        writer.writerows(template | row for row in rows)
    return path


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def edit(path: Path, line: int, **changes: str) -> None:
    """Change one row of a file by hand, as the reviewer does. `line` 0 is the first row."""
    rows = read(path)
    rows[line] |= changes
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
