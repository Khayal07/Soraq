"""A stand-in for the LLM API, used through the real HTTP client."""

import asyncio
import json
from typing import Any

import httpx2

from app.services.llm_client import LlmClient

KEY = "sk-test-secret"

VALID_ANSWER: dict[str, Any] = {
    "intent": "search",
    "categories": ["chayxana"],
    "attributes": ["quiet"],
    "radius_m": None,
    "open_now": False,
    "name_query": None,
}

Reply = httpx2.Response | Exception | float


def answer(content: Any = None, **changes: Any) -> httpx2.Response:  # noqa: ANN401
    """A chat completion. `content` replaces the whole text; `changes` edit the valid answer."""
    text = json.dumps(VALID_ANSWER | changes) if content is None else content
    choice = {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
    usage = {"prompt_tokens": 400, "completion_tokens": 40}
    return httpx2.Response(200, json={"choices": [choice], "usage": usage})


class FakeLlm:
    """Gives the replies in order. A number means: take that many seconds, then answer."""

    def __init__(self, *replies: Reply, **client_options: Any) -> None:  # noqa: ANN401
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []
        self.waits: list[float] = []
        self.http = httpx2.AsyncClient(transport=httpx2.MockTransport(self._handle))
        options = {
            "base_url": "https://llm.test/v1/",
            "api_key": KEY,
            "model": "test-model",
            "reasoning_effort": "none",
            "temperature": 0.0,
        }
        self.client = LlmClient(
            http=self.http,
            sleep=self._sleep,
            **(options | client_options),
        )

    async def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int | float):
            await asyncio.sleep(reply)
            return answer()
        return reply

    async def _sleep(self, seconds: float) -> None:
        self.waits.append(seconds)

    def body(self, index: int = 0) -> dict[str, Any]:
        return json.loads(self.requests[index].content)
