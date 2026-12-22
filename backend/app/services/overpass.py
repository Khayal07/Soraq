import hashlib
import json
import logging
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import httpx2

logger = logging.getLogger(__name__)

Area = Literal["raions", "bbox"]
Line = list[tuple[float, float]]

# OSM has no boundary for Baku as a whole: the "Bakı" relation covers only the inner city.
# Its 12 raions are mapped, and together they make up the city's administrative area.
BAKU_RAIONS = {
    11825936: "Binəqədi",
    11825937: "Qaradağ",
    11826939: "Yasamal",
    11826940: "Səbail",
    11826962: "Nəsimi",
    11827003: "Nərimanov",
    11827201: "Nizami",
    11827202: "Xətai",
    11827203: "Sabunçu",
    11827250: "Suraxanı",
    11827332: "Xəzər",
    11827333: "Pirallahı",
}
# Fallback: south, west, north, east. Also covers Xırdalan and part of Sumqayıt,
# and leaves out the south of Qaradağ.
BAKU_BBOX = (40.25, 49.70, 40.60, 50.40)

_AREA_ID_OFFSET = 3_600_000_000  # Overpass area id = relation id + this
BOUNDARIES_QUERY = (
    f"[out:json][timeout:120];relation(id:{','.join(map(str, BAKU_RAIONS))});out geom;"
)
_AMENITIES = "cafe|restaurant|fast_food|bar|pub|hookah_lounge"
_SHOPS = "tobacco|e-cigarette"

_USER_AGENT = "osm-places-import/0.1"
_MAX_TRIES = 6
_FIRST_WAIT_S = 5.0
_MAX_WAIT_S = 60.0
_TIMEOUT_S = 180.0


class OverpassError(RuntimeError):
    pass


class _TemporaryError(OverpassError):
    """Worth another try. `retry_after` is the wait the server asked for, in seconds."""

    def __init__(self, message: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def build_query(area: Area) -> str:
    if area == "raions":
        ids = ",".join(str(_AREA_ID_OFFSET + relation) for relation in BAKU_RAIONS)
        # The areas are part of the output so that a missing one can be noticed.
        setup = f"area(id:{ids})->.baku;.baku out ids;"
        where = "(area.baku)"
    else:
        setup = ""
        where = "({},{},{},{})".format(*BAKU_BBOX)
    return (
        f"[out:json][timeout:120];{setup}"
        f'(nw["amenity"~"^({_AMENITIES})$"]{where};'
        f'nw["shop"~"^({_SHOPS})$"]{where};);'
        "out meta center;"  # meta: the date of the last edit
    )


def cache_path(area: Area, cache_dir: Path) -> Path:
    return _cache_path(area, build_query(area), cache_dir)


def boundaries_path(cache_dir: Path) -> Path:
    return _cache_path("boundaries", BOUNDARIES_QUERY, cache_dir)


def _cache_path(name: str, query: str, cache_dir: Path) -> Path:
    """The name includes a hash of the query, so changing the query invalidates the cache."""
    digest = hashlib.sha256(query.encode()).hexdigest()[:8]
    return cache_dir / f"overpass_{name}_{digest}.json"


def fetch(
    area: Area,
    cache_dir: Path,
    url: str,
    *,
    refresh: bool = False,
    client: httpx2.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Return the Overpass response for the area, from the cache if there is one."""
    return _fetch(
        build_query(area),
        cache_path(area, cache_dir),
        url,
        lambda data: _check_complete(area, data),
        refresh=refresh,
        client=client,
        sleep=sleep,
    )


def fetch_boundaries(
    cache_dir: Path,
    url: str,
    *,
    client: httpx2.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[list[Line]]:
    """The outlines of the 12 raions, from the cache if there is one. See raion_lines()."""
    path = boundaries_path(cache_dir)
    data = _fetch(BOUNDARIES_QUERY, path, url, raion_lines, client=client, sleep=sleep)
    return raion_lines(data)


def raion_lines(data: dict[str, Any]) -> list[list[Line]]:
    """For each raion the pieces of its border, as (lng, lat) points. The sea is included."""
    found = {element["id"]: element for element in data.get("elements", [])}
    if missing := [name for relation, name in BAKU_RAIONS.items() if relation not in found]:
        raise OverpassError(f"Overpass sent no boundary for {', '.join(missing)}. Try again later.")
    return [
        [
            [(point["lon"], point["lat"]) for point in member["geometry"]]
            for member in found[relation]["members"]
            if member["type"] == "way" and member["role"] in ("outer", "inner")
        ]
        for relation in BAKU_RAIONS
    ]


def _fetch(
    query: str,
    path: Path,
    url: str,
    check: Callable[[dict[str, Any]], object],
    *,
    refresh: bool = False,
    client: httpx2.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    if path.exists() and not refresh:
        logger.info("Using cached response %s", path)
        return json.loads(path.read_bytes())

    if client is None:
        with httpx2.Client() as own_client:
            response = _download(own_client, url, query, sleep)
    else:
        response = _download(client, url, query, sleep)

    data = response.json()
    check(data)

    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_bytes(response.content)
    partial.replace(path)  # atomic, so an interrupted run leaves no broken cache file
    logger.info("Saved response to %s", path)
    return data


def _download(
    client: httpx2.Client, url: str, query: str, sleep: Callable[[float], None]
) -> httpx2.Response:
    wait = _FIRST_WAIT_S
    for attempt in range(1, _MAX_TRIES + 1):
        logger.info("Requesting data from Overpass (try %d of %d)", attempt, _MAX_TRIES)
        try:
            return _request(client, url, query)
        except _TemporaryError as error:
            if attempt == _MAX_TRIES:
                raise OverpassError(f"gave up after {_MAX_TRIES} tries: {error}") from error
            pause = max(wait * random.uniform(1.0, 1.2), error.retry_after)
            logger.warning("%s. Trying again in %.0f s", error, pause)
            sleep(pause)
            wait = min(wait * 2, _MAX_WAIT_S)
    raise AssertionError("unreachable")


def _request(client: httpx2.Client, url: str, query: str) -> httpx2.Response:
    try:
        response = client.post(
            url, data={"data": query}, headers={"User-Agent": _USER_AGENT}, timeout=_TIMEOUT_S
        )
    except httpx2.TransportError as error:
        raise _TemporaryError(f"Overpass is unreachable ({error!r})") from error

    status = response.status_code
    if status == 429 or status >= 500:
        retry_after = response.headers.get("Retry-After", "")
        raise _TemporaryError(
            f"Overpass answered {status}", float(retry_after) if retry_after.isdigit() else 0.0
        )
    if status != 200:
        raise OverpassError(f"Overpass answered {status}: {response.text[:500]}")

    try:
        data = response.json()
    except ValueError as error:
        raise _TemporaryError("Overpass answered with something that is not JSON") from error
    # A query that runs out of time or memory still answers 200, with part of the data.
    if "remark" in data:
        raise _TemporaryError(f"Overpass returned incomplete data ({data['remark']})")
    return response


def _check_complete(area: Area, data: dict[str, Any]) -> None:
    elements = data.get("elements", [])
    if area == "raions":
        found = {element["id"] for element in elements if element["type"] == "area"}
        missing = [
            name
            for relation, name in BAKU_RAIONS.items()
            if _AREA_ID_OFFSET + relation not in found
        ]
        if missing:
            raise OverpassError(
                f"Overpass does not know these raions right now: {', '.join(missing)}. "
                "Try again later, or use --area bbox for an approximate area."
            )
    if not any(element["type"] != "area" for element in elements):
        raise OverpassError("Overpass returned no places")
