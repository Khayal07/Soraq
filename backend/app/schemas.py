from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.services.categories import Category
from app.services.confirmation import ConfirmedBy
from app.services.enrichment_files import Confidence
from app.services.filters import Attribute, SearchFilters, clean_text
from app.services.opening_hours import OpenStatus
from app.services.query_parser import ParserName

Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Limit = Annotated[int, Field(ge=1, le=100)]
Source = Literal["osm", "overture"]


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
    source: Source
    source_id: str
    osm_type: str | None  # null if the place is not from OSM
    osm_id: int | None


class SearchRequest(BaseModel):
    query: Annotated[str, AfterValidator(clean_text), Field(min_length=1, max_length=300)]
    lat: Latitude
    lng: Longitude
    limit: Limit = 20


class FactSource(BaseModel):
    """Where an attribute comes from, if not from the source of the place."""

    attribute: Attribute
    source_url: str
    confidence: Confidence


class SearchResult(NearbyPlace):
    source: Source
    confirmed: bool  # somebody has lately seen or edited it, see confirmed_by
    confirmed_at: date | None
    confirmed_by: ConfirmedBy | None  # an OSM edit is weaker evidence than a hand check
    open_status: OpenStatus
    attributes: dict[Attribute, bool]  # known values only
    score: float
    match_reasons: list[str]
    sources: list[FactSource]


class AppliedFilters(BaseModel):
    categories: tuple[Category, ...]
    radius_m: int | None  # the radius actually used, null if all of Baku was searched
    radius_expanded: bool
    whole_city: bool  # all of Baku was searched, at any distance
    name_query: str | None
    open_now: bool
    attributes: tuple[Attribute, ...]


class NotApplied(BaseModel):
    attribute: Attribute
    reason: Literal["no data yet"]


# unsupported: not about places to eat, drink or smoke. not_understood: the rules found nothing
# to search for, which happens only when the LLM is off or fails.
NotSearched = Literal["unsupported", "not_understood"]


class SearchResponse(BaseModel):
    query: str
    filters: SearchFilters
    parser: ParserName
    not_searched: NotSearched | None  # why no search was made, null if one was
    applied: AppliedFilters | None  # null if no search was made
    not_applied: list[NotApplied]
    message: str | None
    results: list[SearchResult]
