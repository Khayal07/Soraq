"""Import Baku places from OpenStreetMap into the database and print a data report.

Run from the backend folder: python -m scripts.import_osm
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.services.osm_import import (
    build_attribute_report,
    build_report,
    parse_elements,
    upsert_places,
)
from app.services.overpass import OverpassError, fetch

logger = logging.getLogger("import_osm")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import Baku places from OpenStreetMap.")
    parser.add_argument(
        "--refresh", action="store_true", help="download again instead of using the cached response"
    )
    parser.add_argument(
        "--area",
        choices=("raions", "bbox"),
        default="raions",
        help="raions: the administrative area of Baku (default); bbox: an approximate rectangle",
    )
    parser.add_argument("--report", type=Path, metavar="PATH", help="also save the report here")
    parser.add_argument(
        "--attribute-report", type=Path, metavar="PATH", help="save the attribute report here"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    settings = get_settings()
    try:
        data = fetch(args.area, settings.raw_data_dir, settings.overpass_url, refresh=args.refresh)
    except OverpassError as error:
        logger.error("%s", error)
        return 1

    rows, skipped = parse_elements(data["elements"])
    with Session(get_engine()) as session, session.begin():
        upsert_places(session, rows)
    logger.info("Saved %d places", len(rows))

    report = build_report(
        rows,
        area=args.area,
        data_timestamp=data.get("osm3s", {}).get("timestamp_osm_base"),
        skipped=skipped,
    )
    print(report)
    if args.report:
        _save(report, args.report)
    if args.attribute_report:
        _save(build_attribute_report(rows), args.attribute_report)
    return 0


def _save(report: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8", newline="\n")
    logger.info("Saved report to %s", path)


if __name__ == "__main__":
    raise SystemExit(main())
