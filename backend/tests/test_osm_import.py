import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Place
from app.services.osm_import import (
    build_attribute_report,
    build_report,
    parse_elements,
    upsert_places,
)
from app.services.overpass import BAKU_RAIONS, cache_path
from tests.conftest import BACKEND_DIR


def node(osm_id: int, **tags: str) -> dict[str, Any]:
    return {
        "type": "node",
        "id": osm_id,
        "lat": 40.3710,
        "lon": 49.8366,
        "tags": {"amenity": "cafe"} | {key.replace("__", ":"): v for key, v in tags.items()},
    }


def import_elements(session: Session, *elements: dict[str, Any]) -> None:
    rows, _ = parse_elements(elements)
    upsert_places(session, rows)
    session.commit()


# --- parsing ---


def test_node_becomes_a_row() -> None:
    element = node(
        7,
        name="Çay Evi",
        name__az="Çay Evi",
        name__ru="Чайная",
        name__en="Tea House",
        addr__street="Nizami küçəsi",
        addr__housenumber="12",
        addr__city="Bakı",
        opening_hours="Mo-Su 10:00-23:00",
        phone="+994 12 000 00 00",
        website="https://example.com",
    )

    [row], skipped = parse_elements([element])

    assert skipped == 0
    assert (row.osm_type, row.osm_id) == ("node", 7)
    assert (row.lat, row.lng) == (40.3710, 49.8366)
    assert (row.name, row.name_az, row.name_ru, row.name_en) == (
        "Çay Evi",
        "Çay Evi",
        "Чайная",
        "Tea House",
    )
    assert (row.category, row.category_source) == ("chayxana", "name")
    assert row.address == "Nizami küçəsi 12, Bakı"
    assert row.opening_hours == "Mo-Su 10:00-23:00"
    assert row.phone == "+994 12 000 00 00"
    assert row.website == "https://example.com"
    assert row.raw_tags == element["tags"]
    assert row.attributes == {"late_night": False}


def test_attributes_come_from_the_tags() -> None:
    tags = {"internet_access": "wlan", "cuisine": "cake", "opening_hours": "Th-Sa 21:00-02:00"}
    [row], _ = parse_elements([node(1, **tags)], week_start=date(2026, 12, 14))

    assert row.attributes == {"wifi": True, "desserts": True, "late_night": True}


def test_the_last_edit_comes_from_the_object() -> None:
    [row], _ = parse_elements([node(1) | {"timestamp": "2023-06-25T14:27:31Z"}])

    assert row.edited_at == datetime(2023, 6, 25, 14, 27, 31, tzinfo=UTC)
    assert parse_elements([node(1)])[0][0].edited_at is None


def test_way_uses_its_center() -> None:
    way = {
        "type": "way",
        "id": 8,
        "center": {"lat": 40.4, "lon": 49.9},
        "tags": {"amenity": "bar"},
    }

    [row], _ = parse_elements([way])

    assert (row.osm_type, row.lat, row.lng) == ("way", 40.4, 49.9)


def test_name_falls_back_to_a_translation() -> None:
    names = [
        parse_elements([node(1, **tags)])[0][0].name
        for tags in (
            {"name__en": "Texas"},
            {"name__ru": "Мугань"},
            {"name__en": "Tea", "name__az": "Çay"},
            {},
        )
    ]

    assert names == ["Texas", "Мугань", "Çay", None]


def test_contact_tags_are_used_when_the_plain_ones_are_missing() -> None:
    [row], _ = parse_elements([node(1, contact__phone="123", contact__website="https://a.az")])

    assert (row.phone, row.website) == ("123", "https://a.az")


def test_address_needs_a_street() -> None:
    [row], _ = parse_elements([node(1, addr__city="Bakı", addr__housenumber="5")])

    assert row.address is None


def test_elements_without_coordinates_are_skipped_and_counted() -> None:
    broken = {"type": "way", "id": 9, "tags": {"amenity": "cafe"}}

    rows, skipped = parse_elements([{"type": "area", "id": 1}, broken, node(1)])

    assert [row.osm_id for row in rows] == [1]
    assert skipped == 1


def test_repeated_elements_are_kept_once() -> None:
    rows, _ = parse_elements([node(1), node(1)])

    assert len(rows) == 1


# --- saving ---


def test_importing_twice_creates_no_duplicates(session: Session) -> None:
    elements = [node(osm_id) for osm_id in range(1, 1203)]  # more than one batch

    import_elements(session, *elements)
    import_elements(session, *elements)

    assert session.scalar(select(func.count()).select_from(Place)) == 1202


def test_changed_tags_update_the_row(session: Session) -> None:
    import_elements(session, node(1, name="Old", phone="123"))
    before = session.scalars(select(Place)).one()
    place_id, created_at, updated_at = before.id, before.created_at, before.updated_at
    session.expunge_all()

    import_elements(session, node(1, name="Çayxana"))

    after = session.scalars(select(Place)).one()
    assert (after.name, after.category, after.phone) == ("Çayxana", "chayxana", None)
    assert after.raw_tags == {"amenity": "cafe", "name": "Çayxana"}
    assert (after.id, after.created_at) == (place_id, created_at)
    assert after.updated_at > updated_at


def test_attributes_are_stored_and_updated(session: Session) -> None:
    import_elements(session, node(1, internet_access="wlan", outdoor_seating="no"))
    assert session.scalars(select(Place)).one().attributes == {
        "wifi": True,
        "outdoor_seating": False,
    }
    session.expunge_all()

    import_elements(session, node(1))

    assert session.scalars(select(Place)).one().attributes == {}


def test_an_import_leaves_other_sources_and_filled_contacts_alone(session: Session) -> None:
    import_elements(session, node(1, name="Buta"))
    filled = {"phone": {"value": "123", "source": "overture", "source_id": "a"}}
    session.scalars(select(Place)).one().filled_contacts = filled
    session.add(
        Place(
            source="overture",
            source_id="b",
            name="Tuqay",
            category="chayxana",
            raw_tags={},
            geom="SRID=4326;POINT(49.8366 40.3710)",
        )
    )
    session.commit()
    session.expunge_all()

    import_elements(session, node(1, name="Buta Kafe") | {"timestamp": "2026-12-01T00:00:00Z"})

    osm, overture = session.scalars(select(Place).order_by(Place.id))
    assert (osm.source, osm.source_id, osm.name) == ("osm", "node/1", "Buta Kafe")
    assert osm.source_updated_at == datetime(2026, 12, 1, tzinfo=UTC)
    assert osm.filled_contacts == filled
    assert (overture.source, overture.name) == ("overture", "Tuqay")


def test_coordinates_are_stored_in_the_right_order(session: Session) -> None:
    import_elements(session, node(1))

    lat, lng = session.execute(
        text("SELECT ST_Y(geom::geometry), ST_X(geom::geometry) FROM places")
    ).one()
    assert (lat, lng) == (40.3710, 49.8366)


# --- report ---


def report_for(*elements: dict[str, Any]) -> str:
    rows, skipped = parse_elements(elements)
    return build_report(rows, area="raions", data_timestamp="2026-12-16T00:00:00Z", skipped=skipped)


def test_report_numbers() -> None:
    report = report_for(
        node(1, name="Çay Evi", opening_hours="24/7"),
        node(2, name__en="Texas"),
        node(3, cuisine="tea"),
        node(4, name="Firuze", amenity="restaurant"),
    )

    assert "| Places | 4 | 100% |" in report
    assert "| With a `name` tag | 2 | 50% |" in report
    assert "| With a name in any language | 3 | 75% |" in report
    assert "| With `opening_hours` | 1 | 25% |" in report
    assert "| Category from tags | 3 | 75% |" in report
    assert "| Category from name matching | 1 | 25% |" in report
    # places, % with a name, % with opening_hours, from tags, from name
    assert "| chayxana | 2 | 50% | 50% | 1 | 1 |" in report
    assert "| restaurant | 1 | 100% | 0% | 1 | 0 |" in report
    assert "| bar | 0 | - | - | 0 | 0 |" in report
    assert "© OpenStreetMap contributors" in report


def test_attribute_report() -> None:
    rows, _ = parse_elements(
        [
            node(1, internet_access="wlan", opening_hours="Mo-Su 12:00-02:00"),
            node(2, internet_access="no", cuisine="cake", amenity="restaurant"),
            node(3, outdoor_seating="yes", opening_hours="All week 08:30 - 00:00"),
            node(4, opening_hours="Mo-We 10:00-23:59,\nTh-Su 09:00-23:59"),
        ],
        week_start=date(2026, 12, 14),
    )
    report = build_attribute_report(rows)

    # yes, no, unknown
    assert "| wifi | `internet_access` | 1 (25%) | 1 (25%) | 2 (50%) |" in report
    assert "| outdoor_seating | `outdoor_seating` | 1 (25%) | 0 (0%) | 3 (75%) |" in report
    assert "| 1 (25%) | 0 (0%) | 3 (75%) |" in report.split("| desserts |")[1]
    assert "| 1 (25%) | 0 (0%) | 3 (75%) |" in report.split("| late_night |")[1]
    # by category: places, then wifi, outdoor_seating, desserts, late_night
    assert "| cafe | 3 | 1 | 1 | 0 | 1 |" in report
    assert "| restaurant | 1 | 0 | 0 | 1 | 0 |" in report
    assert "| With `opening_hours` | 3 | 75% |" in report
    assert "| Understood | 1 | 25% |" in report
    assert "| Not understood, status unknown | 2 | 50% |" in report
    assert "- `All week 08:30 - 00:00` (1)" in report
    assert "- `Mo-We 10:00-23:59,\\nTh-Su 09:00-23:59` (1)" in report
    assert "© OpenStreetMap contributors" in report


def test_report_lists_lounges_for_review() -> None:
    report = report_for(
        node(11, name="Jardin Lounge"),
        node(12, name__en="Sky | Lounge", amenity="bar"),
        node(13, name="Mr. Smoke Lounge", amenity="hookah_lounge"),
        node(14, name="Qəlyan Lounge"),
        node(15, name="Çay Evi Lounge"),
        node(16, name="Firuze"),
    )

    review = report.split('### "Lounge" in the name')[1].split("###")[0]
    url = "https://www.openstreetmap.org/node"
    assert "2 places" in review
    assert f"| Jardin Lounge | cafe | [node/11]({url}/11) |" in review
    assert f"| Sky \\| Lounge | bar | [node/12]({url}/12) |" in review
    for osm_id in (13, 14, 15, 16):
        assert f"node/{osm_id}" not in review


def test_lounge_list_shows_the_name_that_matched() -> None:
    report = report_for(node(21, name="KƏKOTU", name__en="Kekotu Cafe Lounge"))

    assert "| KƏKOTU (Kekotu Cafe Lounge) | cafe |" in report


def test_report_lists_places_matched_by_the_tea_word_for_review() -> None:
    report = report_for(
        node(31, name="Troya Çay"),
        node(32, name="Lider", name__ru="Чай Лидер"),
        node(33, name="Xan Çay Evi"),
        node(34, name="Sakit", cuisine="tea"),
        node(35, name="Firuze"),
    )

    review = report.split('### "Çay" as a separate word in the name')[1]
    url = "https://www.openstreetmap.org/node"
    assert "2 places" in review
    assert f"| Troya Çay | chayxana | [node/31]({url}/31) |" in review
    assert f"| Lider (Чай Лидер) | chayxana | [node/32]({url}/32) |" in review
    for osm_id in (33, 34, 35):
        assert f"node/{osm_id}" not in review


# --- command line ---


def test_command_line_import(session: Session, tmp_path: Path) -> None:
    """Runs the real script twice, on a cached response and a console that can't print "ə"."""
    areas = [{"type": "area", "id": 3_600_000_000 + relation} for relation in BAKU_RAIONS]
    elements = [*areas, node(1, name="Nəsimi Lounge"), node(2, name="Чайная")]
    cache_path("raions", tmp_path).write_text(json.dumps({"elements": elements}), encoding="utf-8")
    report_path = tmp_path / "docs" / "report.md"
    attribute_report_path = tmp_path / "docs" / "attributes.md"
    options = ["--report", str(report_path), "--attribute-report", str(attribute_report_path)]

    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-m", "scripts.import_osm", *options],
            cwd=BACKEND_DIR,
            env=os.environ
            | {"RAW_DATA_DIR": str(tmp_path), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
            capture_output=True,
            encoding="utf-8",
        )
        assert result.returncode == 0, result.stderr

    assert "Nəsimi Lounge" in result.stdout
    assert "Nəsimi Lounge" in report_path.read_text(encoding="utf-8")
    assert "| wifi |" in attribute_report_path.read_text(encoding="utf-8")
    assert session.scalar(select(func.count()).select_from(Place)) == 2
