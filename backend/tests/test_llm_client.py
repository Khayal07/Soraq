import asyncio
from typing import Any

import httpx2
import pytest

from app.services.llm_client import Completion, LlmError
from tests.fake_llm import KEY, FakeLlm, Reply, answer

SCHEMA = {"type": "object"}


def complete(fake: FakeLlm, timeout_s: float = 10) -> Completion:
    async def run() -> Completion:
        deadline = asyncio.get_running_loop().time() + timeout_s
        return await fake.client.complete("SYSTEM", "USER", SCHEMA, deadline=deadline)

    return asyncio.run(run())


def error(status: int, headers: dict[str, str] | None = None, **details: Any) -> httpx2.Response:  # noqa: ANN401
    return httpx2.Response(status, headers=headers, json={"error": {"message": "no"} | details})


def test_returns_text_and_token_counts() -> None:
    completion = complete(FakeLlm(answer("hello")))

    assert (completion.text, completion.input_tokens, completion.output_tokens) == (
        "hello",
        400,
        40,
    )


def test_latency_covers_only_the_successful_request() -> None:
    fake = FakeLlm(error(429), 0.1)

    assert 90 <= complete(fake).latency_ms < 1000


def test_slow_answer_times_out() -> None:
    with pytest.raises(LlmError, match="timed out") as caught:
        complete(FakeLlm(5), timeout_s=0.05)
    assert not caught.value.permanent


def test_missing_token_counts_are_not_an_error() -> None:
    reply = httpx2.Response(200, json={"choices": [{"message": {"content": "hello"}}]})

    completion = complete(FakeLlm(reply))

    assert (completion.input_tokens, completion.output_tokens) == (None, None)


def test_request() -> None:
    fake = FakeLlm(answer())
    complete(fake)

    request = fake.requests[0]
    assert str(request.url) == "https://llm.test/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert fake.body() == {
        "model": "test-model",
        "messages": [
            {"role": "system", "content": "SYSTEM"},
            {"role": "user", "content": "USER"},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA},
        },
        "reasoning_effort": "none",
        "temperature": 0.0,
    }


def test_json_mode_and_unset_options() -> None:
    fake = FakeLlm(answer(), json_mode="object", reasoning_effort=None, temperature=None)
    complete(fake)

    assert fake.body()["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in fake.body()
    assert "temperature" not in fake.body()


@pytest.mark.parametrize(
    "failure",
    [
        error(429),
        error(500),
        error(503),
        httpx2.ConnectError("down"),
        httpx2.ReadError("cut"),
        httpx2.DecodingError("broken compression"),
        httpx2.Response(502, text="<html>bad gateway</html>"),
        httpx2.Response(200, text="not json"),
        httpx2.Response(200, json=["not", "an", "object"]),
        httpx2.Response(200, json={"error": {"code": 502, "message": "provider down"}}),
        httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "part"},
                        "finish_reason": "error",
                        "error": {"code": 502, "message": "cut"},
                    }
                ]
            },
        ),
    ],
)
def test_temporary_failures_are_retried_after_a_wait(failure: Reply) -> None:
    fake = FakeLlm(failure, answer("hello"))

    assert complete(fake).text == "hello"
    assert fake.waits == [0.5]


def test_gives_up_after_two_retries() -> None:
    fake = FakeLlm(error(429), error(429), error(429), answer())

    with pytest.raises(LlmError, match="429"):
        complete(fake)
    assert len(fake.requests) == 3
    assert fake.waits == [0.5, 1.5]


def test_retry_after_is_respected() -> None:
    fake = FakeLlm(error(429, {"Retry-After": "3"}), answer())
    complete(fake)

    assert fake.waits == [3]


@pytest.mark.parametrize("value", ["Wed, 21 Oct 2026 07:28:00 GMT", "-5", "nan", ""])
def test_unusable_retry_after_falls_back_to_the_default_wait(value: str) -> None:
    fake = FakeLlm(error(429, {"Retry-After": value}), answer())
    complete(fake)

    assert fake.waits == [0.5]


def test_gives_up_at_once_when_the_wait_would_not_fit() -> None:
    fake = FakeLlm(error(429, {"Retry-After": "30"}), answer())

    with pytest.raises(LlmError, match="429"):
        complete(fake, timeout_s=10)
    assert fake.waits == []


@pytest.mark.parametrize(
    "failure",
    [error(400), error(401), error(403), error(404), error(429, code="insufficient_quota")],
)
def test_permanent_failures_are_not_retried(failure: httpx2.Response) -> None:
    fake = FakeLlm(failure, answer())

    with pytest.raises(LlmError) as caught:
        complete(fake)
    assert caught.value.permanent
    assert len(fake.requests) == 1


def test_error_text_never_contains_the_key() -> None:
    with pytest.raises(LlmError) as caught:
        complete(FakeLlm(error(401, message=f"Incorrect API key provided: {KEY}")))

    assert KEY not in str(caught.value)


@pytest.mark.parametrize("message", [{"content": None}, {}, {"content": ["parts"]}])
def test_answer_without_text_is_empty(message: dict[str, Any]) -> None:
    fake = FakeLlm(httpx2.Response(200, json={"choices": [{"message": message}]}))

    assert complete(fake).text == ""
