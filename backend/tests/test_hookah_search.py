"""Hookah searches at Fountain Square: hookah lounges and places with a stored fact."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.main import app
from app.models import Place, PlaceFact
from tests.test_places_api import place
from tests.test_search_api import names, search, use_llm


def with_fact(target: Place, value: bool, confidence: str = "medium") -> tuple[Place, PlaceFact]:
    fact = PlaceFact(
        attribute="hookah",
        value=value,
        source_url=f"https://example.com/{target.osm_id}",
        source_type="venue catalog",
        confidence=confidence,
        checked_at=date(2026, 12, 18),
        method="web_catalog",
    )
    return target, fact


@pytest.fixture(autouse=True)
def seeded(session: Session) -> Iterator[None]:
    known = [
        with_fact(place(1, "Restoran Qəlyan Var", "restaurant", 500), True),
        with_fact(place(2, "Çayxana Qəlyan Var", "chayxana", 600, attributes={"wifi": True}), True),
        with_fact(place(3, "Bar Qəlyan Yox", "bar", 50), False, "high"),
        with_fact(place(4, "Lounge Qəlyan Yox", "hookah_lounge", 300), False),
    ]
    session.add_all(
        [
            *(target for target, _ in known),
            place(5, "Yaxın Lounge", "hookah_lounge", 200),
            place(6, "Uzaq Lounge", "hookah_lounge", 800),
            place(7, "Restoran", "restaurant", 100),
            place(8, "Çayxana", "chayxana", 400),
            place(9, "Tütün", "tobacco_shop", 900),
        ]
    )
    session.flush()
    for target, fact in known:
        fact.place_id = target.id
        session.add(fact)
    session.commit()
    yield
    app.dependency_overrides.clear()


def by_name(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in body["results"]}


def test_a_hookah_request_finds_lounges_and_places_with_a_fact() -> None:
    """Without an LLM: this is what the rules make of the query."""
    body = search("qəlyan çəkmək istəyirəm")

    assert body["parser"] == "fallback"
    # By distance, because all of them are known to have hookah. The lounge without comes last.
    assert names(body) == [
        "Yaxın Lounge",
        "Restoran Qəlyan Var",
        "Çayxana Qəlyan Var",
        "Uzaq Lounge",
        "Lounge Qəlyan Yox",
    ]
    assert body["applied"]["attributes"] == ["hookah"]
    assert body["not_applied"] == []
    assert (body["applied"]["radius_m"], body["applied"]["radius_expanded"]) == (1000, False)


def test_a_fact_about_something_else_is_not_about_hookah(session: Session) -> None:
    target, fact = with_fact(place(10, "Restoran Wifi", "restaurant", 150), True)
    session.add(target)
    session.flush()
    fact.place_id, fact.attribute = target.id, "wifi"
    session.add(fact)
    session.commit()

    assert "Restoran Wifi" not in names(search("qəlyan çəkmək istəyirəm"))


def test_results_show_the_fact_and_its_source() -> None:
    results = by_name(search("qəlyan çəkmək istəyirəm"))

    restaurant = results["Restoran Qəlyan Var"]
    assert restaurant["match_reasons"] == ["hookah", "unconfirmed", "500 m"]
    assert restaurant["attributes"] == {"hookah": True}
    assert restaurant["sources"] == [
        {
            "attribute": "hookah",
            "source_url": "https://example.com/1",
            "confidence": "medium",
        }
    ]
    assert results["Çayxana Qəlyan Var"]["attributes"] == {"wifi": True, "hookah": True}


def test_a_hookah_lounge_counts_as_hookah_without_a_source() -> None:
    lounge = by_name(search("qəlyan çəkmək istəyirəm"))["Yaxın Lounge"]

    assert lounge["match_reasons"] == ["hookah", "unconfirmed", "200 m"]
    assert lounge["attributes"] == {"hookah": True}
    assert lounge["sources"] == []


def test_a_known_no_wins_over_the_category() -> None:
    lounge = by_name(search("qəlyan çəkmək istəyirəm"))["Lounge Qəlyan Yox"]

    assert lounge["match_reasons"] == ["no hookah", "unconfirmed", "300 m"]
    assert lounge["score"] < 0
    assert lounge["sources"][0]["source_url"] == "https://example.com/4"


def test_hookah_with_another_category() -> None:
    use_llm(categories=["chayxana", "hookah_lounge"], attributes=["hookah"])
    body = search("qəlyan olan çayxana")

    found = names(body)
    assert "Çayxana" in found  # asked for, hookah unknown
    assert "Restoran Qəlyan Var" in found  # whatever its category
    assert "Restoran" not in found
    assert found.index("Çayxana Qəlyan Var") < found.index("Çayxana")


def test_buying_hookah_finds_no_restaurants() -> None:
    use_llm(categories=["tobacco_shop"], attributes=["hookah"])
    body = search("qəlyan almaq istəyirəm")

    assert names(body) == ["Tütün"]


def test_a_name_search_uses_the_fact_for_ranking_only() -> None:
    use_llm(name_query="Restoran", attributes=["hookah"], categories=["hookah_lounge"])
    body = search("Restoran qəlyan")

    assert names(body) == ["Restoran Qəlyan Var", "Restoran"]
    assert body["applied"]["attributes"] == ["hookah"]
    assert body["not_applied"] == []


def test_other_searches_show_the_source_but_rank_by_distance() -> None:
    use_llm(categories=["restaurant"])
    body = search("restoran")

    assert names(body) == ["Restoran", "Restoran Qəlyan Var"]
    assert body["results"][1]["match_reasons"] == ["unconfirmed", "500 m"]
    assert len(body["results"][1]["sources"]) == 1
    assert body["results"][0]["sources"] == []
