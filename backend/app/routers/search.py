from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.db import SessionDep
from app.schemas import AppliedFilters, NotApplied, NotSearched, SearchRequest, SearchResponse
from app.services.named_places import find_named_place
from app.services.query_parser import ParseResult, QueryParser, create_llm_client
from app.services.search import run_search

router = APIRouter(prefix="/api")

MESSAGES: dict[NotSearched, str] = {
    "unsupported": (
        "I can only search for places to eat, drink and smoke in Baku. "
        'Try something like "quiet çayxana nearby".'
    ),
    "not_understood": (
        'I did not understand what to look for. Name a kind of place, for example "çayxana nearby".'
    ),
}


@lru_cache
def get_query_parser() -> QueryParser:
    """One parser for the whole app, so that its cache and HTTP connections are shared."""
    return QueryParser(create_llm_client(get_settings(), httpx2.AsyncClient()))


def get_now() -> datetime:
    """The time that decides what is open. Tests replace it."""
    return datetime.now(UTC)


def _reason_not_to_search(parsed: ParseResult) -> NotSearched | None:
    if parsed.filters.intent == "unsupported":
        return "unsupported"
    # The rules always say "search". Without anything to search for, the nearest places would look
    # like an answer to a question that nobody understood.
    if parsed.parser == "fallback" and not parsed.filters.says_what_or_where():
        return "not_understood"
    return None


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    session: SessionDep,
    parser: Annotated[QueryParser, Depends(get_query_parser)],
    now: Annotated[datetime, Depends(get_now)],
) -> dict[str, Any]:
    parsed = await parser.parse(request.query)
    filters = parsed.filters
    reason = _reason_not_to_search(parsed)
    if reason and (named := await run_in_threadpool(find_named_place, session, request.query)):
        filters, reason = named, None
    response = {
        "query": request.query,
        "filters": filters,
        "parser": parsed.parser,
        "not_searched": reason,
    }
    if reason:
        nothing = {"applied": None, "not_applied": [], "results": []}
        return response | nothing | {"message": MESSAGES[reason]}

    outcome = await run_in_threadpool(
        run_search, session, filters, request.lat, request.lng, request.limit, now
    )
    applied = AppliedFilters(
        categories=outcome.categories,
        radius_m=outcome.radius_m,
        radius_expanded=outcome.radius_expanded,
        whole_city=outcome.radius_m is None,
        name_query=filters.name_query,
        open_now=filters.open_now,
        attributes=outcome.applied_attributes,
    )
    not_applied = [
        NotApplied(attribute=attribute, reason="no data yet")
        for attribute in outcome.attributes_without_data
    ]
    return response | {
        "applied": applied,
        "not_applied": not_applied,
        "message": None,
        "results": outcome.results,
    }
