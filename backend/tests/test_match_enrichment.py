"""The match script on a small database."""

from pathlib import Path

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Place
from scripts.match_enrichment import main
from tests.enrichment_data import MATCHES_FILE, VENUES_FILE, edit, read, write
from tests.test_places_api import place


@pytest.fixture(autouse=True)
def seeded(session: Session, tmp_path: Path) -> None:
    nur = place(5, "Nur Kafe", "cafe", 500)
    nur.raw_tags = {"addr:street": "Nizami küçəsi"}
    session.add_all(
        [
            place(1, "Xurma", "bar", 100),
            place(2, "Çanaqqala Restoranı", "restaurant", 200, name_en="Chanaggala restaurant"),
            place(3, "Nəlbəki Restoranı", "restaurant", 300),
            place(4, "Nəlbəki Restoranı", "restaurant", 400),
            nur,
            place(6, None, "cafe", 600),
        ]
    )
    session.commit()
    write(
        tmp_path,
        VENUES_FILE,
        {"name": "Xurma"},
        {"name": "Chanag Gala"},
        {"name": "Nalbaki"},
        {"name": "Nur Lounge", "address": "1A Mehdi Hüseyn St"},
        {"name": "Come In Club"},
    )


def run(folder: Path) -> int:
    return main(["--data-dir", str(folder)])


def rows(folder: Path) -> list[tuple[str, str, str, str]]:
    fields = ("venue_name", "osm_id", "status", "review")
    return [tuple(row[field] for field in fields) for row in read(folder / MATCHES_FILE)]


def test_matches_file(tmp_path: Path) -> None:
    assert run(tmp_path) == 0

    assert rows(tmp_path) == [
        ("Xurma", "1", "matched", ""),
        ("Chanag Gala", "2", "matched", ""),
        ("Nalbaki", "3", "ambiguous", ""),
        ("Nalbaki", "4", "ambiguous", ""),
        ("Nur Lounge", "", "no_match", ""),  # on another street
        ("Come In Club", "", "no_match", ""),
    ]
    first = read(tmp_path / MATCHES_FILE)[1]
    assert first["osm_type"] == "node"
    assert first["osm_name"] == "Çanaqqala Restoranı"
    assert (first["category"], first["score"]) == ("restaurant", "1.0")


@pytest.mark.parametrize("column", ["name_az", "name_ru", "name_en"])
def test_a_name_in_any_language_is_found(tmp_path: Path, session: Session, column: str) -> None:
    session.add(place(7, "Другое имя", "cafe", 700, **{column: "Come In"}))
    session.commit()
    run(tmp_path)

    assert rows(tmp_path)[-1] == ("Come In Club", "7", "matched", "")


def test_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path)
    printed = capsys.readouterr().out

    assert "matched: 2" in printed
    assert "ambiguous: 1" in printed  # venues, not rows
    assert "no_match: 2" in printed
    assert "https://www.openstreetmap.org/node/3" in printed
    assert "https://www.openstreetmap.org/node/1" not in printed  # nothing to review there


def test_the_reviewer_sees_which_candidate_is_on_the_street(
    tmp_path: Path, session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    for osm_id in (7, 8):
        on_street = place(osm_id, "Pakhlava", "cafe", 700)
        on_street.raw_tags = {"addr:street": "Xocalı pr."}
        session.add(on_street)
    session.add(place(9, "Pakhlava", "cafe", 800))
    session.commit()
    write(tmp_path, VENUES_FILE, {"name": "Pakhlava", "address": "14 Khojaly Ave"})
    run(tmp_path)

    reasons = {row["osm_id"]: row["reason"] for row in read(tmp_path / MATCHES_FILE)}
    assert ["same street" in reasons[osm_id] for osm_id in ("7", "8", "9")] == [True, True, False]
    lines = [line for line in capsys.readouterr().out.splitlines() if "/node/" in line]
    assert ["same street" in line for line in lines] == [True, True, False]


def test_a_second_run_keeps_the_reviews(tmp_path: Path) -> None:
    run(tmp_path)
    edit(tmp_path / MATCHES_FILE, 3, review="accept")
    edit(tmp_path / MATCHES_FILE, 0, review="reject")

    assert run(tmp_path) == 0
    assert [row[3] for row in rows(tmp_path)] == ["reject", "", "", "accept", "", ""]


def test_a_review_is_never_lost(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    run(tmp_path)
    edit(tmp_path / MATCHES_FILE, 2, review="accept")
    before = (tmp_path / MATCHES_FILE).read_bytes()
    session.execute(update(Place).where(Place.osm_id == 3).values(name="Something else"))
    session.commit()

    assert run(tmp_path) == 1
    assert (tmp_path / MATCHES_FILE).read_bytes() == before
    assert "Nalbaki -> node/3" in caplog.text


def test_a_broken_file_is_reported_without_a_traceback(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write(tmp_path, VENUES_FILE, {"confidence": "sure"})

    assert run(tmp_path) == 1
    assert "confidence" in caplog.text


def test_an_empty_places_table_is_an_error(
    tmp_path: Path, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    session.query(Place).delete()
    session.commit()

    assert run(tmp_path) == 1
    assert "import_osm" in caplog.text
    assert not (tmp_path / MATCHES_FILE).exists()
