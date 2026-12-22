import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from app.services.overpass import BAKU_RAIONS, OverpassError, build_query, cache_path, fetch

URL = "https://overpass.test/api/interpreter"
PLACE = {"type": "node", "id": 1, "lat": 40.37, "lon": 49.83, "tags": {"amenity": "cafe"}}
AREAS = [{"type": "area", "id": 3_600_000_000 + relation} for relation in BAKU_RAIONS]
GOOD = {"elements": [*AREAS, PLACE]}

Reply = httpx2.Response | Exception


class FakeOverpass:
    """Answers requests with the given replies, in order, and records what happened."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []
        self.waits: list[float] = []
        self.client = httpx2.Client(transport=httpx2.MockTransport(self._handle))

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def run(tmp_path: Path) -> Callable[..., dict[str, Any]]:
    def _run(fake: FakeOverpass, **options: Any) -> dict[str, Any]:  # noqa: ANN401
        arguments = {"area": "raions", "cache_dir": tmp_path, "url": URL} | options
        return fetch(**arguments, client=fake.client, sleep=fake.waits.append)

    return _run


def ok(body: dict[str, Any] = GOOD) -> httpx2.Response:
    return httpx2.Response(200, json=body)


def test_raions_query_asks_for_nodes_and_ways_in_every_raion() -> None:
    query = build_query("raions")

    assert len(BAKU_RAIONS) == 12
    assert all(str(3_600_000_000 + relation) in query for relation in BAKU_RAIONS)
    assert 'nw["amenity"~"^(cafe|restaurant|fast_food|bar|pub|hookah_lounge)$"](area.baku)' in query
    assert 'nw["shop"~"^(tobacco|e-cigarette)$"](area.baku)' in query
    assert "out meta center" in query  # meta: the date of the last edit


def test_bbox_query_uses_the_fallback_box() -> None:
    assert "(40.25,49.7,40.6,50.4)" in build_query("bbox")


def test_second_run_uses_the_cache(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(ok())

    assert run(fake) == GOOD
    assert run(fake) == GOOD
    assert len(fake.requests) == 1


def test_refresh_ignores_the_cache(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(ok(), ok())

    run(fake)
    run(fake, refresh=True)
    assert len(fake.requests) == 2


def test_each_area_has_its_own_cache_file(tmp_path: Path) -> None:
    assert cache_path("raions", tmp_path) != cache_path("bbox", tmp_path)


def test_request_sends_the_query_and_a_user_agent(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(ok())
    run(fake)

    request = fake.requests[0]
    assert parse_qs(request.content.decode()) == {"data": [build_query("raions")]}
    assert request.headers["user-agent"] == "osm-places-import/0.1"


@pytest.mark.parametrize(
    "failure",
    [
        httpx2.Response(502),
        httpx2.Response(504),
        httpx2.Response(429),
        httpx2.Response(200, text="<html>busy</html>"),
        httpx2.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"}),
        httpx2.ReadTimeout("slow"),
        httpx2.ConnectError("down"),
    ],
)
def test_temporary_failures_are_retried(run: Callable[..., dict[str, Any]], failure: Reply) -> None:
    fake = FakeOverpass(failure, ok())

    assert run(fake) == GOOD
    assert len(fake.waits) == 1


def test_waits_grow_between_retries(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(*[httpx2.Response(502) for _ in range(4)], ok())
    run(fake)

    assert fake.waits == sorted(fake.waits)
    assert fake.waits[-1] >= 4 * fake.waits[0]


def test_retry_after_header_is_respected(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(httpx2.Response(429, headers={"Retry-After": "42"}), ok())
    run(fake)

    assert fake.waits[0] >= 42


def test_gives_up_after_six_tries_and_caches_nothing(
    run: Callable[..., dict[str, Any]], tmp_path: Path
) -> None:
    fake = FakeOverpass(*[httpx2.Response(502) for _ in range(10)])

    with pytest.raises(OverpassError, match="502"):
        run(fake)
    assert len(fake.requests) == 6
    assert list(tmp_path.iterdir()) == []


def test_bad_request_is_not_retried(run: Callable[..., dict[str, Any]]) -> None:
    fake = FakeOverpass(httpx2.Response(400, text="parse error"))

    with pytest.raises(OverpassError, match="400"):
        run(fake)
    assert len(fake.requests) == 1


def test_partial_answer_is_never_cached(run: Callable[..., dict[str, Any]], tmp_path: Path) -> None:
    partial = GOOD | {"remark": "runtime error: Query timed out"}
    fake = FakeOverpass(*[ok(partial) for _ in range(6)])

    with pytest.raises(OverpassError, match="timed out"):
        run(fake)
    assert list(tmp_path.iterdir()) == []


def test_missing_raion_stops_the_import(run: Callable[..., dict[str, Any]], tmp_path: Path) -> None:
    fake = FakeOverpass(ok({"elements": [*AREAS[1:], PLACE]}))

    with pytest.raises(OverpassError, match="--area bbox"):
        run(fake)
    assert list(tmp_path.iterdir()) == []


def test_answer_without_places_is_an_error(run: Callable[..., dict[str, Any]]) -> None:
    with pytest.raises(OverpassError, match="no places"):
        run(FakeOverpass(ok({"elements": []})), area="bbox")


def test_cache_file_is_the_raw_response(run: Callable[..., dict[str, Any]], tmp_path: Path) -> None:
    run(FakeOverpass(ok()))

    assert json.loads(cache_path("raions", tmp_path).read_text(encoding="utf-8")) == GOOD
