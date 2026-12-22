from datetime import date
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Place, PlaceCheck, PlaceFact


def make_place(osm_type: str = "node", osm_id: int = 1) -> Place:
    return Place(
        source="osm",
        source_id=f"{osm_type}/{osm_id}",
        osm_type=osm_type,
        osm_id=osm_id,
        category="cafe",
        raw_tags={"amenity": "cafe"},
        geom="SRID=4326;POINT(49.8366 40.3710)",
    )


def test_places_table_has_the_expected_columns(engine: Engine) -> None:
    columns = {column["name"] for column in inspect(engine).get_columns("places")}

    assert columns == {
        "id",
        "source",
        "source_id",
        "source_updated_at",
        "osm_type",
        "osm_id",
        "name",
        "name_az",
        "name_ru",
        "name_en",
        "category",
        "raw_tags",
        "geom",
        "address",
        "opening_hours",
        "phone",
        "website",
        "filled_contacts",
        "attributes",
        "created_at",
        "updated_at",
    }


def test_geom_is_a_geography_point_with_a_gist_index(session: Session) -> None:
    geom_type = session.scalar(
        text(
            "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
            "WHERE attrelid = 'places'::regclass AND attname = 'geom'"
        )
    )
    index_defs = session.scalars(
        text("SELECT indexdef FROM pg_indexes WHERE tablename = 'places'")
    ).all()

    assert geom_type == "geography(Point,4326)"
    assert sum("USING gist (geom)" in definition for definition in index_defs) == 1


def test_same_osm_object_cannot_be_stored_twice(session: Session) -> None:
    session.add(make_place("node", 1))
    session.add(make_place("way", 1))  # same number, different object: allowed
    session.commit()

    session.add(make_place("node", 1))
    with pytest.raises(IntegrityError):
        session.commit()


def make_fact(place_id: int, **changes: Any) -> PlaceFact:  # noqa: ANN401
    values = {
        "place_id": place_id,
        "attribute": "hookah",
        "value": True,
        "source_url": "https://example.com",
        "source_type": None,
        "confidence": "medium",
        "checked_at": date(2026, 12, 18),
        "method": "web_catalog",
    }
    return PlaceFact(**(values | changes))


@pytest.fixture
def place_id(session: Session) -> int:
    place = make_place()
    session.add(place)
    session.commit()
    return place.id


def test_a_place_has_one_fact_per_attribute(session: Session, place_id: int) -> None:
    session.add_all([make_fact(place_id), make_fact(place_id, attribute="wifi")])
    session.commit()
    session.expunge_all()

    session.add(make_fact(place_id, value=False))
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(
    "changes",
    [{"confidence": "sure"}, {"method": "guess"}, {"source_url": None}, {"place_id": 999}],
)
def test_broken_facts_are_refused(session: Session, place_id: int, changes: dict[str, Any]) -> None:
    session.add(make_fact(**({"place_id": place_id} | changes)))
    with pytest.raises(IntegrityError):
        session.commit()


def test_facts_go_away_with_their_place(session: Session, place_id: int) -> None:
    session.add(make_fact(place_id))
    session.commit()

    session.execute(text("DELETE FROM places"))
    assert session.scalar(text("SELECT count(*) FROM place_facts")) == 0


# --- sources and checks ---


def make_overture_place(source_id: str = "0a1b", **changes: Any) -> Place:  # noqa: ANN401
    values = {
        "source": "overture",
        "source_id": source_id,
        "category": "cafe",
        "raw_tags": {},
        "geom": "SRID=4326;POINT(49.8366 40.3710)",
    }
    return Place(**(values | changes))


def test_overture_places_have_no_osm_id(session: Session) -> None:
    session.add_all([make_overture_place("a"), make_overture_place("b")])
    session.commit()

    session.add(make_overture_place("a"))
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "osm"},  # without an OSM id
        {"osm_type": "node", "osm_id": 5},
        {"osm_type": "node"},
        {"source": "somewhere"},
    ],
)
def test_source_and_osm_id_must_fit(session: Session, changes: dict[str, Any]) -> None:
    session.add(make_overture_place(**changes))
    with pytest.raises(IntegrityError):
        session.commit()


def test_a_check_is_open_or_closed(session: Session, place_id: int) -> None:
    session.add(PlaceCheck(place_id=place_id, status="maybe", checked_at=date(2026, 12, 22)))
    with pytest.raises(IntegrityError):
        session.commit()


def test_the_source_migration_keeps_ids_and_facts(
    engine: Engine, session: Session, alembic_config: Config
) -> None:
    session.close()
    command.downgrade(alembic_config, "0003")
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO places (id, osm_type, osm_id, category, raw_tags, geom, phone)"
                    " OVERRIDING SYSTEM VALUE VALUES"
                    " (7, 'node', 70, 'bar', '{}', 'SRID=4326;POINT(49.8 40.3)', '123'),"
                    " (9, 'way', 70, 'cafe', '{}', 'SRID=4326;POINT(49.8 40.3)', NULL)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO place_facts VALUES"
                    " (9, 'hookah', true, 'https://a.az', NULL, 'high', '2026-12-18', 'manual')"
                )
            )
    finally:
        command.upgrade(alembic_config, "head")

    with engine.begin() as conn:
        places = conn.execute(
            text(
                "SELECT id, source, source_id, osm_type, osm_id, phone, source_updated_at"
                " FROM places ORDER BY id"
            )
        ).all()
        facts = conn.execute(text("SELECT place_id, attribute, value FROM place_facts")).all()
    assert [tuple(row) for row in places] == [
        (7, "osm", "node/70", "node", 70, "123", None),
        (9, "osm", "way/70", "way", 70, None, None),
    ]
    assert [tuple(row) for row in facts] == [(9, "hookah", True)]


def test_undoing_the_source_migration_drops_only_overture_places(
    engine: Engine, session: Session, alembic_config: Config
) -> None:
    session.add_all([make_place(), make_overture_place()])
    session.commit()
    session.close()
    command.downgrade(alembic_config, "0003")
    try:
        with engine.begin() as conn:
            left = conn.execute(text("SELECT osm_type, osm_id FROM places")).all()
    finally:
        command.upgrade(alembic_config, "head")

    assert [tuple(row) for row in left] == [("node", 1)]


def test_migration_can_be_undone_and_reapplied(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert not inspect(engine).has_table("places")
    assert not inspect(engine).has_table("place_facts")
    assert not inspect(engine).has_table("place_checks")

    command.upgrade(alembic_config, "head")
    assert inspect(engine).has_table("places")
    assert inspect(engine).has_table("place_facts")
    assert inspect(engine).has_table("place_checks")


def test_models_match_the_migrations(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises if a new migration would be generated
