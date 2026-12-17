from collections.abc import Collection, Sequence
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import ColumnElement, Row, cast, func, or_, select, text
from sqlalchemy.orm import Session

from app.models import Place
from app.services.categories import AZERBAIJANI_LETTERS, PLAIN_LETTERS, Category, normalize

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
    radius_m: int,
    limit: int | None,
    categories: Collection[Category] = (),
    name_query: str | None = None,
) -> Sequence[Row[Any]]:
    """Places within the radius, closest first, each with its `distance_m` and `attributes`.

    No limit means all of them. No categories means any category. `name_query` matches any part
    of any name field.
    """
    origin = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
    distance = func.ST_Distance(Place.geom, origin).label("distance_m")
    query = (
        select(*_SUMMARY_COLUMNS, Place.attributes, distance)
        .where(func.ST_DWithin(Place.geom, origin, radius_m))
        .order_by(distance, Place.id)
        .limit(limit)
    )
    if categories:
        query = query.where(Place.category.in_([category.value for category in categories]))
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
