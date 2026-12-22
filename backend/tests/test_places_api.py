from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import Place

LAT, LNG = 40.3710, 49.8366
METERS_PER_DEGREE_LAT = 111_041  # at this latitude

client = TestClient(app)


def place(osm_id: int, name: str | None, category: str, meters_north: float, **extra: Any) -> Place:  # noqa: ANN401
    lat = LAT + meters_north / METERS_PER_DEGREE_LAT
    return Place(
        source="osm",
        source_id=f"node/{osm_id}",
        osm_type="node",
        osm_id=osm_id,
        name=name,
        category=category,
        raw_tags={},
        geom=f"SRID=4326;POINT({LNG} {lat})",
        **extra,
    )


@pytest.fixture(autouse=True)
def seeded(session: Session) -> None:
    session.add_all(
        [
            # not in distance order, so that sorting is really tested
            place(1, "Far", "cafe", 2000),
            place(2, "Near", "cafe", 100, name_en="Near EN", address="Nizami 1", phone="123"),
            place(3, "Middle", "chayxana", 500, opening_hours="24/7", website="https://a.az"),
        ]
    )
    session.commit()


def nearby(**params: Any) -> list[dict[str, Any]]:  # noqa: ANN401
    response = client.get("/api/places/nearby", params={"lat": LAT, "lng": LNG} | params)
    assert response.status_code == 200, response.text
    return response.json()


def names(places: list[dict[str, Any]]) -> list[str]:
    return [item["name"] for item in places]


def test_nearby_is_sorted_by_distance_and_cut_at_the_default_radius() -> None:
    places = nearby()

    assert names(places) == ["Near", "Middle"]
    assert places[0]["distance_m"] == pytest.approx(100, rel=0.01)
    assert places[1]["distance_m"] == pytest.approx(500, rel=0.01)


def test_nearby_radius() -> None:
    assert names(nearby(radius_m=200)) == ["Near"]
    assert names(nearby(radius_m=10_000)) == ["Near", "Middle", "Far"]


def test_nearby_category_filter() -> None:
    assert names(nearby(category="chayxana")) == ["Middle"]
    assert nearby(category="bar") == []
    assert names(nearby(category="")) == ["Near", "Middle"]


def test_nearby_limit_keeps_the_closest() -> None:
    assert names(nearby(radius_m=10_000, limit=2)) == ["Near", "Middle"]


def test_nearby_result_fields() -> None:
    result = nearby(limit=1)[0]

    assert result.pop("distance_m") > 0
    assert result.pop("lat") == pytest.approx(LAT + 100 / METERS_PER_DEGREE_LAT)
    assert result.pop("lng") == pytest.approx(LNG)
    assert result == {
        "id": 2,
        "name": "Near",
        "name_az": None,
        "name_ru": None,
        "name_en": "Near EN",
        "category": "cafe",
        "address": "Nizami 1",
        "opening_hours": None,
        "phone": "123",
        "website": None,
    }


@pytest.mark.parametrize(
    "params",
    [
        {"lat": 91},
        {"lat": -91},
        {"lng": 181},
        {"lng": -181},
        {"lat": "nan"},
        {"lng": "inf"},
        {"lat": "abc"},
        {"lat": None},
        {"radius_m": 0},
        {"radius_m": 10_001},
        {"limit": 0},
        {"limit": 101},
        {"category": "spaceship"},
    ],
)
def test_nearby_rejects_bad_input(params: dict[str, Any]) -> None:
    query = {"lat": LAT, "lng": LNG} | params
    query = {key: value for key, value in query.items() if value is not None}

    assert client.get("/api/places/nearby", params=query).status_code == 422


def test_categories_lists_all_with_counts() -> None:
    response = client.get("/api/categories")

    assert response.status_code == 200
    assert {item["category"]: item["count"] for item in response.json()} == {
        "chayxana": 1,
        "hookah_lounge": 0,
        "coffee_shop": 0,
        "cafe": 2,
        "restaurant": 0,
        "fast_food": 0,
        "bar": 0,
        "tobacco_shop": 0,
    }


def test_place_by_id() -> None:
    response = client.get("/api/places/3")

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["name"], body["category"]) == (3, "Middle", "chayxana")
    assert (body["osm_type"], body["osm_id"]) == ("node", 3)
    assert (body["opening_hours"], body["website"]) == ("24/7", "https://a.az")
    assert body["lng"] == pytest.approx(LNG)
    assert "distance_m" not in body


@pytest.mark.parametrize(
    ("place_id", "status"), [("999", 404), ("0", 422), ("abc", 422), (str(2**63), 422)]
)
def test_unknown_or_invalid_place_id(place_id: str, status: int) -> None:
    assert client.get(f"/api/places/{place_id}").status_code == status
