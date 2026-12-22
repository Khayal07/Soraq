"""The Overture import, on small fixtures: never the network, never the main database."""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Place, PlaceCheck, PlaceFact
from app.services.overpass import (
    BAKU_RAIONS,
    OverpassError,
    boundaries_path,
    fetch_boundaries,
    raion_lines,
)
from app.services.overture import OvertureError, OverturePlace, latest_release, raw_path
from app.services.overture_import import (
    Changes,
    TooManyRemovedError,
    bounding_box,
    doubtful_csv,
    keep_inside,
    save_places,
    select_places,
)
from tests.conftest import BACKEND_DIR
from tests.overture_data import overture, raw_row
from tests.test_osm_import import import_elements, node
from tests.test_places_api import LAT, LNG, place

RELEASE = "2026-12-16.0"


def run(session: Session, *places: OverturePlace, force: bool = False) -> Changes:
    changes = save_places(session, select_places(session, places), force=force)
    session.commit()
    session.expunge_all()
    return changes


def stored(session: Session, source: str = "overture") -> dict[str, Place]:
    query = select(Place).where(Place.source == source).order_by(Place.source_id)
    return {item.source_id: item for item in session.scalars(query)}


# --- new places ---


def test_a_new_place_is_stored(session: Session) -> None:
    run(
        session,
        overture(
            "a", "Tuqay", phone="+994501112233", website="https://www.facebook.com/1",
            address="Nizami 1", confidence=0.61234,
        ),
    )  # fmt: skip

    [item] = stored(session).values()
    assert (item.source, item.source_id, item.osm_type, item.osm_id) == (
        "overture",
        "a",
        None,
        None,
    )
    assert (item.name, item.category, item.phone) == ("Tuqay", "chayxana", "+994501112233")
    assert (item.website, item.address) == ("https://www.facebook.com/1", "Nizami 1")
    assert item.source_updated_at is None  # the delivery date says nothing about the place
    assert item.raw_tags == {
        "type": "tea_room",
        "confidence": 0.612,
        "dataset": "meta",
        "license": "CDLA-Permissive-2.0",
    }


def test_what_is_left_out(session: Session) -> None:
    selection = select_places(
        session,
        [
            overture("a", "Tuqay", confidence=0.5),
            overture("b", "Mado", "cafe", 400, confidence=0.69),
            overture("c", "Kishmish", "cafe", 800, dataset="Foursquare", license="Apache-2.0"),
            overture("d", "Texnomart", None, 1200),
            *(overture(f"p{i}", f"Yer {i}", "restaurant", 9000) for i in range(10)),
        ],
    )

    assert [item.place.id for item in selection.new] == ["a"]
    assert selection.left_out == {
        "low confidence": 1,
        "licence or closed": 1,
        "another kind of place": 1,
        "default pin": 10,
    }


def test_of_two_entries_for_one_place_the_surer_one_is_kept(session: Session) -> None:
    run(
        session,
        overture("a", "Hubble Bubble", "hookah_bar", confidence=0.6),
        overture("b", "Hubble Bubble", "hookah_bar", 100, confidence=0.7),
        overture("c", "Hubble Bubble", "hookah_bar", 500, confidence=0.6),  # another branch
    )

    assert list(stored(session)) == ["b", "c"]


# --- places that OSM has too ---


@pytest.fixture
def osm(session: Session) -> None:
    session.add_all(
        [
            place(1, "Fincan Çay Evi", "chayxana", 0),
            place(2, "Seto", "restaurant", 2000, phone="111", website="https://seto.az"),
            place(3, None, "cafe", 4000),
        ]
    )
    session.commit()


@pytest.mark.usefixtures("osm")
def test_a_known_place_is_not_added_again_but_gives_its_contacts(session: Session) -> None:
    changes = run(
        session,
        overture("a", "Fincan Tea House", meters_north=200, phone="+994501112233"),
        overture("b", "Fincan Çay Evi", meters_north=-200, website="https://fincan.az"),
        overture("c", "Seto Japanese", "restaurant", 2010, phone="222", website="https://b.az"),
    )

    assert stored(session) == {}
    places = stored(session, "osm")
    assert places["node/1"].filled_contacts == {
        "phone": {"value": "+994501112233", "source": "overture", "source_id": "a"},
        "website": {"value": "https://fincan.az", "source": "overture", "source_id": "b"},
    }
    assert (places["node/1"].phone, places["node/1"].website) == (None, None)
    # Never overwritten
    assert (places["node/2"].phone, places["node/2"].website) == ("111", "https://seto.az")
    assert places["node/2"].filled_contacts == {}
    assert (changes.phones_filled, changes.websites_filled) == (1, 1)


@pytest.mark.usefixtures("osm")
def test_filled_contacts_go_away_with_the_place_they_came_from(session: Session) -> None:
    run(session, overture("a", "Fincan", phone="+994501112233"))
    run(session)

    assert stored(session, "osm")["node/1"].filled_contacts == {}


@pytest.mark.usefixtures("osm")
def test_doubtful_pairs_are_only_listed(session: Session) -> None:
    far = overture("a", "Fincan Çay Evi", meters_north=350, phone="+994501112233")
    selection = select_places(session, [far])
    changes = save_places(session, selection)
    session.commit()

    assert stored(session) == {}
    assert changes.phones_filled == 0
    header, line = doubtful_csv(session, selection).splitlines()
    assert header.startswith("overture_id,overture_name,category")
    assert line.startswith("a,Fincan Çay Evi,chayxana,0.90,,+994501112233,,")
    assert line.endswith(",Fincan Çay Evi,350,1.00,no")


@pytest.mark.usefixtures("osm")
def test_a_second_entry_of_a_known_place_is_not_new_either(session: Session) -> None:
    # The first one matches OSM, the second is too far from OSM's position for that.
    run(
        session,
        overture("a", "Fincan", meters_north=290),
        overture("b", "Fincan", meters_north=430),
    )

    assert stored(session) == {}


# --- running it again ---


@pytest.mark.usefixtures("osm")
def test_importing_twice_changes_nothing(session: Session) -> None:
    places = [
        overture("a", "Tuqay", meters_north=600),
        overture("b", "Tuqay", meters_north=650, confidence=0.8),
        overture("c", "Fincan", phone="+994501112233"),
    ]

    def snapshot() -> list[tuple[Any, ...]]:
        columns = (Place.id, Place.source_id, Place.name, Place.phone, Place.filled_contacts)
        return [tuple(row) for row in session.execute(select(*columns).order_by(Place.id))]

    first = run(session, *places)
    before = snapshot()
    second = run(session, *places)

    assert snapshot() == before
    assert (first.added, first.updated, first.removed) == (1, 0, 0)
    assert (second.added, second.updated, second.removed) == (0, 1, 0)


def test_a_new_release_updates_places_and_keeps_their_ids(session: Session) -> None:
    run(session, overture("a", "Tuqay"))
    place_id = stored(session)["a"].id
    session.expunge_all()

    run(session, overture("a", "Tuqay Çay Evi", phone="123"))

    item = stored(session)["a"]
    assert (item.id, item.name, item.phone) == (place_id, "Tuqay Çay Evi", "123")


def fact(place_id: int) -> PlaceFact:
    return PlaceFact(
        place_id=place_id,
        attribute="hookah",
        value=True,
        source_url="https://a.az",
        confidence="high",
        checked_at=date(2026, 12, 18),
        method="manual",
    )


@pytest.fixture
def three_places(session: Session) -> list[OverturePlace]:
    """One with a hand check, one with a fact and one without either."""
    places = [
        overture("checked", "Tuqay", meters_north=0),
        overture("fact", "Puste", meters_north=500),
        overture("plain", "Titanik", meters_north=1000),
    ]
    run(session, *places)
    items = stored(session)
    check = PlaceCheck(
        place_id=items["checked"].id, status="closed", checked_at=date(2026, 12, 20), note=None
    )
    session.add_all([check, fact(items["fact"].id)])
    session.commit()
    session.expunge_all()
    return places


@pytest.mark.usefixtures("three_places")
def test_a_missing_place_stays_if_somebody_checked_it(session: Session) -> None:
    changes = run(session)

    assert list(stored(session)) == ["checked", "fact"]
    assert (changes.removed, changes.kept) == (1, 2)
    assert len(session.scalars(select(PlaceCheck)).all()) == 1
    assert len(session.scalars(select(PlaceFact)).all()) == 1


def test_a_checked_place_wins_over_a_surer_duplicate(
    session: Session, three_places: list[OverturePlace]
) -> None:
    run(session, *three_places, overture("twin", "Tuqay", meters_north=20, confidence=0.99))
    assert "twin" not in stored(session)
    session.expunge_all()

    # Also when the checked one is gone from the release
    run(session, *three_places[1:], overture("twin", "Tuqay", meters_north=20, confidence=0.99))
    assert list(stored(session)) == ["checked", "fact", "plain"]


def test_losing_most_places_needs_a_yes(session: Session) -> None:
    run(session, *(overture(str(i), f"Yer {name}", meters_north=i * 500) for i, name in NAMES))

    with pytest.raises(TooManyRemovedError, match=r"remove 3 of 4 .* --force"):
        run(session, overture("0", "Yer Tuqay"))
    session.rollback()
    assert len(stored(session)) == 4
    session.expunge_all()

    run(session, overture("0", "Yer Tuqay"), force=True)
    assert list(stored(session)) == ["0"]


NAMES = list(enumerate(["Tuqay", "Puste", "Titanik", "Kanyon"]))


# --- both imports ---


def test_the_imports_do_not_disturb_each_other(session: Session) -> None:
    elements = [node(1, name="Fincan Çay Evi"), node(2, name="Mado", phone="111")]
    places = [
        overture("a", "Fincan", phone="+994501112233"),
        overture("b", "Tuqay", meters_north=900),
    ]

    def snapshot() -> list[tuple[Any, ...]]:
        columns = (
            Place.id, Place.source_id, Place.name, Place.phone, Place.filled_contacts,
            Place.raw_tags,
        )  # fmt: skip
        return [tuple(row) for row in session.execute(select(*columns).order_by(Place.id))]

    import_elements(session, *elements)
    run(session, *places)
    both = snapshot()
    assert len(both) == 3
    import_elements(session, *elements)
    assert snapshot() == both
    run(session, *places)
    assert snapshot() == both


# --- the area ---

SQUARE = [(49.80, 40.35), (49.90, 40.35), (49.90, 40.40), (49.80, 40.40)]


def boundaries() -> dict[str, Any]:
    """One real raion in two pieces, the others are tiny squares far away."""

    def way(points: list[tuple[float, float]], role: str = "outer") -> dict[str, Any]:
        geometry = [{"lon": lng, "lat": lat} for lng, lat in points]
        return {"type": "way", "role": role, "geometry": geometry}

    far = [(51.0, 41.0), (51.001, 41.0), (51.0, 41.001), (51.0, 41.0)]
    elements = [
        {"type": "relation", "id": relation, "members": [way(far)]} for relation in BAKU_RAIONS
    ]
    hole = [(49.85, 40.37), (49.86, 40.37), (49.86, 40.38), (49.85, 40.37)]
    elements[0]["members"] = [
        way(SQUARE[:3]),
        way([SQUARE[2], SQUARE[3], SQUARE[0]]),
        way(hole, "inner"),
        {"type": "node", "role": "admin_centre", "lat": 40.37, "lon": 49.85},
    ]
    return {"elements": elements}


def test_only_places_inside_the_raions_are_kept(session: Session) -> None:
    raions = raion_lines(boundaries())
    places = [
        overture("in", "A", lat=LAT, lng=LNG),
        overture("hole", "B", lat=40.372, lng=49.858),
        overture("out", "C", lat=LAT, lng=49.95),
        overture("in too", "D", lat=40.36, lng=49.89),
    ]

    assert [item.id for item in keep_inside(session, raions, places)] == ["in", "in too"]
    assert bounding_box(raions) == (40.35, 49.80, 41.001, 51.001)


def test_boundaries_are_cached_and_must_be_complete(tmp_path: Path) -> None:
    replies = [{"elements": boundaries()["elements"][1:]}, boundaries()]
    transport = httpx2.MockTransport(lambda _: httpx2.Response(200, json=replies.pop(0)))
    client = httpx2.Client(transport=transport)

    with pytest.raises(OverpassError, match="Binəqədi"):
        fetch_boundaries(tmp_path, "https://overpass.test", client=client)
    assert not boundaries_path(tmp_path).exists()

    first = fetch_boundaries(tmp_path, "https://overpass.test", client=client)
    assert fetch_boundaries(tmp_path, "https://overpass.test", client=client) == first


# --- releases and the command line ---


def test_the_newest_release_comes_from_the_catalog() -> None:
    def client(reply: httpx2.Response) -> httpx2.Client:
        return httpx2.Client(transport=httpx2.MockTransport(lambda _: reply))

    assert latest_release(client(httpx2.Response(200, json={"latest": RELEASE}))) == RELEASE
    for reply in (
        httpx2.Response(503),
        httpx2.Response(200, text="?"),
        httpx2.Response(200, json={}),
    ):
        with pytest.raises(OvertureError, match="--release"):
            latest_release(client(reply))


def write_release(folder: Path, *rows: dict[str, Any]) -> None:
    (folder / "rows.json").write_text(json.dumps(rows), encoding="utf-8")
    columns = {
        "id": "VARCHAR",
        "bbox": "STRUCT(xmin DOUBLE, ymin DOUBLE, xmax DOUBLE, ymax DOUBLE)",
        "confidence": "DOUBLE",
        "names": 'STRUCT("primary" VARCHAR, common MAP(VARCHAR, VARCHAR))',
        "taxonomy": 'STRUCT("primary" VARCHAR, hierarchy VARCHAR[])',
        "sources": "STRUCT(property VARCHAR, dataset VARCHAR, license VARCHAR)[]",
        "phones": "VARCHAR[]",
        "websites": "VARCHAR[]",
        "socials": "VARCHAR[]",
        "addresses": "STRUCT(freeform VARCHAR)[]",
        "operating_status": "VARCHAR",
    }
    target = str(raw_path(RELEASE, folder)).replace("'", "''")
    with duckdb.connect() as connection:
        connection.execute(
            f"COPY (SELECT * FROM read_json(?, columns = ?)) TO '{target}' (FORMAT parquet)",
            [str(folder / "rows.json"), columns],
        )


def run_script(folder: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "scripts.import_overture", "--release", RELEASE, *options],
        cwd=BACKEND_DIR,
        env=os.environ
        | {"RAW_DATA_DIR": str(folder), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
        capture_output=True,
        encoding="utf-8",
    )


def test_command_line_import(session: Session, tmp_path: Path) -> None:
    boundaries_path(tmp_path).write_text(json.dumps(boundaries()), encoding="utf-8")
    write_release(
        tmp_path,
        raw_row("a", "Nəlbəki", names={"primary": "Nəlbəki", "common": {"ru": "Блюдце"}}),
        raw_row("b", "Fincan Çay Evi", phones=["+994501112233"]),
        raw_row("c", "Uzaq", bbox={"xmin": 50.5, "ymin": 40.5, "xmax": 50.5, "ymax": 40.5}),
    )
    report_path = tmp_path / "docs" / "report.md"

    empty = run_script(tmp_path)
    assert empty.returncode == 1
    assert "Run scripts.import_osm first" in empty.stderr

    session.add(place(1, "Fincan", "chayxana", 0))
    session.commit()
    result = run_script(tmp_path, "--report", str(report_path))

    assert result.returncode == 0, result.stderr
    assert "added: 1, updated: 0, removed: 0, kept: 0" in result.stdout
    assert stored(session)["a"].name_ru == "Блюдце"
    report = report_path.read_text(encoding="utf-8")
    assert "| chayxana | 1 | 1 | 2 | 0 | 0 | 2 |" in report
    assert "| Already known from OpenStreetMap | 1 |" in report
    assert "| Phone | 0 | 1 |" in report
    assert "© OpenStreetMap contributors" in report
    assert "own sources in use: meta (CDLA-Permissive-2.0)" in report
    assert (tmp_path / f"overture_doubtful_{RELEASE}.csv").exists()
