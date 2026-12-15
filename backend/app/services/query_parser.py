import asyncio
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx2
from pydantic import ValidationError

from app.config import Settings
from app.services.categories import normalize
from app.services.fallback_parser import parse_with_rules
from app.services.filters import SearchFilters
from app.services.llm_client import LlmClient, LlmError

logger = logging.getLogger(__name__)

ParserName = Literal["llm", "fallback", "cache"]

TIMEOUT_S = 10.0
_PROMPT_FILE = Path(__file__).resolve().parents[1] / "prompts" / "query_parser.md"
SYSTEM_PROMPT = _PROMPT_FILE.read_text(encoding="utf-8").strip()
_SCHEMA = SearchFilters.model_json_schema()
_MAX_ANSWERS = 2  # the first one, and one more if it is invalid


@dataclass(frozen=True)
class ParseResult:
    filters: SearchFilters
    parser: ParserName


@dataclass(frozen=True)
class LlmParse:
    """Filters from the LLM. Tokens and latency cover all answers, including an invalid one."""

    filters: SearchFilters
    input_tokens: int
    output_tokens: int
    latency_ms: float


async def parse_with_llm(client: LlmClient, query: str, *, deadline: float) -> LlmParse:
    """Raise LlmError if there is no valid answer by the deadline (event loop time)."""
    input_tokens = output_tokens = 0
    latency_ms = 0.0
    for _ in range(_MAX_ANSWERS):
        completion = await client.complete(SYSTEM_PROMPT, query, _SCHEMA, deadline=deadline)
        input_tokens += completion.input_tokens or 0
        output_tokens += completion.output_tokens or 0
        latency_ms += completion.latency_ms
        try:
            filters = SearchFilters.model_validate_json(_extract_json(completion.text))
        except ValidationError:
            continue
        return LlmParse(filters, input_tokens, output_tokens, latency_ms)
    raise LlmError(
        f"no valid answer in {_MAX_ANSWERS} tries "
        f"input_tokens={input_tokens} output_tokens={output_tokens}"
    )


def _extract_json(text: str) -> str:
    """Models without JSON support like to wrap the object in text or a code fence."""
    return text[text.find("{") : text.rfind("}") + 1]


class QueryParser:
    """Answers from the cache, then from the LLM, and from the rules if the LLM fails."""

    def __init__(
        self, client: LlmClient | None, *, timeout_s: float = TIMEOUT_S, cache_size: int = 1000
    ) -> None:
        self._client = client
        self._timeout_s = timeout_s
        self._cache: OrderedDict[str, SearchFilters] = OrderedDict()
        self._cache_size = cache_size

    async def parse(self, query: str) -> ParseResult:
        key = normalize(query)
        if key in self._cache:
            self._cache.move_to_end(key)
            logger.info("Query parsed: parser=cache")
            return ParseResult(self._cache[key], "cache")

        if self._client is None:
            logger.info("Query parsed: parser=fallback reason=no LLM is configured")
            return ParseResult(parse_with_rules(query), "fallback")

        started = time.perf_counter()
        deadline = asyncio.get_running_loop().time() + self._timeout_s
        try:
            result = await parse_with_llm(self._client, query, deadline=deadline)
        except LlmError as error:
            # A permanent error needs somebody to fix the settings or the account.
            logger.log(
                logging.ERROR if error.permanent else logging.WARNING,
                "Query parsed: parser=fallback model=%s latency_ms=%.0f reason=%s",
                self._client.model,
                (time.perf_counter() - started) * 1000,
                error,
            )
            # Not cached, so that the next request gets another chance at a better answer.
            return ParseResult(parse_with_rules(query), "fallback")

        logger.info(
            "Query parsed: parser=llm model=%s latency_ms=%.0f input_tokens=%d output_tokens=%d",
            self._client.model,
            (time.perf_counter() - started) * 1000,
            result.input_tokens,
            result.output_tokens,
        )
        self._cache[key] = result.filters
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return ParseResult(result.filters, "llm")


def create_llm_client(settings: Settings, http: httpx2.AsyncClient) -> LlmClient | None:
    """None if no key or no model is configured."""
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
    if not key or not settings.llm_model:
        return None
    return LlmClient(
        base_url=settings.llm_base_url,
        api_key=key,
        model=settings.llm_model,
        http=http,
        json_mode=settings.llm_json_mode,
        reasoning_effort=settings.llm_reasoning_effort,
        temperature=settings.llm_temperature,
    )
