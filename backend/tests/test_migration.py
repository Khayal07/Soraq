from datetime import date
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Place, PlaceFact


def make_place(osm_type: str = "node", osm_id: int = 1) -> Place:
    return Place(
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


def test_migration_can_be_undone_and_reapplied(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert not inspect(engine).has_table("places")
    assert not inspect(engine).has_table("place_facts")

    command.upgrade(alembic_config, "head")
    assert inspect(engine).has_table("places")
    assert inspect(engine).has_table("place_facts")


def test_models_match_the_migrations(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises if a new migration would be generated
