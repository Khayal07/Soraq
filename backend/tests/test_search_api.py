from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Place
from app.routers.search import get_query_parser
from app.services.categories import normalize
from app.services.places import normalized
from app.services.query_parser import QueryParser
from tests.fake_llm import FakeLlm, answer
from tests.test_places_api import LAT, LNG, place

client = TestClient(app)
NOTHING: dict[str, Any] = {"categories": [], "attributes": [], "radius_m": None}


@pytest.fixture(autouse=True)
def seeded(session: Session) -> None:
    session.add_all(
        [
            place(1, "Far Çay Evi", "chayxana", 2000),
            place(2, "Near Kafe", "cafe", 100, name_en="Near EN"),
            place(3, "Çay Evi", "chayxana", 500, opening_hours="24/7"),
            place(4, "Lavazza İçərişəhər", "coffee_shop", 300),
            place(5, "Bar 100% Pub", "bar", 400),
            place(6, "Adsız", "restaurant", 600, name_ru="Чайка"),
        ]
    )
    session.commit()


@pytest.fixture(autouse=True)
def _restore_parser() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def use_llm(**changes: Any) -> FakeLlm:  # noqa: ANN401
    """Make the LLM answer with the given filters."""
    fake = FakeLlm(answer(**(NOTHING | changes)))
    parser = QueryParser(fake.client)
    app.dependency_overrides[get_query_parser] = lambda: parser
    return fake


def search(query: str = "x", **changes: Any) -> dict[str, Any]:  # noqa: ANN401
    body = {"query": query, "lat": LAT, "lng": LNG} | changes
    response = client.post("/api/search", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def names(body: dict[str, Any]) -> list[str]:
    return [item["name"] for item in body["results"]]


def test_response() -> None:
    use_llm(categories=["chayxana"], attributes=["quiet"])
    body = search("  yaxında   sakit çayxana ")

    nearby = client.get(
        "/api/places/nearby",
        params={"lat": LAT, "lng": LNG, "category": "chayxana", "radius_m": 10_000},
    )
    results = body.pop("results")
    assert body == {
        "query": "yaxında sakit çayxana",
        "filters": {
            "intent": "search",
            "categories": ["chayxana"],
            "attributes": ["quiet"],
            "radius_m": None,
            "open_now": False,
            "name_query": None,
        },
        "parser": "llm",
        "not_searched": None,
        # Only one çayxana within 1 km, so the radius grew to 3 km and then to 10 km.
        "applied": {
            "categories": ["chayxana"],
            "radius_m": 10_000,
            "radius_expanded": True,
            "whole_city": False,
            "name_query": None,
            "open_now": False,
            "attributes": [],
        },
        "not_applied": [{"attribute": "quiet", "reason": "no data yet"}],
        "message": None,
    }
    added = {"open_status", "attributes", "score", "match_reasons", "sources", "source"}
    added |= {"confirmed", "confirmed_at", "confirmed_by"}
    assert [{k: v for k, v in item.items() if k not in added} for item in results] == nearby.json()
    first = results[0]
    assert (first["name"], first["open_status"], first["attributes"]) == ("Çay Evi", "open", {})
    assert first["score"] == pytest.approx(0.92, abs=0.001)
    assert first["match_reasons"] == ["unconfirmed", "500 m"]
    assert [item["open_status"] for item in results] == ["open", "unknown"]


def test_several_categories_are_sorted_by_distance() -> None:
    use_llm(categories=["chayxana", "cafe"])

    assert names(search()) == ["Near Kafe", "Çay Evi", "Far Çay Evi"]


def test_no_category_means_any() -> None:
    use_llm()

    assert len(names(search())) == 5


def test_radius_is_applied() -> None:
    use_llm(categories=["chayxana"], radius_m=3000)
    body = search()

    assert names(body) == ["Çay Evi", "Far Çay Evi"]
    assert body["applied"]["radius_m"] == 3000


def test_limit() -> None:
    use_llm()

    assert names(search(limit=2)) == ["Near Kafe", "Lavazza İçərişəhər"]


@pytest.mark.parametrize(
    ("name_query", "expected"),
    [
        ("lavazza", ["Lavazza İçərişəhər"]),
        ("iceriseher", ["Lavazza İçərişəhər"]),
        ("İÇƏRİŞƏHƏR", ["Lavazza İçərişəhər"]),
        ("cay evi", ["Çay Evi"]),
        ("near en", ["Near Kafe"]),
        ("ЧАЙКА", ["Adsız"]),
        ("100%", ["Bar 100% Pub"]),
        ("%", ["Bar 100% Pub"]),
        ("_", []),
        ("\\", []),
        ("nowhere", []),
    ],
)
def test_name_query(name_query: str, expected: list[str]) -> None:
    use_llm(name_query=name_query)

    assert names(search()) == expected


def test_a_name_search_ignores_the_category() -> None:
    use_llm(name_query="lavazza", categories=["bar"])
    body = search()

    assert names(body) == ["Lavazza İçərişəhər"]
    assert body["applied"]["categories"] == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        ({"open_now": True}, []),
        ({"attributes": ["wifi", "late_night"]}, []),
        ({"attributes": ["quiet", "wifi", "cheap"]}, ["quiet", "cheap"]),
        ({"categories": ["hookah_lounge"]}, []),
        ({"categories": ["tobacco_shop"], "attributes": ["hookah"]}, []),
    ],
)
def test_not_applied(changes: dict[str, Any], expected: list[str]) -> None:
    use_llm(**changes)

    not_applied = search()["not_applied"]
    assert [item["attribute"] for item in not_applied] == expected
    assert all(item["reason"] == "no data yet" for item in not_applied)


def test_unsupported_request() -> None:
    use_llm(intent="unsupported")
    body = search("salam necəsən")

    assert body["filters"]["intent"] == "unsupported"
    assert body["results"] == []
    assert body["applied"] is None
    assert body["not_applied"] == []
    assert body["message"]


def test_second_request_comes_from_the_cache() -> None:
    use_llm(categories=["chayxana"])

    assert [search("çayxana")["parser"], search("cayxana")["parser"]] == ["llm", "cache"]


def test_works_without_an_llm_key() -> None:
    """No override here: this is the app's own parser, with LLM_API_KEY blank."""
    body = search("yaxında çayxana")

    assert body["parser"] == "fallback"
    assert names(body) == ["Çay Evi", "Far Çay Evi"]


@pytest.mark.parametrize(
    "changes",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "\u0000"},
        {"query": "a" * 301},
        {"query": None},
        {"lat": 91},
        {"lng": -181},
        {"lat": None},
        {"limit": 0},
        {"limit": 101},
    ],
)
def test_bad_input_is_rejected(changes: dict[str, Any]) -> None:
    fake = use_llm()
    body = {"query": "kafe", "lat": LAT, "lng": LNG} | changes

    assert client.post("/api/search", json=body).status_code == 422
    assert fake.requests == []


def test_longest_allowed_query() -> None:
    use_llm()

    assert search("a" * 300)["parser"] == "llm"


@pytest.mark.parametrize(
    ("raw_body", "status"),
    [
        ('{"query": "kafe", "lat": NaN, "lng": 49.8}', 422),
        ('{"query": "kafe", "lat": 1e999, "lng": 49.8}', 422),
        ('{"query": "kafe", "lat": "\\ud800", "lng": 49.8}', 422),
        ('{"query": "kafe \\ud800 \\u0000", "lat": 40.3, "lng": 49.8}', 200),
        ("not json", 422),
        ("[]", 422),
    ],
)
def test_broken_json_values_never_crash(raw_body: str, status: int) -> None:
    quiet_client = TestClient(app, raise_server_exceptions=False)
    response = quiet_client.post(
        "/api/search", content=raw_body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == status
    if status == 422:
        assert response.json()["detail"][0]["msg"]


def test_name_folding_in_sql_matches_normalize(session: Session) -> None:
    tricky = ["İSTİKLAL ÇAY", "IĞDIR", "Şəhər ÖZÜ", "ЧАЙХАНА Ёлка", "Café Ñ", "QƏLYAN-ALTI"]
    for number, name in enumerate(tricky, start=100):
        session.add(place(number, name, "cafe", 50))
    session.commit()

    query = select(Place.name, normalized(Place.name)).where(Place.osm_id >= 100)
    folded = {name: value for name, value in session.execute(query)}
    assert folded == {name: normalize(name) for name in tricky}
