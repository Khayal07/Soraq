from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BeforeValidator
from sqlalchemy import Row
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas import CategoryCount, NearbyPlace, PlaceDetail
from app.services import places
from app.services.categories import Category

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
# "category=" with no value means the same as leaving it out
OptionalCategory = Annotated[Category | None, BeforeValidator(lambda value: value or None)]


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(session: SessionDep) -> list[CategoryCount]:
    counts = places.count_by_category(session)
    return [CategoryCount(category=category, count=count) for category, count in counts.items()]


@router.get("/places/nearby", response_model=list[NearbyPlace])
def list_nearby_places(
    session: SessionDep,
    lat: Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)],
    lng: Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)],
    radius_m: Annotated[int, Query(ge=1, le=10_000)] = 1000,
    category: Annotated[OptionalCategory, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Sequence[Row[Any]]:
    return places.find_nearby(session, lat, lng, radius_m, category, limit)


@router.get("/places/{place_id}", response_model=PlaceDetail)
def read_place(session: SessionDep, place_id: Annotated[int, Path(ge=1, le=2**63 - 1)]) -> Row[Any]:
    place = places.get_place(session, place_id)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")
    return place
