"""The import script on a small database."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Place, PlaceFact
from app.services.osm_import import parse_elements, upsert_places
from scripts.import_enrichment import main
from tests.enrichment_data import LOUNGES_FILE, MATCHES_FILE, VENUES_FILE, edit, write
from tests.test_places_api import place

AMBIGUOUS = {"status": "ambiguous", "venue_name": "Nalbaki"}


@pytest.fixture(autouse=True)
def seeded(session: Session, tmp_path: Path) -> None:
    session.add_all(
        [
            place(1, "Xurma", "bar", 100),
            place(2, "Nəlbəki Restoranı", "restaurant", 200),
            place(3, "Nəlbəki Restoranı", "restaurant", 300),
            place(4, "Absheron Lounge", "bar", 400),
            place(5, "Darçın Lounge", "cafe", 500),
            place(6, "Khan", "hookah_lounge", 600),
        ]
    )
    session.commit()
    write(
        tmp_path,
        VENUES_FILE,
        {"name": "Xurma"},
        {"name": "Nalbaki", "source_url": "https://example.com/nalbaki", "confidence": "low"},
        {"name": "Come In Club"},
    )
    write(
        tmp_path,
        MATCHES_FILE,
        {"venue_name": "Xurma", "osm_id": 1},
        AMBIGUOUS | {"osm_id": 2},
        AMBIGUOUS | {"osm_id": 3},
        {"venue_name": "Come In Club", "osm_type": "", "osm_id": "", "status": "no_match"},
    )
    write(
        tmp_path,
        LOUNGES_FILE,
        {
            "osm_id": 4,
            "has_hookah": "no",
            "confidence": "high",
            "source_url": "https://example.com/absheron",
        },
        {"osm_id": 5, "name": "Darçın Lounge"},
    )


def run(folder: Path, *options: str) -> int:
    return main(["--data-dir", str(folder), *options])


def facts(session: Session) -> dict[int, bool]:
    """osm_id -> value"""
    session.rollback()  # see what the script committed
    query = select(Place.osm_id, PlaceFact.value).join(PlaceFact, PlaceFact.place_id == Place.id)
    return {osm_id: value for osm_id, value in session.execute(query)}


def fact(session: Session, osm_id: int) -> dict[str, Any]:
    session.rollback()
    query = select(PlaceFact).join(Place, PlaceFact.place_id == Place.id)
    found = session.scalars(query.where(Place.osm_id == osm_id)).one()
    columns = PlaceFact.__table__.columns.keys()
    return {name: getattr(found, name) for name in columns if name != "place_id"}


def test_matched_venues_and_checked_lounges_are_stored(tmp_path: Path, session: Session) -> None:
    assert run(tmp_path) == 0

    # Not the ambiguous places (2, 3) and not the unknown lounge (5).
    assert facts(session) == {1: True, 4: False}
    assert fact(session, 1) == {
        "attribute": "hookah",
        "value": True,
        "source_url": "https://example.com/xurma",
        "source_type": "venue catalog",
        "confidence": "medium",
        "checked_at": date(2026, 12, 18),
        "method": "web_catalog",
    }
    assert fact(session, 4) == {
        "attribute": "hookah",
        "value": False,
        "source_url": "https://example.com/absheron",
        "source_type": None,
        "confidence": "high",
        "checked_at": date(2026, 12, 18),
        "method": "manual",
    }


def test_a_second_run_changes_nothing(
    tmp_path: Path, session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    run(tmp_path)
    assert "added: 2, updated: 0, removed: 0, unchanged: 0" in capsys.readouterr().out
    before = fact(session, 1), fact(session, 4)

    assert run(tmp_path) == 0
    assert "added: 0, updated: 0, removed: 0, unchanged: 2" in capsys.readouterr().out
    assert (fact(session, 1), fact(session, 4)) == before


def test_only_the_accepted_candidate_is_stored(tmp_path: Path, session: Session) -> None:
    edit(tmp_path / MATCHES_FILE, 1, review="reject")
    edit(tmp_path / MATCHES_FILE, 2, review="accept")
    run(tmp_path)

    assert facts(session) == {1: True, 3: True, 4: False}
    assert fact(session, 3)["source_url"] == "https://example.com/nalbaki"


def test_a_matched_row_can_be_rejected(tmp_path: Path, session: Session) -> None:
    edit(tmp_path / MATCHES_FILE, 0, review="reject")
    run(tmp_path)

    assert facts(session) == {4: False}


def test_changes_in_the_files_reach_the_database(
    tmp_path: Path, session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    edit(tmp_path / MATCHES_FILE, 1, review="accept")
    run(tmp_path)
    capsys.readouterr()

    edit(tmp_path / MATCHES_FILE, 1, review="reject")
    edit(tmp_path / VENUES_FILE, 0, confidence="high")
    run(tmp_path)

    assert "added: 0, updated: 1, removed: 1, unchanged: 1" in capsys.readouterr().out
    assert facts(session) == {1: True, 4: False}
    assert fact(session, 1)["confidence"] == "high"


def test_other_facts_are_left_alone(tmp_path: Path, session: Session) -> None:
    place_id = session.scalar(select(Place.id).where(Place.osm_id == 5))
    values = {"source_url": "https://a.az", "confidence": "low", "checked_at": date(2026, 1, 1)}
    session.add(
        PlaceFact(place_id=place_id, attribute="wifi", value=True, method="manual", **values)
    )
    session.commit()
    run(tmp_path)

    assert fact(session, 5)["attribute"] == "wifi"


@pytest.mark.parametrize("first", ["high", "low"])
def test_the_more_confident_source_wins(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture, first: str
) -> None:
    """The web says yes about the lounge that was checked by hand and has none."""
    write(tmp_path, VENUES_FILE, {"name": "Absheron", "confidence": first})
    write(tmp_path, MATCHES_FILE, {"venue_name": "Absheron", "osm_id": 4})
    edit(tmp_path / LOUNGES_FILE, 0, confidence="medium")
    run(tmp_path)

    assert facts(session) == {4: first == "high"}
    assert "disagree about node/4" in caplog.text


def test_equally_confident_sources_the_newer_wins(tmp_path: Path, session: Session) -> None:
    write(tmp_path, VENUES_FILE, {"name": "Old"}, {"name": "New", "checked_at": "2026-12-19"})
    write(
        tmp_path,
        MATCHES_FILE,
        {"venue_name": "Old", "osm_id": 1},
        {"venue_name": "New", "osm_id": 1},
    )
    run(tmp_path)

    assert fact(session, 1)["checked_at"] == date(2026, 12, 19)


def test_a_place_that_is_not_in_the_database_is_skipped(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    edit(tmp_path / MATCHES_FILE, 0, osm_id="999")

    assert run(tmp_path) == 0
    assert facts(session) == {4: False}
    assert "node/999" in caplog.text


def test_a_way_is_not_a_node_with_the_same_number(tmp_path: Path, session: Session) -> None:
    edit(tmp_path / MATCHES_FILE, 0, osm_type="way")
    run(tmp_path)
    assert facts(session) == {4: False}

    way = place(1, "Xurma", "bar", 100)
    way.osm_type, way.source_id = "way", "way/1"
    session.add(way)
    session.commit()
    run(tmp_path)
    query = select(Place.osm_type).join(PlaceFact, PlaceFact.place_id == Place.id)
    assert session.scalars(query.where(Place.osm_id == 1)).all() == ["way"]


def test_a_venue_without_a_row_stops_the_import(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """Otherwise a cut-off file would remove facts, and a new venue would be forgotten."""
    run(tmp_path)
    write(tmp_path, MATCHES_FILE, {"venue_name": "Xurma", "osm_id": 1})

    assert run(tmp_path) == 1
    assert facts(session) == {1: True, 4: False}
    assert "Nalbaki" in caplog.text


@pytest.mark.parametrize(
    ("column", "value"),
    [("source_url", "https://example.com/new"), ("source_type", "news"), ("confidence", "high")],
)
def test_every_changed_value_is_updated(
    tmp_path: Path, session: Session, column: str, value: str
) -> None:
    run(tmp_path)
    edit(tmp_path / VENUES_FILE, 0, **{column: value})
    run(tmp_path)

    assert fact(session, 1)[column] == value


def test_an_unknown_venue_stops_the_import(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    edit(tmp_path / MATCHES_FILE, 0, venue_name="Renamed")

    assert run(tmp_path) == 1
    assert facts(session) == {}
    assert "Renamed" in caplog.text


def test_an_empty_places_table_is_an_error(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    session.query(Place).delete()
    session.commit()

    assert run(tmp_path) == 1
    assert "import_osm" in caplog.text


def test_facts_survive_a_new_osm_import(tmp_path: Path, session: Session) -> None:
    run(tmp_path)
    tags = {"amenity": "bar", "name": "Xurma", "internet_access": "wlan"}
    element = {"type": "node", "id": 1, "lat": 40.37, "lon": 49.83, "tags": tags}
    rows, _ = parse_elements([element], date(2026, 12, 18))
    session.rollback()
    upsert_places(session, rows)
    session.commit()

    assert facts(session) == {1: True, 4: False}


def test_the_committed_files_can_be_imported(session: Session) -> None:
    """A wrong edit in data/enrichment should fail here, not on the next import."""
    session.add(place(12252360701, "Absheron Lounge (loungekey/priority pass)", "bar", 700))
    session.commit()

    assert main([]) == 0
    assert facts(session) == {12252360701: False}  # the other places are not in this database


# --- report ---


def report(folder: Path) -> str:
    path = folder / "docs" / "report.md"
    assert run(folder, "--report", str(path)) == 0
    return path.read_text("utf-8")


def section(text: str, title: str) -> str:
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]


def test_report_counts_venues(tmp_path: Path) -> None:
    matches = section(report(tmp_path), "Matches")

    assert "| matched | 1 |" in matches
    assert "| ambiguous | 1 |" in matches  # two rows, one venue
    assert "| no_match | 1 |" in matches


def test_report_counts_hookah_places_before_and_after(tmp_path: Path, session: Session) -> None:
    edit(tmp_path / MATCHES_FILE, 1, review="accept")
    places = section(report(tmp_path), "Places known to offer hookah")

    # Khan is a hookah lounge in OSM. The lounge without hookah doesn't count.
    assert "| bar | 0 | 1 |" in places
    assert "| restaurant | 0 | 1 |" in places
    assert "| hookah_lounge | 1 | 1 |" in places
    assert "| **All** | 1 | 3 |" in places


def test_a_hookah_lounge_known_to_have_none_is_not_counted_after(tmp_path: Path) -> None:
    edit(tmp_path / LOUNGES_FILE, 0, osm_id="6")

    assert "| hookah_lounge | 1 | 0 |" in report(tmp_path)


@pytest.mark.parametrize(
    ("reviews", "waiting"),
    [
        (("", ""), 2),
        (("reject", ""), 1),
        (("accept", ""), 0),  # the venue is settled
        (("reject", "reject"), 0),
    ],
)
def test_report_lists_what_waits_for_review(
    tmp_path: Path, reviews: tuple[str, str], waiting: int
) -> None:
    for line, review in enumerate(reviews, start=1):
        edit(tmp_path / MATCHES_FILE, line, review=review)

    assert section(report(tmp_path), "Waiting for review").count("/node/") == waiting


def test_report_shows_facts_with_their_source(tmp_path: Path) -> None:
    stored = section(report(tmp_path), "Stored facts")

    assert "(https://example.com/xurma)" in stored
    assert "(https://example.com/absheron)" in stored


def test_report_includes_the_notes(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("## Links\n\nAll of them öpen.\n", "utf-8")

    assert "All of them öpen." in section(report(tmp_path), "Links")


def test_notes_in_another_encoding_are_an_error(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "notes.md").write_bytes("öpen".encode("cp1252"))

    assert run(tmp_path) == 1
    assert "notes.md" in caplog.text
    assert facts(session) == {}


def test_a_report_path_that_cannot_be_written_is_an_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert run(tmp_path, "--report", str(tmp_path)) == 1
    assert "report" in caplog.text


def test_table_cells_can_contain_bars(tmp_path: Path) -> None:
    edit(tmp_path / MATCHES_FILE, 1, osm_name="A | B")

    assert "A \\| B" in report(tmp_path)
