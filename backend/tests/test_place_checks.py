"""Hand checks: the file, the import, their effect on the search and the list of what is left."""

import csv
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Place, PlaceCheck
from app.routers.search import get_now
from app.services.enrichment_files import EnrichmentError, read_checks
from scripts import import_checks, list_unchecked
from tests.test_places_api import LAT, LNG, METERS_PER_DEGREE_LAT, place
from tests.test_search_api import names, search, use_llm

HEADER = "source,source_id,name,status,checked_at,note"
TODAY = date(2026, 12, 22)
NOW = datetime(2026, 12, 22, 12, tzinfo=UTC)
client = TestClient(app)


def write(folder: Path, *lines: str) -> Path:
    path = folder / "place_checks.csv"
    path.write_text("\n".join([HEADER, *lines, ""]), encoding="utf-8")
    return path


# --- the file ---


def test_rows_are_read_with_their_line(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "osm,node/1,Buta, Open ,2026-12-20,",
        ",,,,,",  # Excel leaves such lines behind
        'overture,ab-1,Tuqay,closed,2026-12-21,"now a bank, sign is gone"',
        "osm,node/2,Fincan,,,",
    )

    rows = read_checks(path, TODAY)

    assert list(rows) == [2, 4, 5]
    assert (rows[2].status, rows[2].checked_at, rows[2].note) == ("open", date(2026, 12, 20), None)
    assert (rows[4].status, rows[4].note) == ("closed", "now a bank, sign is gone")
    assert (rows[5].status, rows[5].checked_at) == (None, None)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("osm,node/2,B,maybe,2026-12-20,", "line 3: status: Input should be 'open' or 'closed'"),
        ("osm,node/2,B,open,20.12.2026,", "line 3: .*'20.12.2026' is not a date like 2026-12-22"),
        ("osm,node/2,B,open,2026-13-01,", "line 3: .*'2026-13-01' is not a date"),
        ("osm,node/2,B,open,2026-12-23,", "line 3: 2026-12-23 is in the future"),
        ("osm,node/2,B,open,,", "line 3: .*must both be filled in"),
        ("osm,node/2,B,,2026-12-20,", "line 3: .*must both be filled in"),
        ("google,node/2,B,open,2026-12-20,", "line 3: source: "),
        ("osm,,B,open,2026-12-20,", "line 3: source_id: "),
        ("osm,node/1,B,closed,2026-12-20,", "line 3: osm node/1 is already on line 2"),
        ("osm,node/2,B,closed,2026-12-20,gone, sign too", "line 3: one comma too many"),
    ],
)
def test_errors_name_the_line(tmp_path: Path, line: str, message: str) -> None:
    path = write(tmp_path, "osm,node/1,Buta,open,2026-12-20,", line)

    with pytest.raises(EnrichmentError, match=rf"place_checks\.csv, {message}"):
        read_checks(path, TODAY)


def test_the_file_in_the_repository_is_valid() -> None:
    path = import_checks.ENRICHMENT_DIR / "place_checks.csv"

    assert path.read_text(encoding="utf-8-sig").splitlines()[0] == HEADER
    read_checks(path, datetime.now(UTC).date())


# --- the import ---


@pytest.fixture(autouse=True)
def fixed_time() -> Iterator[None]:
    app.dependency_overrides[get_now] = lambda: NOW
    yield
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def seeded(session: Session) -> None:
    edited = {"source_updated_at": datetime(2025, 3, 1, tzinfo=UTC)}
    session.add_all(
        [
            place(1, "Bir", "chayxana", 100),
            place(2, "İki", "chayxana", 200, **edited),
            place(3, "Üç", "chayxana", 300, phone="111"),
            place(4, "Kafe", "cafe", 400),
            Place(
                source="overture",
                source_id="ab-1",
                name="Dörd",
                category="chayxana",
                raw_tags={},
                geom=f"SRID=4326;POINT({LNG} {LAT + 350 / METERS_PER_DEGREE_LAT})",
                website="https://www.facebook.com/1",
            ),
        ]
    )
    session.commit()


def import_lines(folder: Path, *lines: str) -> int:
    write(folder, *lines)
    return import_checks.main(["--data-dir", str(folder)])


def stored(session: Session) -> dict[str, tuple[str, date, str | None]]:
    session.expire_all()
    query = select(Place.source_id, PlaceCheck).join(Place, Place.id == PlaceCheck.place_id)
    return {
        source_id: (check.status, check.checked_at, check.note)
        for source_id, check in session.execute(query)
    }


def test_the_database_says_the_same_as_the_file(
    session: Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = [
        "osm,node/1,Bir,open,2026-12-20,",
        "overture,ab-1,Dörd,closed,2026-12-20,a bank",
        "osm,node/3,Üç,,,",
    ]
    assert import_lines(tmp_path, *lines) == 0
    first = stored(session)
    assert first == {
        "node/1": ("open", date(2026, 12, 20), None),
        "ab-1": ("closed", date(2026, 12, 20), "a bank"),
    }
    assert "open: 1, closed: 1, removed: 0, not checked yet: 1" in capsys.readouterr().out

    assert import_lines(tmp_path, *lines) == 0
    assert stored(session) == first

    assert import_lines(tmp_path, "osm,node/1,Bir,closed,2026-12-21,") == 0
    assert stored(session) == {"node/1": ("closed", date(2026, 12, 21), None)}
    assert "open: 0, closed: 1, removed: 1" in capsys.readouterr().out

    assert import_lines(tmp_path) == 0
    assert stored(session) == {}


def test_unknown_places_change_nothing_and_are_all_listed(
    session: Session, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    lines = [
        "osm,node/1,Bir,open,2026-12-20,",
        "osm,node/99,Yox,open,2026-12-20,",
        "overture,node/1,Bir,open,2026-12-20,",  # the wrong source
        "osm,node/98,Hələ yox,,,",  # not filled in yet
    ]

    assert import_lines(tmp_path, *lines) == 1

    assert "line 3: there is no place osm node/99 (Yox)" in caplog.text
    assert "line 4: there is no place overture node/1" in caplog.text
    assert "node/98" not in caplog.text
    assert stored(session) == {}


# --- the search ---


def results(**changes: Any) -> dict[str, dict[str, Any]]:  # noqa: ANN401
    use_llm(**({"categories": ["chayxana"], "radius_m": 1000} | changes))
    return {item["name"]: item for item in search()["results"]}


def evidence(item: dict[str, Any]) -> tuple[Any, ...]:
    return item["confirmed"], item["confirmed_at"], item["confirmed_by"]


def test_results_say_who_confirmed_them(tmp_path: Path) -> None:
    import_lines(
        tmp_path,
        "overture,ab-1,Dörd,open,2026-12-20,",
        "osm,node/3,Üç,open,2025-12-21,",  # more than a year ago
    )

    found = results()

    assert evidence(found["Dörd"]) == (True, "2026-12-20", "hand_check")
    assert evidence(found["İki"]) == (True, "2025-03-01", "osm_edit")
    assert evidence(found["Üç"]) == evidence(found["Bir"]) == (False, None, None)
    assert (found["Dörd"]["source"], found["Bir"]["source"]) == ("overture", "osm")
    # 350 m and confirmed beats 100 m and unconfirmed
    assert list(found) == ["İki", "Dörd", "Bir", "Üç"]


def test_closed_places_are_gone_everywhere(session: Session, tmp_path: Path) -> None:
    import_lines(
        tmp_path, "osm,node/1,Bir,closed,2020-01-01,", "osm,node/4,Kafe,closed,2026-12-20,"
    )

    assert "Bir" not in results()  # "closed" doesn't expire
    assert results(categories=[], name_query="Bir", radius_m=None) == {}
    closed_id = session.scalar(select(Place.id).where(Place.source_id == "node/1"))
    assert client.get(f"/api/places/{closed_id}").status_code == 404
    nearby = client.get("/api/places/nearby", params={"lat": LAT, "lng": LNG}).json()
    assert [item["name"] for item in nearby] == ["İki", "Üç", "Dörd"]
    counts = {item["category"]: item["count"] for item in client.get("/api/categories").json()}
    assert (counts["chayxana"], counts["cafe"]) == (3, 0)

    use_llm(intent="unsupported")
    assert names(search("Bir hardadır")) == []
    use_llm(intent="unsupported")
    assert names(search("İki hardadır")) == ["İki"]


def test_contacts_from_the_other_source_are_shown(session: Session) -> None:
    filled = {
        name: {"value": value, "source": "overture", "source_id": "x"}
        for name, value in (("phone", "222"), ("website", "https://b.az"))
    }
    for item in session.scalars(select(Place).where(Place.osm_id.in_([1, 3]))):
        item.filled_contacts = filled
    session.commit()

    found = results()

    assert (found["Bir"]["phone"], found["Bir"]["website"]) == ("222", "https://b.az")
    assert found["Üç"]["phone"] == "111"  # OSM's own value wins
    detail = client.get(f"/api/places/{found['Bir']['id']}").json()
    assert (detail["phone"], detail["source_id"]) == ("222", "node/1")


# --- the list of what is left to check ---


def run_list(path: Path, *options: str) -> int:
    area = ["--lat", str(LAT), "--lng", str(LNG), "--radius-m", "1000", "--output", str(path)]
    return list_unchecked.main([*area, *options])


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def test_the_list_has_what_nobody_checked_and_can_be_filled_in(
    session: Session, tmp_path: Path
) -> None:
    today = datetime.now(UTC).date()
    import_lines(
        tmp_path,
        "osm,node/3,Üç,closed,2020-01-01,",
        f"osm,node/4,Kafe,open,{today},",
    )
    path = tmp_path / "list.csv"

    assert run_list(path) == 0

    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    header, *lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert header.startswith(HEADER + ",address,phone,website,distance_m,map_link")
    rows = read(path)
    # Unconfirmed ones first, then those that only OSM confirms
    assert [row["name"] for row in rows] == ["Bir", "Dörd", "İki"]
    assert rows[1]["website"] == "https://www.facebook.com/1"
    assert rows[0]["map_link"].startswith("https://www.google.com/maps/search/?api=1&query=40.37")

    # Filled in and copied with all its columns
    answer = lines[1].replace("Dörd,,,", f"Dörd,open,{today},")
    assert import_lines(tmp_path, answer) == 0
    assert stored(session) == {"ab-1": ("open", today, None)}


def test_the_list_can_be_limited_to_a_category(tmp_path: Path) -> None:
    path = tmp_path / "list.csv"

    assert run_list(path, "--category", "cafe") == 0

    assert [row["name"] for row in read(path)] == ["Kafe"]


def test_a_list_with_answers_is_not_overwritten(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "list.csv"
    assert run_list(path) == 0
    assert run_list(path) == 0  # nothing filled in yet
    text = path.read_text(encoding="utf-8-sig").replace("Bir,,,", "Bir,open,2026-12-20,")
    path.write_text(text, encoding="utf-8")

    assert run_list(path) == 1

    assert "already has answers" in caplog.text
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    ("option", "value"), [("--lat", "91"), ("--radius-m", "0"), ("--category", "hotel")]
)
def test_bad_options_are_refused(tmp_path: Path, option: str, value: str) -> None:
    with pytest.raises(SystemExit):
        run_list(tmp_path / "list.csv", option, value)
