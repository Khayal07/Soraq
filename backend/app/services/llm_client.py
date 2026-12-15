import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

import httpx2

from app.services.log_safety import is_identifier

JsonMode = Literal["schema", "object"]

_RETRY_WAITS_S = (0.5, 1.5)


class LlmError(Exception):
    """The LLM gave no usable answer.

    `permanent` means that trying again would not help. `status` is the HTTP status, if any.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        permanent: bool = False,
        retry_after_s: float = 0.0,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.permanent = permanent
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: float  # of the successful request, without earlier failures and waits


class LlmClient:
    """Minimal client for any OpenAI-compatible chat completions API."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        http: httpx2.AsyncClient,
        json_mode: JsonMode = "schema",
        reasoning_effort: str | None = None,
        temperature: float | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._http = http
        self._json_mode = json_mode
        # Not every model accepts these, so they are sent only when set.
        options = {"reasoning_effort": reasoning_effort, "temperature": temperature}
        self._options = {key: value for key, value in options.items() if value is not None}
        self._sleep = sleep

    async def complete(
        self, system: str, user: str, schema: dict[str, Any], *, deadline: float
    ) -> Completion:
        """Ask for a JSON answer. Temporary failures are retried until the deadline.

        `deadline` is a time of the running event loop, see asyncio.timeout_at.
        """
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": self._response_format(schema),
            **self._options,
        }
        loop = asyncio.get_running_loop()
        try:
            async with asyncio.timeout_at(deadline):
                for wait in _RETRY_WAITS_S:
                    try:
                        return await self._request(body)
                    except LlmError as error:
                        wait = max(wait, error.retry_after_s)
                        if error.permanent or loop.time() + wait >= deadline:
                            raise
                    await self._sleep(wait)
                return await self._request(body)
        except TimeoutError as error:
            raise LlmError("the LLM request timed out") from error

    def _response_format(self, schema: dict[str, Any]) -> dict[str, Any]:
        if self._json_mode == "object":
            return {"type": "json_object"}
        return {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        }

    async def _request(self, body: dict[str, Any]) -> Completion:
        started = time.perf_counter()
        try:
            response = await self._http.post(
                self._url,
                json=body,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=None,  # the deadline in complete() covers the whole call
            )
        except httpx2.RequestError as error:
            raise LlmError(f"the LLM is unreachable ({type(error).__name__})") from error
        except (httpx2.InvalidURL, ValueError) as error:
            # The URL is broken, or the key has characters that are not allowed in a header.
            reason = f"the LLM settings are unusable ({type(error).__name__})"
            raise LlmError(reason, permanent=True) from error
        latency_ms = (time.perf_counter() - started) * 1000

        try:
            data = response.json()
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            data = {}
        if response.status_code != 200:
            raise self._to_error(response, data)

        choices = data.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        choice = choice if isinstance(choice, dict) else {}
        message = choice.get("message")
        # Some providers report a failure inside a 200 answer.
        if data.get("error") or choice.get("error") or not isinstance(message, dict):
            raise LlmError("the LLM answered 200 without a usable message")
        content = message.get("content")
        return Completion(
            text=content if isinstance(content, str) else "",
            input_tokens=_token_count(data, "prompt_tokens"),
            output_tokens=_token_count(data, "completion_tokens"),
            latency_ms=latency_ms,
        )

    def _to_error(self, response: httpx2.Response, data: dict[str, Any]) -> LlmError:
        status = response.status_code
        details = data.get("error")
        details = details if isinstance(details, dict) else {}
        # Without the provider's message: it may repeat parts of the key or of the query.
        reasons = [
            f"{name}={details[name]}"
            for name in ("code", "param")
            if is_identifier(details.get(name))
        ]
        # An exhausted account also answers 429, but waiting does not help there.
        out_of_credit = details.get("code") == "insufficient_quota"
        return LlmError(
            f"the LLM answered {status}" + (f": {' '.join(reasons)}" if reasons else ""),
            status=status,
            permanent=out_of_credit or not (status == 429 or status >= 500),
            retry_after_s=_to_seconds(response.headers.get("Retry-After")),
        )


def _token_count(data: dict[str, Any], name: str) -> int | None:
    usage = data.get("usage")
    count = usage.get(name) if isinstance(usage, dict) else None
    return count if isinstance(count, int) else None


def _to_seconds(header: str | None) -> float:
    """Zero if the header is missing or not a number; it may also be a date."""
    try:
        seconds = float(header or 0)
    except ValueError:
        return 0.0
    return seconds if seconds > 0 else 0.0
