"""Store the hand checks from data/enrichment/place_checks.csv in the database.

Run from the backend folder: python -m scripts.import_checks
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import get_engine
from app.services.enrichment_files import (
    CHECKS_FILE,
    ENRICHMENT_DIR,
    EnrichmentError,
    read_checks,
)
from app.services.opening_hours import BAKU
from app.services.place_checks import save_checks

logger = logging.getLogger("import_checks")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Store the hand checks in the database.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ENRICHMENT_DIR,
        metavar="PATH",
        help=f"folder with {CHECKS_FILE} (default: data/enrichment)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)

    try:
        rows = read_checks(args.data_dir / CHECKS_FILE, datetime.now(BAKU).date())
        with Session(get_engine()) as session, session.begin():
            counts = save_checks(session, rows)
    except EnrichmentError as error:
        logger.error("%s", error)
        return 1
    print(
        f"open: {counts.open}, closed: {counts.closed}, removed: {counts.removed}, "
        f"not checked yet: {counts.not_checked}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
