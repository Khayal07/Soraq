"""Open now, attributes, ranking and widening, at Fountain Square on a fixed Thursday evening."""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.main import app
from app.routers.search import get_now
from app.services.opening_hours import BAKU
from tests.test_places_api import place
from tests.test_search_api import names, search, use_llm

NOW = datetime(2026, 12, 17, 22, 0, tzinfo=BAKU)  # a Thursday


@pytest.fixture(autouse=True)
def fixed_time() -> Iterator[None]:
    app.dependency_overrides[get_now] = lambda: NOW
    yield
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def seeded(session: Session) -> None:
    session.add_all(
        [
            # Bars: closed, unknown and open. Not in distance order.
            place(1, "Late Bar", "bar", 800, opening_hours="Mo-Su 18:00-02:00"),
            place(2, "Closed Bar", "bar", 100, opening_hours="Mo-Su 09:00-18:00"),
            place(3, "Unknown Bar", "bar", 200),
            place(4, "Broken Hours Bar", "bar", 300, opening_hours="All week 08:30 - 00:00"),
            place(5, "Open Bar", "bar", 600, opening_hours="24/7"),
            # Coffee shops with and without Wi-Fi
            place(6, "No Wifi Coffee", "coffee_shop", 50, attributes={"wifi": False}),
            place(7, "Plain Coffee", "coffee_shop", 150),
            place(
                8, "Wifi Coffee", "coffee_shop", 400, attributes={"wifi": True, "desserts": True}
            ),
            place(9, "Far Wifi Coffee", "coffee_shop", 900, attributes={"wifi": True}),
            # Chayxanas far apart
            place(10, "Çay Bir", "chayxana", 500),
            place(11, "Çay İki", "chayxana", 2500),
            place(12, "Çay Üç", "chayxana", 5000),
            # Hookah lounges: the closed one is near
            place(13, "Closed Hookah", "hookah_lounge", 300, opening_hours="Mo-Su 10:00-20:00"),
            place(14, "Open Hookah", "hookah_lounge", 700, opening_hours="Mo-Su 12:00-02:00"),
            place(15, "Far Hookah", "hookah_lounge", 2500),
            # A brand with one branch, 2 km away
            place(16, "Lavazza Port Baku", "cafe", 2000),
            place(17, "Şah Plov", "restaurant", 350),
        ]
    )
    session.commit()


def statuses(body: dict[str, Any]) -> list[str]:
    return [item["open_status"] for item in body["results"]]


def applied_radius(body: dict[str, Any]) -> tuple[int, bool]:
    return body["applied"]["radius_m"], body["applied"]["radius_expanded"]


# --- open now ---


def test_open_now_removes_closed_places_and_puts_open_ones_first() -> None:
    use_llm(categories=["bar"], open_now=True)
    body = search("indi açıq bar")

    assert names(body) == ["Open Bar", "Late Bar", "Unknown Bar", "Broken Hours Bar"]
    assert statuses(body) == ["open", "open", "unknown", "unknown"]
    assert body["results"][0]["match_reasons"] == ["open", "600 m"]
    assert body["applied"]["open_now"] is True
    assert body["not_applied"] == []


def test_without_open_now_closed_places_stay_in_distance_order() -> None:
    use_llm(categories=["bar"])
    body = search("bar")

    assert names(body) == ["Closed Bar", "Unknown Bar", "Broken Hours Bar", "Open Bar", "Late Bar"]
    assert statuses(body) == ["closed", "unknown", "unknown", "open", "open"]


# --- attributes ---


def test_places_with_a_requested_attribute_come_first() -> None:
    use_llm(categories=["coffee_shop"], attributes=["wifi"])
    body = search("wifi olan kofe")

    assert names(body) == ["Wifi Coffee", "Far Wifi Coffee", "Plain Coffee", "No Wifi Coffee"]
    by_name = {item["name"]: item for item in body["results"]}
    assert by_name["Wifi Coffee"]["match_reasons"] == ["wifi", "400 m"]
    assert by_name["Wifi Coffee"]["attributes"] == {"wifi": True, "desserts": True}
    assert by_name["Plain Coffee"]["attributes"] == {}
    assert by_name["No Wifi Coffee"]["match_reasons"] == ["no wifi", "50 m"]
    assert body["applied"]["attributes"] == ["wifi"]


def test_attributes_without_data_filter_nothing_out() -> None:
    use_llm(categories=["coffee_shop"], attributes=["quiet", "study_friendly"])
    body = search("sakit kofe")

    assert names(body) == ["No Wifi Coffee", "Plain Coffee", "Wifi Coffee", "Far Wifi Coffee"]
    assert body["applied"]["attributes"] == []
    assert body["not_applied"] == [
        {"attribute": "quiet", "reason": "no data yet"},
        {"attribute": "study_friendly", "reason": "no data yet"},
    ]


def test_every_result_has_a_status_a_score_and_reasons() -> None:
    use_llm(radius_m=10_000)
    body = search("yaxında nə var")

    assert len(body["results"]) == 17
    for item in body["results"]:
        assert item["open_status"] in ("open", "closed", "unknown")
        assert isinstance(item["score"], float)
        assert item["match_reasons"][-1].endswith(("m", "km"))
    scores = [item["score"] for item in body["results"]]
    assert scores == sorted(scores, reverse=True)


# --- widening ---


def test_few_results_widen_the_radius_and_say_so() -> None:
    use_llm(categories=["chayxana"])
    body = search("çayxana")

    assert names(body) == ["Çay Bir", "Çay İki", "Çay Üç"]
    assert applied_radius(body) == (10_000, True)


def test_widening_stops_once_there_are_enough_results() -> None:
    use_llm(categories=["hookah_lounge"])
    body = search("qəlyan")

    assert names(body) == ["Closed Hookah", "Open Hookah", "Far Hookah"]
    assert applied_radius(body) == (3000, True)


def test_closed_places_do_not_count_as_results() -> None:
    use_llm(categories=["hookah_lounge"], open_now=True)
    body = search("indi açıq qəlyan")

    assert names(body) == ["Open Hookah", "Far Hookah"]
    assert applied_radius(body) == (10_000, True)


def test_enough_results_keep_the_default_radius() -> None:
    use_llm(categories=["coffee_shop"])

    assert applied_radius(search("kofe")) == (1000, False)


def test_a_stated_radius_is_never_exceeded() -> None:
    use_llm(categories=["chayxana"], radius_m=1000)
    body = search("1 km-də çayxana")

    assert names(body) == ["Çay Bir"]
    assert applied_radius(body) == (1000, False)


# --- names and categories ---


@pytest.mark.parametrize(
    ("categories", "name_query", "expected", "radius"),
    [
        (["fast_food"], "Şah Plov", ["Şah Plov"], (1000, False)),  # a wrong category
        (["restaurant"], "Şah Plov", ["Şah Plov"], (1000, False)),
        (["bar"], "Lavazza", ["Lavazza Port Baku"], (3000, True)),
    ],
)
def test_a_category_never_hides_a_named_place(
    categories: list[str], name_query: str, expected: list[str], radius: tuple[int, bool]
) -> None:
    use_llm(categories=categories, name_query=name_query)
    body = search(f"{name_query} hardadır")

    assert names(body) == expected
    assert body["applied"]["categories"] == []
    assert applied_radius(body) == radius


def test_the_hookah_lounge_category_covers_the_hookah_attribute() -> None:
    use_llm(categories=["hookah_lounge"], attributes=["hookah", "quiet"])
    body = search("sakit qəlyanxana")

    assert body["applied"]["categories"] == ["hookah_lounge"]
    assert body["not_applied"] == [{"attribute": "quiet", "reason": "no data yet"}]


def test_hookah_is_not_applied_when_the_category_is_not() -> None:
    # A name search drops the category, so nothing applies "hookah" any more.
    use_llm(categories=["hookah_lounge"], attributes=["hookah"], name_query="Open Hookah")
    body = search("Open Hookah")

    assert names(body) == ["Open Hookah"]
    assert body["not_applied"] == [{"attribute": "hookah", "reason": "no data yet"}]


@pytest.mark.parametrize(
    ("name_query", "radius_m", "expected", "radius"),
    [
        ("Lavazza", None, ["Lavazza Port Baku"], (3000, True)),  # nothing within 1 km
        ("Çay Bir", None, ["Çay Bir"], (1000, False)),  # one is enough for a name
        ("Lavazza", 1500, [], (1500, False)),  # a stated radius stays
        ("Nowhere", None, [], (10_000, True)),
    ],
)
def test_name_search_widens_only_when_nothing_is_found(
    name_query: str, radius_m: int | None, expected: list[str], radius: tuple[int, bool]
) -> None:
    use_llm(name_query=name_query, radius_m=radius_m)
    body = search(name_query)

    assert names(body) == expected
    assert applied_radius(body) == radius
