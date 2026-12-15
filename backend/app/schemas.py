from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.services.categories import Category


class CategoryCount(BaseModel):
    category: Category
    count: int


class PlaceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    name_az: str | None
    name_ru: str | None
    name_en: str | None
    category: Category
    lat: float
    lng: float
    address: str | None
    opening_hours: str | None
    phone: str | None
    website: str | None


class NearbyPlace(PlaceSummary):
    distance_m: Annotated[float, AfterValidator(lambda meters: round(meters, 1))]


class PlaceDetail(PlaceSummary):
    osm_type: str
    osm_id: int
