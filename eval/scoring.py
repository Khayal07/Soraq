import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator

from app.services.categories import normalize
from app.services.filters import SearchFilters

CASES_FILE = Path(__file__).parent / "parser_cases.jsonl"

RADIUS_TOLERANCE = 0.2
# These decide the exact match. Attributes are reported but not scored.
SCORED_FIELDS = ("intent", "categories", "radius_m", "open_now", "name_query")

_DEFAULTS: dict[str, Any] = {
    "intent": "search",
    "categories": [],
    "attributes": [],
    "radius_m": None,
    "open_now": False,
    "name_query": None,
}


def _fill_in_defaults(value: Any) -> Any:  # noqa: ANN401
    if isinstance(value, SearchFilters):
        return value
    return SearchFilters.model_validate_json(json.dumps(_DEFAULTS | value))


class EvalCase(BaseModel):
    """One labeled query. Fields missing from `expected` have their default value."""

    query: str
    expected: Annotated[SearchFilters, BeforeValidator(_fill_in_defaults)]
    # holdout: written by a real user, a test set that is reported on its own
    source: Literal["seed", "generated", "holdout"]
    note: str = ""


def load_cases(path: Path = CASES_FILE) -> list[EvalCase]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [EvalCase.model_validate_json(line) for line in lines if line.strip()]


def score(expected: SearchFilters, got: SearchFilters | None) -> dict[str, bool]:
    """Which fields are right. Without an answer, nothing is."""
    if got is None:
        return dict.fromkeys((*SCORED_FIELDS, "attributes", "exact"), False)
    result = {
        "intent": got.intent == expected.intent,
        "categories": set(got.categories) == set(expected.categories),
        "radius_m": _radius_matches(expected.radius_m, got.radius_m),
        "open_now": got.open_now == expected.open_now,
        "name_query": normalize(got.name_query or "") == normalize(expected.name_query or ""),
        "attributes": set(got.attributes) == set(expected.attributes),
    }
    return result | {"exact": all(result[field] for field in SCORED_FIELDS)}


def _radius_matches(expected: int | None, got: int | None) -> bool:
    if expected is None or got is None:
        return expected == got
    return abs(got - expected) <= expected * RADIUS_TOLERANCE
