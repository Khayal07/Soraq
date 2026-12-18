"""Store the hookah facts from data/enrichment in the database.

Run from the backend folder: python -m scripts.import_enrichment
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Place
from app.services.enrichment import collect_hookah_facts, save_hookah_facts
from app.services.enrichment_files import (
    ENRICHMENT_DIR,
    LOUNGES_FILE,
    MATCHES_FILE,
    VENUES_FILE,
    EnrichmentError,
    read_lounges,
    read_matches,
    read_venues,
)
from app.services.enrichment_report import build_enrichment_report

NOTES_FILE = "notes.md"

logger = logging.getLogger("import_enrichment")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Store hookah facts in the database.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ENRICHMENT_DIR,
        metavar="PATH",
        help="folder with the CSV files (default: data/enrichment)",
    )
    parser.add_argument("--report", type=Path, metavar="PATH", help="save a data report here")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)

    folder: Path = args.data_dir
    try:
        matches = read_matches(folder / MATCHES_FILE)
        facts = collect_hookah_facts(
            read_venues(folder / VENUES_FILE), matches, read_lounges(folder / LOUNGES_FILE)
        )
        with Session(get_engine()) as session, session.begin():
            if not session.scalar(select(exists().select_from(Place))):
                raise EnrichmentError("There are no places yet. Run scripts.import_osm first.")
            changes = save_hookah_facts(session, facts)
            session.flush()
            notes = folder / NOTES_FILE
            text = notes.read_text("utf-8") if notes.exists() else ""
            report = build_enrichment_report(session, matches, text)
    except EnrichmentError as error:
        logger.error("%s", error)
        return 1
    print(
        f"added: {changes.added}, updated: {changes.updated}, "
        f"removed: {changes.removed}, unchanged: {changes.unchanged}"
    )
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8", newline="\n")
        logger.info("Saved report to %s", args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
