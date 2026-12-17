from datetime import date

import pytest

from app.services.place_attributes import derive_attributes

WEEK_START = date(2026, 12, 14)


def attributes(**tags: str) -> dict[str, bool]:
    return {str(key): value for key, value in derive_attributes(tags, WEEK_START).items()}


def test_no_tags_means_nothing_is_known() -> None:
    assert attributes() == {}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("wlan", {"wifi": True}),
        ("yes", {"wifi": True}),
        ("wifi", {"wifi": True}),
        ("terminal", {"wifi": True}),
        ("Wlan ", {"wifi": True}),
        ("no", {"wifi": False}),
        ("wired", {}),
    ],
)
def test_wifi(value: str, expected: dict[str, bool]) -> None:
    assert attributes(internet_access=value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("yes", {"outdoor_seating": True}), ("no", {"outdoor_seating": False}), ("sea", {})],
)
def test_outdoor_seating(value: str, expected: dict[str, bool]) -> None:
    assert attributes(outdoor_seating=value) == expected


@pytest.mark.parametrize(
    ("cuisine", "expected"),
    [
        ("cake", {"desserts": True}),
        ("coffee_shop;ice_cream", {"desserts": True}),
        ("regional; Dessert", {"desserts": True}),
        ("confectionery", {"desserts": True}),
        ("pastry", {"desserts": True}),
        ("pancake", {}),  # whole values only
        ("burger;pizza", {}),  # a cuisine list never says "no desserts"
    ],
)
def test_desserts(cuisine: str, expected: dict[str, bool]) -> None:
    assert attributes(cuisine=cuisine) == expected


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        ("Mo-Su 12:00-02:00", {"late_night": True}),
        ("Mo-Su 08:00-23:30", {"late_night": False}),
        ("All week 08:30 - 00:00", {}),
    ],
)
def test_late_night(hours: str, expected: dict[str, bool]) -> None:
    assert attributes(opening_hours=hours) == expected


def test_several_attributes() -> None:
    found = attributes(
        internet_access="wlan", outdoor_seating="no", cuisine="cake", opening_hours="24/7"
    )

    assert found == {"wifi": True, "outdoor_seating": False, "desserts": True, "late_night": True}
