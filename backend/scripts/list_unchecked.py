"""List the places in an area that nobody has checked by hand, ready to fill in.

Run from the backend folder:
python -m scripts.list_unchecked --lat 40.3757 --lng 49.8427 --radius-m 600 --category chayxana

Fill in status (open or closed) and checked_at, and copy the rows to
data/enrichment/place_checks.csv. That file is public: don't write down who checked.
"""

import argparse
import csv
import io
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.services.categories import Category
from app.services.enrichment_files import EnrichmentError, read_text, write_text
from app.services.place_checks import find_unchecked, unchecked_csv

logger = logging.getLogger("list_unchecked")


def number(low: float, high: float) -> Callable[[str], float]:
    def parse(value: str) -> float:
        parsed = float(value)
        if not low <= parsed <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return parsed

    return parse


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="List places that nobody has checked by hand.")
    parser.add_argument("--lat", type=number(-90, 90), required=True)
    parser.add_argument("--lng", type=number(-180, 180), required=True)
    parser.add_argument("--radius-m", type=number(1, 50_000), required=True)
    parser.add_argument("--category", type=Category, choices=list(Category), metavar="NAME")
    parser.add_argument(
        "--output", type=Path, metavar="PATH", help="default: data/raw/unchecked.csv"
    )
    return parser.parse_args(argv)


def has_answers(path: Path) -> bool:
    return any(row.get("status") for row in csv.DictReader(io.StringIO(read_text(path))))


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)

    path: Path = args.output or get_settings().raw_data_dir / "unchecked.csv"
    try:
        if has_answers(path):
            raise EnrichmentError(
                f"{path} already has answers in it. Copy them to place_checks.csv and delete the "
                "file, or choose another one with --output."
            )
        with Session(get_engine()) as session:
            rows = find_unchecked(
                session, args.lat, args.lng, args.radius_m, args.category, datetime.now(UTC)
            )
        # The byte order mark tells Excel that the file is UTF-8.
        write_text(path, "\ufeff" + unchecked_csv(rows))
    except EnrichmentError as error:
        logger.error("%s", error)
        return 1
    print(f"Saved {len(rows)} places to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
