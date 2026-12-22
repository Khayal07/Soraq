import pytest

from app.services.overture import clean_name, to_place
from app.services.overture_rules import (
    DEFAULT_PIN_PLACES,
    categorize,
    default_pins,
    is_allowed,
    is_good_enough,
    pin,
)
from tests.overture_data import overture, raw_row


@pytest.mark.parametrize(
    ("name", "kind", "category"),
    [
        ("Tuqay", "tea_room", "chayxana"),
        ("Karvan çay evi", "cafe", "chayxana"),  # filed as a cafe, the name knows better
        ("Khamsa Tea House", "restaurant", "chayxana"),
        ("Terrace", "hookah_bar", "hookah_lounge"),
        ("Olimp Çay Evi", "hookah_bar", "chayxana"),
        ("OFFER Hookah Lounge", "restaurant", "hookah_lounge"),
        ("Coffeetalk", "coffee_shop", "coffee_shop"),
        ("Coffee Land", "cafe", "coffee_shop"),
        ("Mado", "cafe", "cafe"),
        ("Chakra", "pizza_restaurant", "restaurant"),
        ("Ajdaha", "fast_food_restaurant", "fast_food"),
        ("Grand", "pub", "bar"),
        ("Red Blue", "lounge", "bar"),
        # A shop stays a shop
        ("Maklaud Shisha", "tobacco_shop", "tobacco_shop"),
        ("SHAH qəlyan mağazası", "tobacco_shop", "tobacco_shop"),
        ("Vape Çay Evi", "smoke_and_vape_store", "tobacco_shop"),
        # Not our kind of place, unless the name says so
        ("Baguette", "bakery", None),
        ("Aeroport VIP", "airport_lounge", None),
        ("Fanatik", "internet_cafe", None),
        ("Oğuz Çay Evi", "pool_billiards", "chayxana"),
        ("Bilyard", "pool_billiards", None),
        ("Nargilə Park", "park", None),
        ("Corner Wash and Tea House", "car_wash", None),
        ("Akif dayının çayxanası", None, "chayxana"),
        ("Texnomart", None, None),
    ],
)
def test_category(name: str, kind: str | None, category: str | None) -> None:
    assert categorize(overture("a", name, kind)) == category


@pytest.mark.parametrize(
    ("kind", "confidence", "expected"),
    [
        ("tea_room", 0.5, True),
        ("tea_room", 0.49, False),
        ("hookah_bar", 0.5, True),
        ("hookah_bar", 0.49, False),
        ("cafe", 0.7, True),
        ("cafe", 0.69, False),
        ("restaurant", 0.69, False),
        ("tobacco_shop", 0.69, False),
    ],
)
def test_the_threshold_depends_on_the_category(
    kind: str, confidence: float, expected: bool
) -> None:
    place = overture("a", "Buta", kind, confidence=confidence)
    category = categorize(place)
    assert category
    assert is_good_enough(place, category) is expected


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, True),
        ({"dataset": "AllThePlaces", "license": "CC0-1.0"}, True),
        ({"dataset": "Foursquare", "license": "Apache-2.0"}, False),
        ({"dataset": "somebody new", "license": ""}, False),
        ({"operating_status": "open"}, True),
        ({"operating_status": "permanently_closed"}, False),
        ({"operating_status": "temporarily_closed"}, False),
    ],
)
def test_only_known_licences_and_no_closed_places(changes: dict[str, str], expected: bool) -> None:
    assert is_allowed(overture("a", "Buta", **changes)) is expected


def test_a_point_shared_by_many_places_is_a_default_pin() -> None:
    shared = [overture(str(i), f"Yer {i}", "car_wash") for i in range(DEFAULT_PIN_PLACES)]
    mall = [overture(f"m{i}", f"Yer {i}", meters_north=500) for i in range(DEFAULT_PIN_PLACES - 1)]

    assert default_pins([*shared, *mall]) == {pin(shared[0])}


# --- reading a record ---


def test_a_record_becomes_a_place() -> None:
    place = to_place(
        raw_row(
            "a",
            "Çay evi",
            names={"primary": "Çay evi", "common": {"ru": "Чайная", "de": "Teehaus"}},
            phones=["+994501112233", "+994124445566"],
            websites=["https://a.az"],
            socials=["https://www.facebook.com/1"],
            addresses=[{"freeform": " Nizami 1 "}],
        )
    )

    assert place
    assert (place.name, place.name_ru, place.name_az) == ("Çay evi", "Чайная", None)
    assert place.names == ("Çay evi", "Чайная", "Teehaus")
    assert (place.type, place.dataset, place.confidence) == ("tea_room", "meta", 0.9)
    assert place.phone == "+994501112233; +994124445566"
    assert (place.website, place.address) == ("https://a.az", "Nizami 1")


def test_a_social_page_stands_in_for_a_missing_website() -> None:
    place = to_place(raw_row("a", "Buta", socials=["https://www.facebook.com/1"]))

    assert place
    assert (place.website, place.phone, place.address) == ("https://www.facebook.com/1", None, None)


@pytest.mark.parametrize("changes", [{"names": None}, {"sources": []}])
def test_records_without_a_name_or_a_source_are_skipped(changes: dict[str, None]) -> None:
    assert to_place(raw_row("a", "Buta") | changes) is None


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ('""Mexmeri" Tea House"', '"Mexmeri" Tea House'),
        ('"Buta" Çay evi', '"Buta" Çay evi'),
        ("  DALGA  cay evi ", "DALGA cay evi"),
        ("", None),
        (None, None),
    ],
)
def test_names_are_cleaned(raw: str | None, clean: str | None) -> None:
    assert clean_name(raw) == clean
