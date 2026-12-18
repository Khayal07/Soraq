from datetime import date
from pathlib import Path

import pytest

from app.services.enrichment_files import (
    EnrichmentError,
    read_lounges,
    read_matches,
    read_venues,
    write_matches,
)
from tests.enrichment_data import LOUNGES_FILE, MATCHES_FILE, VENUES_FILE, write


def test_venues(tmp_path: Path) -> None:
    (venue,) = read_venues(write(tmp_path, VENUES_FILE, {"name": "Palıd"}))

    assert (venue.name, venue.confidence, venue.checked_at) == (
        "Palıd",
        "medium",
        date(2026, 12, 18),
    )


def test_blank_cells_of_unknown_lounges_are_fine(tmp_path: Path) -> None:
    (lounge,) = read_lounges(write(tmp_path, LOUNGES_FILE, {}))

    assert (lounge.has_hookah, lounge.source_url, lounge.confidence) == ("unknown", None, None)


@pytest.mark.parametrize(
    ("written", "review"), [("", ""), (" Accept ", "accept"), ("REJECT", "reject")]
)
def test_review_is_read_generously(tmp_path: Path, written: str, review: str) -> None:
    (row,) = read_matches(write(tmp_path, MATCHES_FILE, {"review": written}))

    assert row.review == review


def test_a_file_saved_by_excel_with_a_byte_order_mark(tmp_path: Path) -> None:
    path = write(tmp_path, MATCHES_FILE, {"osm_name": "Nəlbəki"})
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())

    assert read_matches(path)[0].osm_name == "Nəlbəki"


@pytest.mark.parametrize(
    ("file", "row", "message"),
    [
        (MATCHES_FILE, {"review": "yes"}, "line 2.*review"),
        (MATCHES_FILE, {"osm_id": "1.18E+10"}, "line 2.*osm_id"),  # damaged by Excel
        (
            MATCHES_FILE,
            {"status": "no_match", "osm_type": "", "osm_id": "", "review": "accept"},
            "line 2.*osm_id",  # nothing to accept
        ),
        (VENUES_FILE, {"checked_at": "18.12.2026"}, "line 2.*checked_at"),
        (VENUES_FILE, {"source_url": "javascript:alert(1)"}, "line 2.*source_url"),
        (VENUES_FILE, {"confidence": "sure"}, "line 2.*confidence"),
        (LOUNGES_FILE, {"has_hookah": "no", "confidence": "high"}, "line 2"),  # no source
    ],
)
def test_bad_values_name_the_line(
    tmp_path: Path, file: str, row: dict[str, str], message: str
) -> None:
    readers = {MATCHES_FILE: read_matches, VENUES_FILE: read_venues, LOUNGES_FILE: read_lounges}
    path = write(tmp_path, file, row)

    with pytest.raises(EnrichmentError, match=f"(?s){file}.*{message}"):
        readers[file](path)


def test_a_repeated_venue_name_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, VENUES_FILE, {}, {})

    with pytest.raises(EnrichmentError, match="Xurma"):
        read_venues(path)


def test_a_review_typed_one_column_too_far_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, MATCHES_FILE, {})
    path.write_text(path.read_text("utf-8").rstrip() + ",accept\n", "utf-8")

    with pytest.raises(EnrichmentError, match=r"line 2.*accept"):
        read_matches(path)


def test_the_same_candidate_twice_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, MATCHES_FILE, {"review": "accept"}, {"review": "reject"})

    with pytest.raises(EnrichmentError, match="Xurma -> node/1"):
        read_matches(path)


def test_a_file_that_is_open_elsewhere_is_an_error(tmp_path: Path) -> None:
    rows = read_matches(write(tmp_path, MATCHES_FILE, {}))
    (tmp_path / "folder").mkdir()  # can't be written to, like a file that Excel has open

    with pytest.raises(EnrichmentError, match="folder"):
        write_matches(tmp_path / "folder", rows)


def test_wrong_separator_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, MATCHES_FILE, {})
    path.write_text(path.read_text("utf-8").replace(",", ";"), "utf-8")

    with pytest.raises(EnrichmentError, match="separated by commas"):
        read_matches(path)


def test_wrong_encoding_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, MATCHES_FILE, {"osm_name": "Çanaqqala"})
    path.write_bytes(path.read_text("utf-8").encode("cp1252"))

    with pytest.raises(EnrichmentError, match="UTF-8"):
        read_matches(path)


def test_a_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(EnrichmentError, match=MATCHES_FILE):
        read_matches(tmp_path / MATCHES_FILE)
