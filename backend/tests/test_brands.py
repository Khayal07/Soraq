import pytest

from app.services.brands import BRAND_SPELLINGS, canonical_brand
from app.services.filters import SearchFilters


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("макдональдс", "McDonald's"),
        ("Макдоналдс", "McDonald's"),
        ("makdonalds", "McDonald's"),
        ("McDonalds", "McDonald's"),
        ("McDonald’s", "McDonald's"),
        ("кфс", "KFC"),
        ("KFC", "KFC"),
        ("Бургер Кинг", "Burger King"),
        ("бургер-кинг", "Burger King"),
        ("старбакс", "Starbucks"),
        ("Старбакс  Кофе", "Starbucks"),
        ("Gloria Jeans", "Gloria Jean's"),
        ("глория джинс", "Gloria Jean's"),
        ("папа джонс", "Papa John's"),
        ("доминос", "Domino's"),
        ("SİNABON", "Cinnabon"),
        ("коста кофе", "Costa"),
        ("попайс", "Popeyes"),
        ("секонд кап", "Second Cup"),
    ],
)
def test_known_spellings_become_the_brand_name(name: str, expected: str) -> None:
    assert canonical_brand(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "Malacannes",
        "Şah Plov",
        "Qloriya",  # another place in Baku, not Gloria Jean's
        "Глория",
        "Domino Pizza",  # another place in Baku, not Domino's
        "Black Starburger",
        # only the whole name counts
        "макдональдс 28 Mall",
        "кафе старбакс",
        "KFC Fəvvarələr Meydanı",
        "макдо",
        "",
    ],
)
def test_other_names_stay_as_they_are(name: str) -> None:
    assert canonical_brand(name) == name


def test_every_brand_keeps_its_own_name() -> None:
    for brand in BRAND_SPELLINGS:
        assert canonical_brand(brand) == brand
        assert canonical_brand(brand.lower()) == brand


def test_every_spelling_leads_to_its_own_brand() -> None:
    for brand, spellings in BRAND_SPELLINGS.items():
        assert [canonical_brand(item) for item in spellings] == [brand] * len(spellings)


def test_filters_of_any_parser_use_the_brand_name() -> None:
    filters = SearchFilters(
        intent="search",
        categories=(),
        attributes=(),
        radius_m=None,
        open_now=False,
        name_query=" макдональдс ",
    )

    assert filters.name_query == "McDonald's"
