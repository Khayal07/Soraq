from typing import Any

import pytest

from app.services.filters import Attribute
from app.services.ranking import format_distance, ranking_key, score_place


def score(distance_m: float = 0, **changes: Any) -> tuple[float, tuple[str, ...]]:  # noqa: ANN401
    values: dict[str, Any] = {
        "distance_m": distance_m,
        "radius_m": 1000,
        "attributes": {},
        "requested": (),
        "open_now": False,
        "status": "unknown",
    }
    result = score_place(**(values | changes))
    return result.points, result.reasons


@pytest.mark.parametrize(("distance_m", "points"), [(0, 1.0), (250, 0.75), (1000, 0.0)])
def test_closer_is_better(distance_m: float, points: float) -> None:
    assert score(distance_m)[0] == points


@pytest.mark.parametrize(
    ("attributes", "points", "reasons"),
    [
        ({"wifi": True}, 3.0, ("wifi", "0 m")),
        ({"wifi": False}, -1.0, ("no wifi", "0 m")),
        ({}, 1.0, ("0 m",)),
        ({"outdoor_seating": True}, 1.0, ("0 m",)),  # not asked for
    ],
)
def test_requested_attributes(
    attributes: dict[str, bool], points: float, reasons: tuple[str, ...]
) -> None:
    assert score(attributes=attributes, requested=[Attribute.WIFI]) == (points, reasons)


@pytest.mark.parametrize(
    ("open_now", "status", "points", "reasons"),
    [
        (True, "open", 3.0, ("open", "0 m")),
        (True, "unknown", 1.0, ("0 m",)),
        (False, "open", 1.0, ("0 m",)),
    ],
)
def test_open_now(open_now: bool, status: str, points: float, reasons: tuple[str, ...]) -> None:
    assert score(open_now=open_now, status=status) == (points, reasons)


def test_one_match_outweighs_any_distance() -> None:
    open_at_the_edge = score(1000, open_now=True, status="open")[0]
    unknown_next_door = score(0, open_now=True, status="unknown")[0]
    wifi_at_the_edge = score(1000, attributes={"wifi": True}, requested=[Attribute.WIFI])[0]

    assert open_at_the_edge > unknown_next_door
    assert wifi_at_the_edge > unknown_next_door


def test_reasons_follow_the_request() -> None:
    _, reasons = score(
        420,
        attributes={"wifi": True, "late_night": False},
        requested=[Attribute.LATE_NIGHT, Attribute.WIFI],
        open_now=True,
        status="open",
    )

    assert reasons == ("no late_night", "wifi", "open", "420 m")


def test_ties_are_broken_by_distance_then_id() -> None:
    # (points, distance, id)
    places = [(1.5, 300.0, 9), (2.0, 900.0, 5), (1.5, 100.0, 7), (1.5, 100.0, 3)]

    ranked = sorted(places, key=lambda item: ranking_key(*item))

    assert ranked == [(2.0, 900.0, 5), (1.5, 100.0, 3), (1.5, 100.0, 7), (1.5, 300.0, 9)]


@pytest.mark.parametrize(
    ("meters", "text"),
    [(0, "0 m"), (449.6, "450 m"), (994, "990 m"), (996, "1.0 km"), (1260, "1.3 km")],
)
def test_distance_text(meters: float, text: str) -> None:
    assert format_distance(meters) == text
