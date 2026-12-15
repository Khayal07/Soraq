import unicodedata

import pytest

from app.services.categories import (
    Category,
    classify,
    is_chayxana_by_tea_word_only,
    map_category,
    normalize,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ÇAYXANA", "cayxana"),
        ("Qəlyan", "qelyan"),
        ("QƏLYAN", "qelyan"),
        ("İçərişəhər", "iceriseher"),
        ("Bağı", "bagi"),
        ("Gözəl Üzüm", "gozel uzum"),
        ("Чайная", "чайная"),
        ("  Çay \t Evi ", "cay evi"),
        (unicodedata.normalize("NFD", "Çay İşi"), "cay isi"),
        (unicodedata.normalize("NFD", "Чайная"), "чайная"),
    ],
)
def test_normalize(text: str, expected: str) -> None:
    assert normalize(text) == expected


@pytest.mark.parametrize(
    "name",
    [
        "Çayxana",
        "ÇAYXANA",
        "cayxana",
        "Chayxana 145",
        "Xan Çay Evi",
        "billur cay evi",
        "Чайхана Достлар",
        "ЧАЙХАНА",
        "Чайная",
        "NAZ Tea House",
        "Çay Bağı",
        "ÇAY BAĞI",
        "Cay Bagi",
        "Чайхона №1",
        "Vasilchuki Chaihona №1",
        unicodedata.normalize("NFD", "Çayxana"),
    ],
)
def test_chayxana_by_name(name: str) -> None:
    assert map_category({"amenity": "cafe", "name": name}) == "chayxana"


@pytest.mark.parametrize(
    "name",
    ["Troya Çay", "Lig TV Çay", "Shirin çay", "ÇAY 24", "Region 56 Cay", "Чай", "Çay-Kafe"],
)
def test_tea_as_a_separate_word_means_chayxana_for_cafes_only(name: str) -> None:
    assert map_category({"amenity": "cafe", "name": name}) == "chayxana"
    assert map_category({"amenity": "restaurant", "name": name}) == "restaurant"
    assert map_category({"amenity": "bar", "name": name}) == "bar"


@pytest.mark.parametrize("name", ["Çayka", "Çaykovski", "ÇAYKING", "Lavaçay", "Чайка", "Macay"])
def test_tea_inside_another_word_does_not_count(name: str) -> None:
    assert map_category({"amenity": "cafe", "name": name}) == "cafe"


@pytest.mark.parametrize(
    "name",
    [
        "Qəlyan",
        "QƏLYAN",
        "Qelyan Club",
        "Kalyan Bar",
        "Кальян",
        "Кальянная №1",
        "Nargilə Kafe",
        "Alibaba Nargile",
        "Hookah Place",
        "Baku Shisha",
    ],
)
def test_hookah_lounge_by_name(name: str) -> None:
    assert map_category({"amenity": "cafe", "name": name}) == "hookah_lounge"


@pytest.mark.parametrize("name", ["Baku Coffee", "Kofe Vaxtı", "Кофейня", "КОФЕ"])
def test_coffee_shop_by_name(name: str) -> None:
    assert map_category({"amenity": "cafe", "name": name}) == "coffee_shop"


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "cafe", "cuisine": "tea"}, "chayxana"),
        ({"amenity": "cafe", "cuisine": " Tea ;"}, "chayxana"),
        ({"amenity": "hookah_lounge"}, "hookah_lounge"),
        ({"amenity": "cafe", "cuisine": "cake;coffee_shop"}, "coffee_shop"),
        ({"amenity": "cafe"}, "cafe"),
        ({"amenity": "restaurant"}, "restaurant"),
        ({"amenity": "fast_food"}, "fast_food"),
        ({"amenity": "bar"}, "bar"),
        ({"amenity": "pub"}, "bar"),
        ({"shop": "tobacco"}, "tobacco_shop"),
        ({"shop": "e-cigarette"}, "tobacco_shop"),
    ],
)
def test_category_by_tags(tags: dict[str, str], expected: str) -> None:
    assert map_category(tags) == expected


@pytest.mark.parametrize("key", ["name", "name:az", "name:ru", "name:en"])
def test_every_name_field_is_checked(key: str) -> None:
    assert map_category({"amenity": "cafe", key: "Çay Evi"}) == "chayxana"


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "restaurant", "name": "Çayxana"}, "chayxana"),
        ({"amenity": "cafe", "name": "Nargilə Çay Evi"}, "chayxana"),
        ({"amenity": "cafe", "name": "Hookah & Coffee"}, "hookah_lounge"),
        ({"amenity": "cafe", "cuisine": "coffee_shop", "name": "Çay Evi"}, "chayxana"),
        ({"amenity": "cafe", "cuisine": "coffee_shop;tea", "name": "Xan Çayxana"}, "chayxana"),
        ({"amenity": "cafe", "cuisine": "coffee_shop;tea", "name": "Troya Çay"}, "chayxana"),
    ],
)
def test_rules_run_in_order(tags: dict[str, str], expected: str) -> None:
    assert map_category(tags) == expected


@pytest.mark.parametrize("amenity", ["cafe", "bar", "restaurant"])
def test_lounge_in_the_name_does_not_mean_hookah(amenity: str) -> None:
    assert map_category({"amenity": amenity, "name": "Jardin Lounge"}) == amenity


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        # "qəlyanaltı" is breakfast or a snack, not a hookah
        ({"amenity": "fast_food", "name": "Qəlyanaltı"}, "fast_food"),
        # a branch named after its location
        ({"amenity": "fast_food", "name": "McDonald's \\ Nargilə Dairəsi"}, "fast_food"),
        # many cafes list tea among other things; it only counts on its own
        ({"amenity": "cafe", "cuisine": "coffee_shop;tea"}, "coffee_shop"),
        ({"amenity": "cafe", "cuisine": "pizza;tea;kebab"}, "cafe"),
        # "steak" contains the letters "tea"
        ({"amenity": "cafe", "cuisine": "steak_house"}, "cafe"),
        ({"amenity": "cafe", "cuisine": "bubble_tea"}, "cafe"),
        # cuisine only counts for cafes
        ({"amenity": "restaurant", "cuisine": "tea"}, "restaurant"),
    ],
)
def test_near_misses(tags: dict[str, str], expected: str) -> None:
    assert map_category(tags) == expected


def test_exception_does_not_hide_a_real_match() -> None:
    assert map_category({"amenity": "cafe", "name": "Qəlyan və Qəlyanaltı"}) == "hookah_lounge"


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "cafe", "name": "Çay Evi"}, (Category.CHAYXANA, "name")),
        ({"amenity": "cafe", "cuisine": "tea"}, (Category.CHAYXANA, "tags")),
        # the tags are enough on their own, so the name gets no credit
        ({"amenity": "cafe", "cuisine": "tea", "name": "Çay Evi"}, (Category.CHAYXANA, "tags")),
        ({"amenity": "hookah_lounge", "name": "Qəlyan"}, (Category.HOOKAH_LOUNGE, "tags")),
        ({"amenity": "bar", "name": "Qəlyan"}, (Category.HOOKAH_LOUNGE, "name")),
        ({"amenity": "restaurant", "name": "Firuze"}, (Category.RESTAURANT, "tags")),
    ],
)
def test_classify_tells_where_the_category_came_from(
    tags: dict[str, str], expected: tuple[Category, str]
) -> None:
    assert classify(tags) == expected


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "cafe", "name": "Troya Çay"}, True),
        ({"amenity": "cafe", "name": "Troya", "name:ru": "Троя Чай"}, True),
        # something stronger than the single word already decides
        ({"amenity": "cafe", "name": "Troya Çay", "cuisine": "tea"}, False),
        ({"amenity": "cafe", "name": "Troya Çay Evi"}, False),
        ({"amenity": "restaurant", "name": "Troya Çay"}, False),
        ({"amenity": "cafe", "name": "Troya"}, False),
    ],
)
def test_is_chayxana_by_tea_word_only(tags: dict[str, str], expected: bool) -> None:
    assert is_chayxana_by_tea_word_only(tags) is expected


@pytest.mark.parametrize("tags", [{}, {"amenity": "bank"}, {"shop": "bakery"}])
def test_unsupported_tags_are_rejected(tags: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="no category"):
        map_category(tags)
