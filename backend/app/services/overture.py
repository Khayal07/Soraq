"""Download the places of Overture Maps around Baku and read them.

This is the only module that needs DuckDB, and only when it runs: pip install -e ".[overture]"
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2

if TYPE_CHECKING:
    import duckdb

logger = logging.getLogger(__name__)

CATALOG_URL = "https://stac.overturemaps.org/catalog.json"
_PLACES = "s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
_COLUMNS = (
    "id, bbox, confidence, names, taxonomy, sources, phones, websites, socials, addresses,"
    " operating_status"
)

Box = tuple[float, float, float, float]  # south, west, north, east


class OvertureError(RuntimeError):
    pass


@dataclass(frozen=True)
class OverturePlace:
    id: str
    lat: float
    lng: float
    confidence: float
    name: str | None
    name_az: str | None
    name_ru: str | None
    name_en: str | None
    names: tuple[str, ...]  # in every language
    type: str | None  # such as "tea_room"
    groups: frozenset[str]  # the type and everything above it, such as "food_and_drink"
    dataset: str  # who the record comes from, such as "meta"
    license: str
    phone: str | None
    website: str | None  # the place's own site, or else a Facebook or Instagram page
    address: str | None
    operating_status: str | None

    @property
    def point(self) -> tuple[float, float]:
        return self.lat, self.lng


def latest_release(client: httpx2.Client) -> str:
    try:
        response = client.get(CATALOG_URL, timeout=30.0)
        response.raise_for_status()
        return str(response.json()["latest"])
    except (httpx2.HTTPError, ValueError, KeyError) as error:
        raise OvertureError(
            f"Can't find out the newest release ({error!r}). "
            "Try again later, or name a downloaded one with --release."
        ) from error


def raw_path(release: str, cache_dir: Path) -> Path:
    return cache_dir / f"overture_box_{release}.parquet"


def download(release: str, box: Box, cache_dir: Path) -> Path:
    """Save the places in the box, of all kinds. A release never changes, so once is enough."""
    path = raw_path(release, cache_dir)
    if path.exists():
        logger.info("Using cached release %s", path)
        return path
    south, west, north, east = box
    logger.info("Downloading Overture places %s, this takes a minute or two", release)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    duckdb = _duckdb()
    with duckdb.connect() as connection:
        try:
            # Most of the time goes into waiting for the server
            connection.execute("SET s3_region = 'us-west-2'; SET threads = 16")
            connection.execute(
                f"COPY (SELECT {_COLUMNS} FROM read_parquet(?)"
                " WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?)"
                f" TO '{_quoted(partial)}' (FORMAT parquet)",
                [_PLACES.format(release=release), west, east, south, north],
            )
        except duckdb.Error as error:
            raise OvertureError(
                f"Can't download release {release}: {error}. "
                "Only the last two releases are online, see https://docs.overturemaps.org"
            ) from error
    partial.replace(path)  # atomic, so an interrupted run leaves no broken file
    return path


def read_places(path: Path) -> list[OverturePlace]:
    """Every place in the file that has a name."""
    with _duckdb().connect() as connection:
        result = connection.execute(
            f"SELECT {_COLUMNS} FROM read_parquet(?) ORDER BY id", [str(path)]
        )
        columns = [column[0] for column in result.description]
        rows = [dict(zip(columns, row, strict=True)) for row in result.fetchall()]
    return [place for row in rows if (place := to_place(row)) is not None]


def to_place(row: Mapping[str, Any]) -> OverturePlace | None:
    """None if the record has no name or doesn't say where it comes from."""
    names = row["names"] or {}
    common = names.get("common") or {}
    name = clean_name(names.get("primary"))
    # Records without a "property" describe the whole place, the others a single field.
    source = next((item for item in row["sources"] or () if not item["property"]), None)
    if name is None or source is None:
        return None
    taxonomy = row["taxonomy"] or {}
    box = row["bbox"]
    addresses = row["addresses"] or ({},)
    other_names = (clean_name(value) for value in common.values())
    return OverturePlace(
        id=row["id"],
        lat=(box["ymin"] + box["ymax"]) / 2,
        lng=(box["xmin"] + box["xmax"]) / 2,
        confidence=row["confidence"] or 0.0,
        name=name,
        name_az=clean_name(common.get("az")),
        name_ru=clean_name(common.get("ru")),
        name_en=clean_name(common.get("en")),
        names=tuple(dict.fromkeys((name, *filter(None, other_names)))),
        type=taxonomy.get("primary"),
        groups=frozenset(taxonomy.get("hierarchy") or ()),
        dataset=source["dataset"],
        license=source["license"] or "",
        phone="; ".join(row["phones"] or ()) or None,
        website=next(iter([*(row["websites"] or ()), *(row["socials"] or ())]), None),
        address=(addresses[0].get("freeform") or "").strip() or None,
        operating_status=row["operating_status"],
    )


def clean_name(name: str | None) -> str | None:
    """Some names arrive with the quotes of a CSV file around them: ""Buta" Çay evi"."""
    text = " ".join((name or "").split())
    if text.startswith('""') and text.endswith('"'):
        text = text[1:-1]
    return text or None


def _quoted(path: Path) -> str:
    return str(path).replace("'", "''")


def _duckdb() -> "type[duckdb]":
    try:
        import duckdb
    except ImportError:
        raise OvertureError('DuckDB is not installed. Run: pip install -e ".[overture]"') from None
    return duckdb
