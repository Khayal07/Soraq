"""Match the hookah venues found on the web to OSM places, and save the result for review.

Run from the backend folder: python -m scripts.match_enrichment
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import get_engine
from app.services.enrichment import SAME_STREET_NOTE, build_match_rows, load_osm_places
from app.services.enrichment_files import (
    ENRICHMENT_DIR,
    MATCHES_FILE,
    VENUES_FILE,
    EnrichmentError,
    MatchRow,
    read_matches,
    read_venues,
    write_matches,
)
from app.services.enrichment_matching import MatchStatus

logger = logging.getLogger("match_enrichment")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Match hookah venues from the web to OSM places.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ENRICHMENT_DIR,
        metavar="PATH",
        help="folder with the CSV files (default: data/enrichment)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)

    path = args.data_dir / MATCHES_FILE
    try:
        venues = read_venues(args.data_dir / VENUES_FILE)
        previous = read_matches(path) if path.exists() else []
        with Session(get_engine()) as session:
            places = load_osm_places(session)
        if not places:
            raise EnrichmentError("There are no places yet. Run scripts.import_osm first.")
        rows = build_match_rows(venues, places, previous)
        write_matches(path, rows)
    except EnrichmentError as error:
        logger.error("%s", error)
        return 1
    logger.info("Saved %d rows to %s", len(rows), path)
    print(summarize(rows))
    return 0


def summarize(rows: Sequence[MatchRow]) -> str:
    lines = [
        f"{status}: {len({row.venue_name for row in rows if row.status == status})}"
        for status in MatchStatus
    ]
    ambiguous = [row for row in rows if row.status == MatchStatus.AMBIGUOUS]
    if ambiguous:
        lines += ["", "To review: write accept or reject in the review column."]
    venue_name = None
    for row in ambiguous:
        if row.venue_name != venue_name:
            venue_name = row.venue_name
            lines += ["", f"{venue_name}: {row.reason.removesuffix(SAME_STREET_NOTE)}"]
        link = f"https://www.openstreetmap.org/{row.osm_type}/{row.osm_id}"
        notes = ["same street"] if row.reason.endswith(SAME_STREET_NOTE) else []
        notes += [row.review] if row.review else []
        suffix = f"  [{', '.join(notes)}]" if notes else ""
        lines.append(f"  {row.score:.2f}  {row.osm_name}, {row.category}  {link}{suffix}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
