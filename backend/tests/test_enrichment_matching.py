from itertools import count

import pytest

from app.services.enrichment_matching import (
    OsmPlace,
    VenueMatch,
    match_venue,
    name_score,
    streets_agree,
    venue_street,
)

_ids = count(1)


def osm(*names: str, street: str | None = None) -> OsmPlace:
    return OsmPlace("node", next(_ids), names[0], "restaurant", names, street)


def found(match: VenueMatch) -> tuple[str, list[str]]:
    return match.status.value, [item.place.name or "" for item in match.candidates]


# --- names ---


@pytest.mark.parametrize(
    ("venue", "place"),
    [
        ("High Boost Restaurant & Lounge", "High Boost Restoran"),  # generic words
        ("Palid cafe & restaurant", "Palıd"),
        ("Cafe park Chinar", "Park Çinar kafe"),  # word order and English spelling
        ("Chanag Gala", "Chanaggala restaurant"),  # spaces
        ("Pakhlava", "Paxlava Kafe"),
        ("Nalbaki", "Nəlbəki Restoranı"),  # "ə" written as "a" ...
        ("Besh Mertebe", "Beş Mərtəbə"),  # ... or as "e"
        ("Cay Evi 145", "145Çay Evi"),
        ("Hollywood (entertainment center)", "hollywood"),
        ("Shisha Club", "Shisha Club"),  # nothing but generic words: they count
    ],
)
def test_the_same_name_in_another_spelling(venue: str, place: str) -> None:
    assert name_score(venue, place) == 1


@pytest.mark.parametrize(
    ("venue", "place"),
    [
        ("Anazya", "Kiçik Venesiya Restoran"),
        ("Anazya", "Venesia"),
        ("Avaz Dining & Lounge", "Araz Kafe"),
        ("Avaz Dining & Lounge", "Eva"),
        ("Cafe Vienna Baku", "Vinni Pub"),
        ("Cafe el Toro", "EL pub"),
        ("Passage 1901", "Passage 145"),
        ("Shisha Club", "Fashion Club"),
        ("Shisha Club", "Moscow Shishas Club"),
        ("Cafe Vienna Baku", "Kafe Bakı"),  # only generic words in common
    ],
)
def test_unrelated_names_stay_below_the_candidate_limit(venue: str, place: str) -> None:
    assert name_score(venue, place) < 0.8


@pytest.mark.parametrize(
    ("venue", "place"),
    [("Saperavi", "Saperavi Gürcü Mətbəxi"), ("Arena Sports Bar", "Arena Pub")],
)
def test_a_part_of_the_name_is_a_weak_match(venue: str, place: str) -> None:
    assert 0.8 <= name_score(venue, place) < 0.95


# --- streets ---


@pytest.mark.parametrize(
    ("address", "street"),
    [
        ("1A Mehdi Hüseyn St, Flame Towers", "Mehdi Hüseyn"),
        ("12/14 Nigar Rafibeyli St", "Nigar Rafibeyli"),
        ("153 Neftçilər Ave (Port Baku)", "Neftçilər"),
        ("Nizami St", "Nizami"),
        ("8 Nizami Street", "Nizami"),
        ("5 Azadlıq avenue", "Azadlıq"),
        ("Molokan Garden", None),  # a landmark, not a street
        ("National Flag Square complex", None),
        ("", None),
    ],
)
def test_street_in_a_venue_address(address: str, street: str | None) -> None:
    assert venue_street(address) == street


@pytest.mark.parametrize(
    ("venue", "place", "expected"),
    [
        ("Khojaly", "Xocalı prospekti", True),
        ("M. Qashqai", "Mirəli Qaşqay küçəsi", True),
        ("T. Aliyarbayov", "Tərlan Əliyarbəyov", True),
        ("Nigar Rafibeyli", "Nigar Rəfibəyli", True),
        ("Zahid Xəlilov", "Akademik Zahid Xəlilov küç.", True),
        ("Azadlıq", "101E Azadliq Ave, Baku 1000", True),
        ("Nəriman Nərimanov", "Nərimanov küç.", True),  # the surname alone
        ("Nizami", "Neftçilər pr.", False),
        ("Zahid Xəlilov", "Eldar Xəlilov", False),  # another person with that surname
        ("Z. Xəlilov", "Eldar Xəlilov", False),
        ("Nəriman Nərimanov", "Nəcəf Nərimanov", False),  # the same initial
        ("Nizami", "Nizami Gəncəvi", None),  # may be the same street
        ("Nizami", None, None),
        (None, "Nizami küçəsi", None),
        ("Islam Safarli", "Ислам Сафарли 9", None),  # can't be compared
    ],
)
def test_streets(venue: str | None, place: str | None, expected: bool | None) -> None:
    assert streets_agree(venue, place) is expected


# --- status ---


def test_one_strong_candidate_is_matched() -> None:
    places = [osm("High Boost Restoran"), osm("High Five"), osm("Boston")]
    match = match_venue("High Boost Restaurant & Lounge", "8D Babək Ave", places)

    assert found(match) == ("matched", ["High Boost Restoran"])
    assert match.candidates[0].score == 1


def test_any_name_column_counts() -> None:
    match = match_venue("Chanag Gala", "", [osm("Çanaqqala Restoranı", "Chanaggala restaurant")])

    assert found(match) == ("matched", ["Çanaqqala Restoranı"])


def test_several_places_with_the_name_are_ambiguous() -> None:
    match = match_venue("Nalbaki", "", [osm("Nəlbəki Restoranı"), osm("Nəlbəki Restoranı")])

    assert found(match) == ("ambiguous", ["Nəlbəki Restoranı"] * 2)


def test_a_longer_name_with_the_same_words_makes_it_ambiguous() -> None:
    match = match_venue("Mojo club", "", [osm("MOJO Beach Club"), osm("Mojo")])

    assert found(match) == ("ambiguous", ["Mojo", "MOJO Beach Club"])  # best first


def test_a_weak_score_is_ambiguous() -> None:
    match = match_venue("Saperavi", "8 R. Behbudov St", [osm("Saperavi Gürcü Mətbəxi")])

    assert found(match) == ("ambiguous", ["Saperavi Gürcü Mətbəxi"])


def test_a_similar_word_does_not_block_an_exact_name() -> None:
    match = match_venue("Pitstop Shisha & Lounge", "", [osm("PitShop"), osm("Pit Stop")])

    assert found(match) == ("matched", ["Pit Stop"])


@pytest.mark.parametrize(
    ("venue", "place"),
    [
        ("Hollywood (entertainment center)", "hollywood"),
        ("Papaq Lounge", "Papaq Lounge"),
        ("Passage 145", "Passage 145"),
    ],
)
def test_chains_are_always_ambiguous(venue: str, place: str) -> None:
    match = match_venue(venue, "8 Nizami St", [osm(place, street="Nizami küçəsi")])

    assert found(match) == ("ambiguous", [place])
    assert "chain" in match.reason


def test_no_match() -> None:
    match = match_venue("Come In Club", "", [osm("Coffee In"), osm("Moscow Club")])

    assert found(match) == ("no_match", [])


def test_the_street_confirms_one_of_several() -> None:
    places = [osm("Pakhlava"), osm("Paxlava Kafe", street="Xocalı prospekti")]
    match = match_venue("Pakhlava", "14 Khojaly Ave", places)

    assert found(match) == ("matched", ["Paxlava Kafe"])
    assert "same street" in match.reason


def test_two_places_on_the_street_stay_ambiguous() -> None:
    places = [osm("Pakhlava", street="Xocalı pr."), osm("Paxlava", street="Xocalı prospekti")]

    assert match_venue("Pakhlava", "14 Khojaly Ave", places).status == "ambiguous"


def test_candidates_on_the_street_come_first() -> None:
    places = [
        osm("Pakhlava"),
        osm("Pakhlava", street="Xocalı pr."),
        osm("Paxlava", street="Xocalı pr."),
    ]
    match = match_venue("Pakhlava", "14 Khojaly Ave", places)

    assert [item.same_street for item in match.candidates] == [True, True, None]


def test_the_street_does_not_make_a_weak_name_strong() -> None:
    places = [osm("Saperavi Gürcü Mətbəxi", street="Rəşid Behbudov küçəsi")]

    assert match_venue("Saperavi", "8 R. Behbudov St", places).status == "ambiguous"


def test_another_street_rejects_a_candidate() -> None:
    match = match_venue("Nur Lounge", "1A Mehdi Hüseyn St", [osm("Nur Kafe", street="Nizami küç.")])

    assert found(match) == ("no_match", [])
    assert "Nur Kafe (Nizami küç.)" in match.reason


def test_rejected_places_are_named_for_the_reviewer() -> None:
    """The fourth one is the place that the lounge list asks to check."""
    places = [osm(f"Nur {word}", street="Nizami küç.") for word in ("Bir", "İki", "Üç", "Lounge")]

    assert "Nur Lounge (Nizami küç.)" in match_venue("Nur", "1A Mehdi Hüseyn St", places).reason


def test_a_rejected_candidate_leaves_the_other_one() -> None:
    places = [osm("Movida Pub", street="Bahruz Nuriyev"), osm("Movida Restoran")]
    match = match_venue("Movida lounge and dining", "153 Neftçilər Ave", places)

    assert found(match) == ("matched", ["Movida Restoran"])


def test_at_most_five_candidates_are_listed() -> None:
    match = match_venue("Nur", "", [osm("Nur") for _ in range(7)])

    assert len(match.candidates) == 5
    assert "5 of 7" in match.reason
