from collections.abc import Sequence
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import Row, cast, func, select
from sqlalchemy.orm import Session

from app.models import Place
from app.services.categories import Category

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


def find_nearby(
    session: Session, lat: float, lng: float, radius_m: int, category: Category | None, limit: int
) -> Sequence[Row[Any]]:
    """Places within the radius, closest first, each with its `distance_m`."""
    origin = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
    distance = func.ST_Distance(Place.geom, origin).label("distance_m")
    query = (
        select(*_SUMMARY_COLUMNS, distance)
        .where(func.ST_DWithin(Place.geom, origin, radius_m))
        .order_by(distance, Place.id)
        .limit(limit)
    )
    if category is not None:
        query = query.where(Place.category == category.value)
    return session.execute(query).all()


def get_place(session: Session, place_id: int) -> Row[Any] | None:
    query = select(*_SUMMARY_COLUMNS, Place.osm_type, Place.osm_id).where(Place.id == place_id)
    return session.execute(query).one_or_none()


def count_by_category(session: Session) -> dict[Category, int]:
    """Every category, including those without places."""
    rows = session.execute(select(Place.category, func.count()).group_by(Place.category)).all()
    counts = {name: count for name, count in rows}
    return {category: counts.get(category.value, 0) for category in Category}
