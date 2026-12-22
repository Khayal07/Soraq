from collections.abc import Collection, Sequence
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import ColumnElement, Row, cast, exists, func, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.models import Place, PlaceFact
from app.services.categories import AZERBAIJANI_LETTERS, PLAIN_LETTERS, Category, normalize
from app.services.filters import Attribute

_POINT = Place.geom.cast(Geometry)
_SUMMARY_COLUMNS = (
    Place.id,
    Place.name,
    Place.name_az,
    Place.name_ru,
    Place.name_en,
    Place.category,
    func.ST_Y(_POINT).label("lat"),
    func.ST_X(_POINT).label("lng"),
    Place.address,
    Place.opening_hours,
    Place.phone,
    Place.website,
)
# {"hookah": {"value": true, "source_url": ..., "confidence": ...}}, or null without any fact
_FACTS = (
    select(
        func.jsonb_object_agg(
            PlaceFact.attribute,
            func.jsonb_build_object(
                "value",
                PlaceFact.value,
                "source_url",
                PlaceFact.source_url,
                "confidence",
                PlaceFact.confidence,
            ),
            type_=JSONB,
        )
    )
    .where(PlaceFact.place_id == Place.id)
    .scalar_subquery()
    .label("facts")
)


def normalized(column: ColumnElement[Any]) -> ColumnElement[str]:
    """normalize() from categories.py in SQL, without collapsing whitespace."""
    # Letters go first: lower("İ") would turn into two characters.
    letters = "İ" + AZERBAIJANI_LETTERS + AZERBAIJANI_LETTERS.upper()
    plain = "i" + PLAIN_LETTERS + PLAIN_LETTERS
    return func.lower(func.translate(func.normalize(column, text("NFC")), letters, plain))


def find_nearby(
    session: Session,
    lat: float,
    lng: float,
    radius_m: int | None,
    limit: int | None,
    categories: Collection[Category] = (),
    name_query: str | None = None,
    or_known_for: Attribute | None = None,
) -> Sequence[Row[Any]]:
    """Places within the radius, closest first, each with `distance_m`, `attributes` and `facts`.

    No radius means all of Baku. No limit means all of them. No categories means any category.
    `or_known_for` adds places of other categories that have this attribute according to a stored
    fact. `name_query` matches any part of any name field.
    """
    origin = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
    distance = func.ST_Distance(Place.geom, origin).label("distance_m")
    query = (
        select(*_SUMMARY_COLUMNS, Place.attributes, _FACTS, distance)
        .order_by(distance, Place.id)
        .limit(limit)
    )
    if radius_m is not None:
        query = query.where(func.ST_DWithin(Place.geom, origin, radius_m))
    if categories:
        fits = Place.category.in_([category.value for category in categories])
        if or_known_for:
            has_fact = exists().where(
                PlaceFact.place_id == Place.id,
                PlaceFact.attribute == or_known_for.value,
                PlaceFact.value,
            )
            fits = or_(fits, has_fact)
        query = query.where(fits)
    if name_query:
        # strpos instead of LIKE: "%" and "_" have no special meaning
        needle = normalize(name_query)
        names = (Place.name, Place.name_az, Place.name_ru, Place.name_en)
        query = query.where(or_(*(func.strpos(normalized(name), needle) > 0 for name in names)))
    return session.execute(query).all()


def get_place(session: Session, place_id: int) -> Row[Any] | None:
    query = select(*_SUMMARY_COLUMNS, Place.osm_type, Place.osm_id).where(Place.id == place_id)
    return session.execute(query).one_or_none()


def count_by_category(session: Session) -> dict[Category, int]:
    """Every category, including those without places."""
    rows = session.execute(select(Place.category, func.count()).group_by(Place.category)).all()
    counts = {name: count for name, count in rows}
    return {category: counts.get(category.value, 0) for category in Category}
