from functools import lru_cache
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.db import SessionDep
from app.schemas import AppliedFilters, SearchRequest, SearchResponse
from app.services.places import find_nearby
from app.services.query_parser import QueryParser, create_llm_client

router = APIRouter(prefix="/api")

DEFAULT_RADIUS_M = 1000
UNSUPPORTED_MESSAGE = (
    "I can only search for places to eat, drink and smoke in Baku. "
    'Try something like "quiet çayxana nearby".'
)


@lru_cache
def get_query_parser() -> QueryParser:
    """One parser for the whole app, so that its cache and HTTP connections are shared."""
    return QueryParser(create_llm_client(get_settings(), httpx2.AsyncClient()))


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    session: SessionDep,
    parser: Annotated[QueryParser, Depends(get_query_parser)],
) -> dict[str, Any]:
    parsed = await parser.parse(request.query)
    filters = parsed.filters
    response = {"query": request.query, "filters": filters, "parser": parsed.parser}
    if filters.intent == "unsupported":
        nothing = {"applied": None, "not_applied": [], "results": []}
        return response | nothing | {"message": UNSUPPORTED_MESSAGE}

    applied = AppliedFilters(
        categories=filters.categories,
        radius_m=filters.radius_m or DEFAULT_RADIUS_M,
        name_query=filters.name_query,
    )
    results = await run_in_threadpool(
        find_nearby,
        session,
        request.lat,
        request.lng,
        applied.radius_m,
        request.limit,
        applied.categories,
        applied.name_query,
    )
    requested = {"open_now": filters.open_now, "attributes": bool(filters.attributes)}
    return response | {
        "applied": applied,
        "not_applied": [name for name, is_requested in requested.items() if is_requested],
        "message": None,
        "results": results,
    }
