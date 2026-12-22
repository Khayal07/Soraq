"""Requests that the rules can't make sense of, when there is no LLM."""

import httpx2
import pytest
from sqlalchemy.orm import Session

from tests.test_places_api import place
from tests.test_search_api import _restore_parser, names, search, use_llm  # noqa: F401

pytestmark = pytest.mark.usefixtures("_restore_parser")


@pytest.fixture(autouse=True)
def seeded(session: Session) -> None:
    session.add_all(
        [
            place(1, "MALACANNES", "restaurant", 300),
            place(2, "Çay Evi", "chayxana", 100, opening_hours="24/7"),
            place(3, "Hops", "bar", 200, opening_hours="24/7"),
            place(4, "Bağlı", "cafe", 50, opening_hours="off"),
        ]
    )
    session.commit()


@pytest.mark.parametrize(
    "query",
    [
        "hava necədir",
        "salam",
        "KFC",
        "sakit yer",  # the rules don't know attributes
        "anam hardadır",
    ],
)
def test_nothing_is_shown_as_a_best_match(query: str) -> None:
    body = search(query)

    assert body["parser"] == "fallback"
    assert body["not_searched"] == "not_understood"
    assert (body["results"], body["applied"], body["not_applied"]) == ([], None, [])
    assert body["message"]


def test_a_place_asked_for_by_name_is_looked_up() -> None:
    body = search("Malacannes hardadır")

    assert body["parser"] == "fallback"
    assert names(body) == ["MALACANNES"]
    assert body["applied"]["name_query"] == "Malacannes"
    assert (body["not_searched"], body["message"]) == (None, None)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("çayxana", ["Çay Evi"]),
        ("indi açıq bar", ["Hops"]),
        ("500 metr", ["Bağlı", "Çay Evi", "Hops", "MALACANNES"]),
        ("5 dəqiqə piyada", ["Bağlı", "Çay Evi", "Hops", "MALACANNES"]),
        # Open places first, then unknown hours, and no closed ones
        ("indi açıq", ["Çay Evi", "Hops", "MALACANNES"]),
    ],
)
def test_one_thing_understood_is_enough(query: str, expected: list[str]) -> None:
    body = search(query)

    assert names(body) == expected
    assert body["not_searched"] is None


def test_a_failing_llm_leads_to_the_same_answer() -> None:
    use_llm().replies = [httpx2.Response(401)]
    body = search("hava necədir")

    assert (body["parser"], body["not_searched"]) == ("fallback", "not_understood")


def test_the_llm_may_search_for_anything_nearby() -> None:
    use_llm()
    body = search("yaxında nə var")

    assert len(names(body)) == 4
    assert body["not_searched"] is None


def test_unsupported_is_something_else() -> None:
    use_llm(intent="unsupported")

    assert search("hava necədir")["not_searched"] == "unsupported"
