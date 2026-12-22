"""One transparent score per search result. The README explains it in plain words.

- Distance gives up to 1 point: 1 at the search point, 0 at the edge of the radius.
- Each requested attribute that places have data for: +2 if the place is known to have it,
  -2 if it is known not to, 0 if unknown.
- When "open now" is asked: +2 if the place is open, 0 if its hours are unknown. Closed places are
  removed before ranking.
- An unconfirmed place counts as 300 m further away, but never as more than 30% of the radius. So
  a confirmed place a little further away comes first, one at the other end of the radius doesn't.

One match is worth more than any difference in distance, so a place that matches more of the
request comes first, and distance orders the places that match equally.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from app.services.filters import Attribute
from app.services.opening_hours import OpenStatus

MATCH_POINTS = 2
UNCONFIRMED_PENALTY_M = 300
MAX_UNCONFIRMED_PENALTY = 0.3


@dataclass(frozen=True)
class Score:
    points: float
    reasons: tuple[str, ...]


def score_place(
    *,
    distance_m: float,
    radius_m: int | None,
    confirmed: bool,
    attributes: Mapping[str, bool],
    requested: Collection[Attribute],
    open_now: bool,
    status: OpenStatus,
) -> Score:
    """No radius means all of Baku. There distance and the penalty for it give no points."""
    points = 0.0
    if radius_m is not None:
        points = max(0.0, 1 - distance_m / radius_m)
        if not confirmed:
            # May go below 0, so that places near the edge keep their order.
            points -= min(UNCONFIRMED_PENALTY_M / radius_m, MAX_UNCONFIRMED_PENALTY)
    reasons: list[str] = []
    for attribute in requested:
        known = attributes.get(attribute.value)
        if known is not None:
            points += MATCH_POINTS if known else -MATCH_POINTS
            reasons.append(attribute.value if known else f"no {attribute.value}")
    if open_now and status == "open":
        points += MATCH_POINTS
        reasons.append("open")
    if not confirmed:
        reasons.append("unconfirmed")
    reasons.append(format_distance(distance_m))
    return Score(round(points, 3), tuple(reasons))


def ranking_key(points: float, distance_m: float, place_id: int) -> tuple[float, float, int]:
    """The highest score first, then the closest place, then the lowest id."""
    return (-points, distance_m, place_id)


def format_distance(meters: float) -> str:
    rounded = round(meters, -1)
    if rounded < 1000:
        return f"{rounded:.0f} m"
    return f"{meters / 1000:.1f} km"
