"""The CSV files in data/enrichment. People edit them by hand, so every problem names its line."""

import csv
import io
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from app.config import REPO_ROOT
from app.services.enrichment_matching import MatchStatus

ENRICHMENT_DIR = REPO_ROOT / "data" / "enrichment"
VENUES_FILE = "web_hookah_venues.csv"
LOUNGES_FILE = "lounge_hookah_check.csv"
MATCHES_FILE = "hookah_matches.csv"
CHECKS_FILE = "place_checks.csv"
# What scripts/list_unchecked.py adds to the columns of CHECKS_FILE to help the person who checks
CHECK_HELP_COLUMNS = ("address", "phone", "website", "distance_m", "map_link")

Confidence = Literal["high", "medium", "low"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^https?://\S+$")]
OsmType = Literal["node", "way"]
Score = Annotated[float, Field(ge=0, le=1)]
BlankIsNone = BeforeValidator(lambda value: None if value == "" else value)
Lowercase = BeforeValidator(lambda value: value.strip().lower())


def _iso_date(value: str) -> date | None:
    text = value.strip()
    if not text:
        return None
    try:
        if len(text) == len("2026-12-22"):
            return date.fromisoformat(text)
    except ValueError:
        pass
    raise ValueError(f"{text!r} is not a date like 2026-12-22")


class EnrichmentError(Exception):
    """A file can't be used as it is. The message says what to fix."""


class Venue(BaseModel):
    """A venue that offers hookah according to a web page."""

    name: Text
    address: str
    source_url: Url
    source_type: Text
    confidence: Confidence
    checked_at: date


class LoungeCheck(BaseModel):
    """The answer for one OSM place, looked up by hand."""

    osm_type: OsmType
    osm_id: int
    name: str
    has_hookah: Annotated[Literal["yes", "no", "unknown"], Lowercase]
    confidence: Annotated[Confidence | None, BlankIsNone]
    source_url: Annotated[Url | None, BlankIsNone]
    checked_at: date

    @model_validator(mode="after")
    def _answers_need_a_source(self) -> Self:
        if self.has_hookah != "unknown" and not (self.source_url and self.confidence):
            raise ValueError("a yes or no needs source_url and confidence")
        return self


class MatchRow(BaseModel):
    """One candidate place for a venue. A venue without candidates has one row without a place."""

    venue_name: Text
    osm_type: Annotated[OsmType | None, BlankIsNone] = None
    osm_id: Annotated[int | None, BlankIsNone] = None
    osm_name: Annotated[str | None, BlankIsNone] = None
    category: Annotated[str | None, BlankIsNone] = None
    score: Annotated[Score | None, BlankIsNone] = None
    status: MatchStatus
    reason: str
    review: Annotated[Literal["", "accept", "reject"], Lowercase] = ""

    @model_validator(mode="after")
    def _only_places_can_be_accepted(self) -> Self:
        has_place = self.osm_type is not None and self.osm_id is not None
        if not has_place and (self.review == "accept" or self.status != MatchStatus.NO_MATCH):
            raise ValueError("osm_type and osm_id are missing")
        return self

    @property
    def key(self) -> tuple[str, str | None, int | None]:
        return self.venue_name, self.osm_type, self.osm_id

    @property
    def label(self) -> str:
        return f"{self.venue_name} -> {self.osm_type}/{self.osm_id}"


class CheckRow(BaseModel):
    """What a person found out about one place. Without a status nobody has checked it yet."""

    source: Annotated[Literal["osm", "overture"], Lowercase]
    source_id: Text
    name: str
    status: Annotated[Literal["open", "closed"] | None, BlankIsNone, Lowercase]
    checked_at: Annotated[date | None, BeforeValidator(_iso_date)]
    note: Annotated[str | None, BlankIsNone]

    @model_validator(mode="after")
    def _status_and_date_belong_together(self) -> Self:
        if (self.status is None) != (self.checked_at is None):
            raise ValueError("status and checked_at must both be filled in, or both be empty")
        return self

    @property
    def key(self) -> tuple[str, str]:
        return self.source, self.source_id


def read_venues(path: Path) -> list[Venue]:
    venues = _read(path, Venue)
    # Matches refer to venues by name.
    counts = Counter(venue.name for venue in venues)
    repeated = [name for name, count in counts.items() if count > 1]
    if repeated:
        raise EnrichmentError(f"{path.name}: more than one venue is called {', '.join(repeated)}")
    return venues


def read_lounges(path: Path) -> list[LoungeCheck]:
    return _read(path, LoungeCheck)


def read_matches(path: Path) -> list[MatchRow]:
    rows = _read(path, MatchRow)
    # Two rows could carry opposite reviews.
    counts = Counter(row.key for row in rows)
    repeated = {row.label: None for row in rows if counts[row.key] > 1}
    if repeated:
        raise EnrichmentError(f"{path.name}: more than one row for {', '.join(repeated)}")
    return rows


def read_checks(path: Path, today: date) -> dict[int, CheckRow]:
    """The rows by line number, also those without a status."""
    rows = dict(_read_lines(path, CheckRow, len(CHECK_HELP_COLUMNS)))
    first_lines: dict[tuple[str, str], int] = {}
    for line, row in rows.items():
        if row.status is None:
            continue
        if row.checked_at and row.checked_at > today:
            raise EnrichmentError(f"{path.name}, line {line}: {row.checked_at} is in the future")
        first = first_lines.setdefault(row.key, line)
        if first != line:
            raise EnrichmentError(
                f"{path.name}, line {line}: {row.source} {row.source_id} is already on line {first}"
            )
    return rows


def write_matches(path: Path, rows: Sequence[MatchRow]) -> None:
    text = io.StringIO()
    writer = csv.DictWriter(text, MatchRow.model_fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(row.model_dump() for row in rows)
    write_text(path, text.getvalue())


def write_text(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:
        raise EnrichmentError(
            f"Can't write {path}: {error.strerror}. Is it open in another program?"
        ) from None


def read_text(path: Path) -> str:
    """The text of an optional file, empty if it doesn't exist."""
    try:
        return path.read_text("utf-8-sig") if path.exists() else ""
    except UnicodeDecodeError:
        raise EnrichmentError(f"{path.name}: not UTF-8") from None


def _read[Row: BaseModel](path: Path, model: type[Row]) -> list[Row]:
    return [row for _, row in _read_lines(path, model)]


def _read_lines[Row: BaseModel](
    path: Path, model: type[Row], help_cells: int = 0
) -> list[tuple[int, Row]]:
    """Each row with its line number. Exactly `help_cells` cells may follow the last column."""
    try:
        # utf-8-sig: Excel may add a byte order mark
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            missing = [name for name in model.model_fields if name not in (reader.fieldnames or [])]
            if missing:
                raise EnrichmentError(
                    f"{path.name}: no column {', '.join(missing)}. "
                    "The columns must be separated by commas."
                )
            rows = []
            for values in reader:
                if len(values.get(None, ())) == help_cells:
                    values.pop(None, None)
                if any(cell and cell.strip() for cell in values.values() if isinstance(cell, str)):
                    rows.append((reader.line_num, _parse(path, reader.line_num, values, model)))
            return rows
    except FileNotFoundError:
        raise EnrichmentError(f"{path} doesn't exist") from None
    except UnicodeDecodeError:
        raise EnrichmentError(f"{path.name}: not UTF-8. Save it as 'CSV UTF-8'.") from None


def _parse[Row: BaseModel](
    path: Path, line: int, values: dict[str | None, Any], model: type[Row]
) -> Row:
    # DictReader puts the cells after the last column under None.
    surplus = [cell for cell in values.get(None, []) if cell.strip()]
    if surplus:
        raise EnrichmentError(f"{path.name}, line {line}: one comma too many before {surplus}")
    try:
        # A short line leaves its last columns out.
        return model.model_validate({key: value or "" for key, value in values.items() if key})
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}".removeprefix(": ")
            for item in error.errors()
        )
        raise EnrichmentError(f"{path.name}, line {line}: {problems}") from None
