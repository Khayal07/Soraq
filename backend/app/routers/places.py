from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BeforeValidator
from sqlalchemy import Row

from app.db import SessionDep
from app.schemas import CategoryCount, Latitude, Limit, Longitude, NearbyPlace, PlaceDetail
from app.services import places
from app.services.categories import Category

router = APIRouter(prefix="/api")

# "category=" with no value means the same as leaving it out
OptionalCategory = Annotated[Category | None, BeforeValidator(lambda value: value or None)]


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(session: SessionDep) -> list[CategoryCount]:
    counts = places.count_by_category(session)
    return [CategoryCount(category=category, count=count) for category, count in counts.items()]


@router.get("/places/nearby", response_model=list[NearbyPlace])
def list_nearby_places(
    session: SessionDep,
    lat: Annotated[Latitude, Query()],
    lng: Annotated[Longitude, Query()],
    radius_m: Annotated[int, Query(ge=1, le=10_000)] = 1000,
    category: Annotated[OptionalCategory, Query()] = None,
    limit: Annotated[Limit, Query()] = 20,
) -> Sequence[Row[Any]]:
    categories = [category] if category else []
    return places.find_nearby(session, lat, lng, radius_m, limit, categories)


@router.get("/places/{place_id}", response_model=PlaceDetail)
def read_place(session: SessionDep, place_id: Annotated[int, Path(ge=1, le=2**63 - 1)]) -> Row[Any]:
    place = places.get_place(session, place_id)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")
    return place
