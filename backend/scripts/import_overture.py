"""Add places from Overture Maps to the ones from OpenStreetMap.

Run from the backend folder, after import_osm: python -m scripts.import_overture
"""

import argparse
import logging
import re
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx2
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import Place
from app.services.overpass import OverpassError, fetch_boundaries
from app.services.overture import OvertureError, download, latest_release, read_places
from app.services.overture_import import (
    TooManyRemovedError,
    bounding_box,
    doubtful_csv,
    keep_inside,
    save_places,
    select_places,
)
from app.services.overture_report import build_overture_report

logger = logging.getLogger("import_overture")


def release_name(value: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\d+", value):
        raise argparse.ArgumentTypeError("a release looks like 2026-12-16.0")
    return value


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Add Overture places to the database.")
    parser.add_argument(
        "--release", type=release_name, help="for example 2026-12-16.0 (default: the newest)"
    )
    parser.add_argument("--report", type=Path, metavar="PATH", help="save a data report here")
    parser.add_argument(
        "--force", action="store_true", help="go on even if most Overture places would be removed"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    settings = get_settings()
    folder = settings.raw_data_dir
    try:
        with Session(get_engine()) as session, session.begin():
            # Without OSM places every Overture place would look new.
            if not session.scalar(select(exists().where(Place.source == "osm"))):
                logger.error("The database has no OSM places. Run scripts.import_osm first.")
                return 1
        with httpx2.Client() as client:
            release = args.release or latest_release(client)
        raions = fetch_boundaries(folder, settings.overpass_url)
        places = read_places(download(release, bounding_box(raions), folder))

        with Session(get_engine()) as session, session.begin():
            selection = select_places(session, keep_inside(session, raions, places))
            changes = save_places(session, selection, force=args.force)
            doubtful = doubtful_csv(session, selection)
            now = datetime.now(UTC)
            report = build_overture_report(session, release, selection, changes, now)
    except (OvertureError, OverpassError, TooManyRemovedError) as error:
        logger.error("%s", error)
        return 1

    path = folder / f"overture_doubtful_{release}.csv"
    path.write_text(doubtful, encoding="utf-8-sig", newline="\n")
    logger.info("Saved %d doubtful places to %s", len(selection.doubtful), path)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8", newline="\n")
        logger.info("Saved report to %s", args.report)
    print(report)
    print(
        f"added: {changes.added}, updated: {changes.updated}, removed: {changes.removed}, "
        f"kept: {changes.kept}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
