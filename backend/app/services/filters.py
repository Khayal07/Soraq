import logging
import unicodedata
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, model_validator

from app.services.brands import canonical_brand
from app.services.categories import Category
from app.services.log_safety import is_identifier

logger = logging.getLogger(__name__)

MIN_RADIUS_M = 100
MAX_RADIUS_M = 10_000


class Attribute(StrEnum):
    QUIET = "quiet"
    WIFI = "wifi"
    OUTDOOR_SEATING = "outdoor_seating"
    SHOWS_FOOTBALL = "shows_football"
    LATE_NIGHT = "late_night"
    CHEAP = "cheap"
    FAMILY_FRIENDLY = "family_friendly"
    HOOKAH = "hookah"
    STUDY_FRIENDLY = "study_friendly"
    GROUP_FRIENDLY = "group_friendly"
    BOARD_GAMES = "board_games"
    DESSERTS = "desserts"


def clean_text(text: str) -> str:
    """Remove control characters and broken Unicode, and collapse whitespace."""
    return " ".join(
        "".join(
            " " if unicodedata.category(char) in ("Cc", "Cs") else char for char in text
        ).split()
    )


def limit_radius(meters: int) -> int:
    return min(max(meters, MIN_RADIUS_M), MAX_RADIUS_M)


def _drop_unknown_attributes(value: Any) -> Any:  # noqa: ANN401
    if not isinstance(value, list | tuple):
        return value
    known = tuple(Attribute(item) for item in value if item in list(Attribute))
    if len(known) < len(value):
        unknown = [
            item if is_identifier(item) else "(not shown)" for item in value if item not in known
        ]
        logger.warning("Dropped unknown attributes: %s", unknown)
    return known


class SearchFilters(BaseModel):
    """What the person is looking for."""

    model_config = ConfigDict(strict=True, extra="forbid")

    intent: Literal["search", "unsupported"]
    categories: tuple[Category, ...]
    attributes: Annotated[tuple[Attribute, ...], BeforeValidator(_drop_unknown_attributes)]
    # Limited here and not in the schema: strict JSON modes enforce a maximum digit by digit,
    # so the model would turn 15000 into 1500 without anyone noticing.
    radius_m: Annotated[int, AfterValidator(limit_radius)] | None
    open_now: bool
    name_query: Annotated[str, AfterValidator(clean_text), AfterValidator(canonical_brand)] | None

    @model_validator(mode="after")
    def _make_consistent(self) -> Self:
        if self.intent == "unsupported":
            self.categories, self.attributes = (), ()
            self.radius_m, self.open_now, self.name_query = None, False, None
            return self

        categories, attributes = list(self.categories), list(self.attributes)
        if Category.HOOKAH_LOUNGE in categories:
            attributes.append(Attribute.HOOKAH)
        elif Attribute.HOOKAH in attributes and Category.TOBACCO_SHOP not in categories:
            categories.append(Category.HOOKAH_LOUNGE)
        # dict.fromkeys drops repeats and keeps the order
        self.categories = tuple(dict.fromkeys(categories))
        self.attributes = tuple(dict.fromkeys(attributes))
        self.name_query = self.name_query or None
        return self

    def narrows_the_search(self) -> bool:
        """False if every place nearby would fit."""
        return bool(
            self.categories or self.attributes or self.name_query or self.radius_m or self.open_now
        )
