import pytest

from app.services.geo import Grid, distance_m
from app.services.overture_matching import (
    KnownPlace,
    comparable_names,
    find_matches,
    is_duplicate,
    phone_keys,
)

HERE = (40.3710, 49.8366)


def north(meters: float) -> tuple[float, float]:
    return HERE[0] + meters / 111_195, HERE[1]


def known(name: str, meters: float, phone: str = "", key: int = 1) -> Grid[KnownPlace]:
    grid: Grid[KnownPlace] = Grid()
    place = KnownPlace(
        key, north(meters), comparable_names([name] if name else []), phone_keys(phone)
    )
    grid.add(place.point, place)
    return grid


@pytest.mark.parametrize(
    ("name", "osm_name", "meters", "relation"),
    [
        ("Fincan Çay Evi", "Fincan Çay Evi", 290, "same"),
        ("Fincan Tea House", "Fincan çay evi", 290, "same"),  # only the kind of place differs
        ("Fincan Çay Evi", "Fincan Çay Evi", 350, "doubtful"),
        ("Fincan Çay Evi", "Fincan Çay Evi", 450, None),
        ("Seto Japanese Restaurant", "Seto", 90, "same"),
        ("Seto Japanese Restaurant", "Seto", 150, "doubtful"),
        ("Halikarnas Hall", "Halikarnas Balıqçısı", 9, "doubtful"),
        ("Halikarnas Hall", "Halikarnas Balıqçısı", 90, None),
        ("Şeyx", "Шейх донер", 20, "same"),
        ("Tuqay", "Buta", 5, None),
        # A number alone says nothing
        ("Restoranoff 145", "145Çay Evi", 20, None),
        ("Badam 145", "145 Badam", 20, "same"),
        ("Tuqay", "", 5, None),  # a place without a name
        # Only a common word is shared
        ("Old Baku", "Old House", 90, "doubtful"),
        ("Old Baku", "Old House", 250, None),
        ("King Dönər", "Dönər", 58, "doubtful"),
        ("Badam 2 Lounge By Hollywood", "hollywood", 34, "doubtful"),
        ("Dönər", "Dönər", 58, "same"),
        ("Old House", "Old House Restaurant", 58, "same"),
        ("Old Baku", "Old House Restaurant", 58, "doubtful"),
        # One name in two spellings
        ("Coffeemoon", "Coffee Moon", 17, "same"),
        ("Cay Bagi 145", "Chay Baghi 145", 4, "same"),
        ("Cay Bagi 145", "Çay Bağı", 8, None),
        # Next door and partly alike
        (
            "Kavkasioni Restaurant - Gürcü Mətbəxi",
            "Kavkasioni - Georgian Restaurant",
            10,
            "doubtful",
        ),
        ("Kavkasioni Restaurant - Gürcü Mətbəxi", "Kavkasioni - Georgian Restaurant", 90, None),
    ],
)
def test_names_and_distance(name: str, osm_name: str, meters: float, relation: str | None) -> None:
    matches = find_matches(HERE, comparable_names([name]), frozenset(), known(osm_name, meters))

    assert [match.relation for match in matches] == ([relation] if relation else [])


@pytest.mark.parametrize(
    ("name", "osm_name", "meters", "relation"),
    [
        ("Tosto Pub", "Tüstü Pub", 90, "same"),
        ("Caspian Restaurant", "Seto", 8, "doubtful"),  # two restaurants in one hotel
        ("Caspian Restaurant", "Seto", 310, None),
    ],
)
def test_the_same_phone(name: str, osm_name: str, meters: float, relation: str | None) -> None:
    matches = find_matches(
        HERE,
        comparable_names([name]),
        phone_keys("+994 12 498 64 52"),
        known(osm_name, meters, "012 498-64-52; +994501112233"),
    )

    assert [match.relation for match in matches] == ([relation] if relation else [])


def test_the_best_match_comes_first() -> None:
    grid = known("Fincan", 250, key=1)
    for key, name, meters in ((2, "Fincan", 80), (3, "Fincan Baku Restoran Xalq", 5)):
        names = comparable_names([name])
        grid.add(north(meters), KnownPlace(key, north(meters), names, frozenset()))

    matches = find_matches(HERE, comparable_names(["Fincan"]), frozenset(), grid)

    assert [match.place.key for match in matches] == [2, 1, 3]


@pytest.mark.parametrize(
    ("name", "phone", "known_name", "meters", "expected"),
    [
        ("Buta", "", "Buta", 140, True),
        ("Buta", "", "Buta", 160, False),
        ("Buta", "", "Tuqay", 10, False),
        ("Old Baku", "", "Old House", 10, False),
        # The same phone allows a less similar name and more distance, but not another name
        ("Bentley's", "0501112233", "Bentley's Whiskey Bar", 26, True),
        ("Manqal Dönər", "0501112233", "Manqal Dönər", 238, True),
        ("Caspian Restaurant", "0501112233", "Seto", 5, False),
    ],
)
def test_duplicates(name: str, phone: str, known_name: str, meters: float, expected: bool) -> None:
    taken = known(known_name, meters, "+994501112233")

    names = comparable_names([name])
    assert is_duplicate(HERE, names, phone_keys(phone), taken, own_key=9) is expected


def test_a_place_is_not_its_own_duplicate() -> None:
    names = comparable_names(["Buta"])

    assert not is_duplicate(HERE, names, frozenset(), known("Buta", 0, key=9), own_key=9)


def test_phone_numbers_are_compared_without_the_country_code() -> None:
    assert phone_keys("+994 50 111 22 33") == phone_keys("050-111-22-33") == {"501112233"}
    assert phone_keys("102") == phone_keys(None) == frozenset()


def test_the_grid_finds_everything_within_the_radius() -> None:
    grid: Grid[int] = Grid()
    points = {}
    for i in range(-12, 13):
        for j in range(-12, 13):
            points[i * 100 + j] = (HERE[0] + i * 0.0009, HERE[1] + j * 0.0012)
            grid.add(points[i * 100 + j], i * 100 + j)

    for radius in (100, 330, 400, 900):
        expected = {key for key, point in points.items() if distance_m(HERE, point) <= radius}
        assert {key for _, key in grid.near(HERE, radius)} == expected
