import json
import logging
from typing import Any

import pytest
from pydantic import ValidationError

from app.config import get_settings
from app.services.filters import SearchFilters, clean_text

VALID: dict[str, Any] = {
    "intent": "search",
    "categories": ["chayxana"],
    "attributes": ["quiet"],
    "radius_m": 1500,
    "open_now": False,
    "name_query": None,
}


def parse(**changes: Any) -> SearchFilters:  # noqa: ANN401
    return SearchFilters.model_validate_json(json.dumps(VALID | changes))


def test_tests_never_have_a_real_llm_key() -> None:
    key = get_settings().llm_api_key
    assert key is None or key.get_secret_value() == ""


def test_valid_filters_are_kept_as_they_are() -> None:
    assert parse().model_dump(mode="json") == VALID


@pytest.mark.parametrize(
    "changes",
    [
        {"intent": "chat"},
        {"categories": ["spa"]},
        {"categories": ["cafe", "spa"]},
        {"categories": "cafe"},
        {"attributes": "quiet"},
        {"radius_m": "500"},
        {"radius_m": 500.5},
        {"open_now": "yes"},
        {"name_query": 5},
        {"sort": "distance"},
    ],
)
def test_wrong_values_are_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        parse(**changes)


@pytest.mark.parametrize("field", list(VALID))
def test_every_field_is_required(field: str) -> None:
    incomplete = {key: value for key, value in VALID.items() if key != field}

    with pytest.raises(ValidationError):
        SearchFilters.model_validate_json(json.dumps(incomplete))


@pytest.mark.parametrize(
    ("radius_m", "expected"),
    [(100, 100), (10_000, 10_000), (None, None), (15_000, 10_000), (50, 100), (-5, 100)],
)
def test_radius_is_kept_within_its_limits(radius_m: int | None, expected: int | None) -> None:
    assert parse(radius_m=radius_m).radius_m == expected


def test_schema_for_the_llm_has_no_radius_limits() -> None:
    """With a maximum of 10000, strict JSON modes cut "15000" down to "1500"."""
    radius_schema = json.dumps(SearchFilters.model_json_schema()["properties"]["radius_m"])

    assert "maximum" not in radius_schema
    assert "minimum" not in radius_schema


def test_unknown_attributes_are_dropped_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        filters = parse(attributes=["quiet", "rooftop", 7, "wifi"])

    assert filters.attributes == ("quiet", "wifi")
    assert "rooftop" in caplog.text


def test_repeated_values_are_kept_once() -> None:
    filters = parse(categories=["cafe", "bar", "cafe"], attributes=["wifi", "wifi"])

    assert filters.categories == ("cafe", "bar")
    assert filters.attributes == ("wifi",)


@pytest.mark.parametrize(
    ("categories", "attributes", "expected_categories", "expected_attributes"),
    [
        (["hookah_lounge"], [], ("hookah_lounge",), ("hookah",)),
        ([], ["hookah"], ("hookah_lounge",), ("hookah",)),
        (["restaurant"], ["hookah"], ("restaurant", "hookah_lounge"), ("hookah",)),
        # buying hookah is not smoking it
        (["tobacco_shop"], ["hookah"], ("tobacco_shop",), ("hookah",)),
        (["cafe"], ["quiet"], ("cafe",), ("quiet",)),
    ],
)
def test_hookah_category_and_attribute_go_together(
    categories: list[str],
    attributes: list[str],
    expected_categories: tuple[str, ...],
    expected_attributes: tuple[str, ...],
) -> None:
    filters = parse(categories=categories, attributes=attributes)

    assert filters.categories == expected_categories
    assert filters.attributes == expected_attributes


def test_unsupported_requests_carry_no_filters() -> None:
    filters = parse(intent="unsupported", categories=["cafe"], open_now=True, name_query="x")

    assert filters == SearchFilters(
        intent="unsupported",
        categories=(),
        attributes=(),
        radius_m=None,
        open_now=False,
        name_query=None,
    )


@pytest.mark.parametrize(
    ("name_query", "expected"),
    [("  Lavazza ", "Lavazza"), ("", None), ("   ", None), ("Lava\u0000zza", "Lava zza")],
)
def test_name_query_is_cleaned(name_query: str, expected: str | None) -> None:
    assert parse(name_query=name_query).name_query == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("  yaxında \n çayxana\t", "yaxında çayxana"),
        ("a\u0000b", "a b"),
        ("kafe \ud800", "kafe"),
        ("кофе ☕️ 👨‍👩‍👧", "кофе ☕️ 👨‍👩‍👧"),
        ("\u0000\ud800", ""),
    ],
)
def test_clean_text(text: str, expected: str) -> None:
    assert clean_text(text) == expected
