import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.services.categories import Category, normalize
from app.services.filters import SearchFilters
from app.services.query_parser import SYSTEM_PROMPT
from eval.report import build_report, percentile
from eval.run_parser_eval import MAX_API_CALLS, CallCounter, evaluate_fallback, evaluate_llm
from eval.runs import Run
from eval.scoring import EvalCase, load_cases, score
from tests.fake_llm import FakeLlm, Reply, answer

CASES = load_cases()
DEV_CASES = [item for item in CASES if item.source != "holdout"]
# Words that only the holdout queries use (normalized). The prompt and the dev cases must not
# teach the parser the test set.
HOLDOUT_ONLY_WORDS = re.compile(
    r"\b(?:domino|sahmat|napoleon|napaleon|semimi|aesthetic|aestetic|sevgili|ders|qrup|neferik)"
)


def filters(**changes: Any) -> SearchFilters:  # noqa: ANN401
    return EvalCase.model_validate({"query": "x", "source": "seed", "expected": changes}).expected


def case(query: str, source: str = "seed", **expected: Any) -> EvalCase:  # noqa: ANN401
    return EvalCase.model_validate({"query": query, "source": source, "expected": expected})


# --- cases ---


def test_cases_cover_what_they_should() -> None:
    assert sum(item.source == "seed" for item in CASES) == 21
    assert sum(item.source == "holdout" for item in CASES) == 10
    # Free models allow about 50 answers a day: run them over two days with --resume.
    assert 40 <= len(DEV_CASES) <= 80
    assert len({normalize(item.query) for item in CASES}) == len(CASES)
    assert {category for item in CASES for category in item.expected.categories} == set(Category)
    assert sum(item.expected.intent == "unsupported" for item in CASES) >= 5


def test_prompt_examples_are_not_eval_cases() -> None:
    lines = [line for line in SYSTEM_PROMPT.split("# Examples")[1].splitlines() if line]
    examples = {normalize(line) for line in lines if not line.startswith("{")}

    assert len(examples) >= 5
    assert examples.isdisjoint(normalize(item.query) for item in CASES)


def test_prompt_and_dev_cases_avoid_holdout_words() -> None:
    assert HOLDOUT_ONLY_WORDS.search(normalize(SYSTEM_PROMPT)) is None
    leaks = [item.query for item in DEV_CASES if HOLDOUT_ONLY_WORDS.search(normalize(item.query))]
    assert leaks == []
    holdout = [normalize(item.query) for item in CASES if item.source == "holdout"]
    assert sum(HOLDOUT_ONLY_WORDS.search(query) is not None for query in holdout) >= 5


def test_prompt_example_answers_are_valid() -> None:
    answers = [line for line in SYSTEM_PROMPT.splitlines() if line.startswith("{")]

    for line in answers:
        assert json.loads(line) == SearchFilters.model_validate_json(line).model_dump(mode="json")


# --- scoring ---


def test_perfect_answer() -> None:
    expected = filters(categories=["cafe"], radius_m=500, open_now=True, name_query="Lavazza")

    assert all(score(expected, expected).values())


@pytest.mark.parametrize(
    ("field", "expected", "got", "is_match"),
    [
        ("categories", ["cafe", "bar"], ["bar", "cafe"], True),
        ("categories", ["cafe"], ["cafe", "bar"], False),
        ("radius_m", 1000, 1200, True),
        ("radius_m", 1000, 800, True),
        ("radius_m", 1000, 1201, False),
        ("radius_m", 1000, None, False),
        ("radius_m", None, 1000, False),
        ("name_query", "Şah Plov", "sah plov", True),
        ("name_query", "Lavazza", None, False),
        ("open_now", True, False, False),
    ],
)
def test_field_scores(field: str, expected: Any, got: Any, is_match: bool) -> None:  # noqa: ANN401
    result = score(filters(**{field: expected}), filters(**{field: got}))

    assert result[field] is is_match
    assert result["exact"] is is_match


def test_attributes_do_not_affect_the_exact_match() -> None:
    result = score(filters(attributes=["quiet"]), filters(attributes=["wifi"]))

    assert (result["attributes"], result["exact"]) == (False, True)


def test_no_answer_scores_nothing() -> None:
    assert not any(score(filters(), None).values())


def test_percentile() -> None:
    values = [float(number) for number in range(1, 101)]

    assert (percentile(values, 50), percentile(values, 95)) == (50, 95)
    assert percentile([7.0], 95) == 7
    assert percentile([], 50) is None


# --- running ---


def run_llm(
    cases: list[EvalCase], *replies: Reply, resume: Run | None = None, limit: int = 200
) -> tuple[Run, FakeLlm, list[float]]:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    async def run() -> tuple[Run, FakeLlm]:
        fake = FakeLlm(*replies)
        counter = CallCounter(limit)
        counter.attach(fake.http)
        started = resume or Run(parser="llm", model="test-model")
        return await evaluate_llm(cases, fake.client, counter, started, sleep=sleep), fake

    result, fake = asyncio.run(run())
    return result, fake, waits


def rate_limited() -> httpx2.Response:
    return httpx2.Response(429, json={"error": {"message": "busy"}})


def test_fallback_run_answers_every_case() -> None:
    run = evaluate_fallback(CASES)

    assert run.complete
    assert len(run.answers) == len(CASES)
    assert all(item.got is not None for item in run.answers)


def test_llm_run_records_answers() -> None:
    run, _, _ = run_llm([case("a"), case("b")], answer(), answer(categories=["bar"]))

    assert run.complete
    assert [item.query for item in run.answers] == ["a", "b"]
    assert run.answers[1].got is not None
    assert run.answers[1].got.categories == ("bar",)
    assert (run.answers[0].input_tokens, run.answers[0].output_tokens) == (400, 40)
    assert run.api_calls == 2


def test_invalid_answers_count_as_a_failed_case_not_as_a_fallback() -> None:
    run, _, _ = run_llm([case("yaxında çayxana")], answer("bad"), answer("bad"))

    assert run.complete
    assert run.answers[0].got is None
    assert "no valid answer" in (run.answers[0].error or "")


def test_rate_limit_is_waited_out() -> None:
    run, _, waits = run_llm([case("a")], *[rate_limited() for _ in range(3)], answer())

    assert run.complete
    assert run.answers[0].got is not None
    assert (run.api_calls, run.refused_calls) == (4, 3)
    assert len(waits) == 1


def test_run_stops_when_the_rate_limit_does_not_end() -> None:
    run, _, _ = run_llm([case("a"), case("b")], answer(), *[rate_limited() for _ in range(100)])

    assert not run.complete
    assert [item.query for item in run.answers] == ["a"]
    assert "429" in (run.stopped or "")


def test_run_stops_on_a_permanent_error() -> None:
    denied = httpx2.Response(401, json={"error": {"message": "bad key"}})
    run, fake, _ = run_llm([case("a"), case("b")], denied, answer())

    assert not run.complete
    assert "401" in (run.stopped or "")
    assert len(fake.requests) == 1


def test_safety_cap_counts_every_request() -> None:
    assert MAX_API_CALLS == 200
    cases = [case(str(number)) for number in range(5)]
    replies = [answer("bad"), answer(), answer(), answer(), answer(), answer()]
    run, fake, _ = run_llm(cases, *replies, limit=3)

    assert len(fake.requests) == 3
    assert run.api_calls == 3
    assert [item.query for item in run.answers] == ["0", "1"]
    assert not run.complete
    assert "3 API calls" in (run.stopped or "")


def test_resume_asks_only_for_missing_answers() -> None:
    cases = [case("a"), case("b")]
    first, _, _ = run_llm(cases, answer(), limit=1)
    second, fake, _ = run_llm(cases, answer(), resume=first)

    assert second.complete
    assert second.stopped is None
    assert len(fake.requests) == 1
    assert [item.query for item in second.answers] == ["a", "b"]


def test_run_survives_saving_and_loading(tmp_path: Path) -> None:
    run, _, _ = run_llm([case("a")], answer(name_query="Şah"))
    run.save(tmp_path)

    assert Run.load(tmp_path / run.file_name) == run


# --- report ---


def test_report_shows_both_parsers_and_the_failed_cases() -> None:
    cases = [case("yaxında çayxana", categories=["chayxana"]), case("salam", intent="unsupported")]
    fallback = evaluate_fallback(cases)
    llm, _, _ = run_llm(cases, answer(), answer(intent="unsupported"))
    report = build_report(cases, [fallback, llm])

    assert "| | fallback | test-model |" in report
    assert "| **Exact match, seed + generated** | 50% (1/2) | 100% (2/2) |" in report
    assert "| Intent | 50% (1/2) | 100% (2/2) |" in report
    assert "| Tokens, input / output | - | 800 / 80 |" in report
    failed = report.split("## Failed cases: fallback")[1].split("## Failed cases: test-model")
    assert "salam" in failed[0]
    assert "None" in failed[1]


def test_holdout_cases_are_reported_on_their_own() -> None:
    cases = [
        case("yaxında çayxana", categories=["chayxana"]),
        case("salam", "holdout", intent="unsupported"),
        case("yaxında bar", "holdout", categories=["bar"]),
    ]
    fallback = evaluate_fallback(cases)
    earlier, _, _ = run_llm(cases[:1], answer(categories=["chayxana"]))
    report = build_report(cases, [fallback, earlier])

    assert "1 seed, 0 generated, 2 holdout" in report
    assert "| **Exact match, seed + generated** | 100% (1/1) | 100% (1/1) |" in report
    assert "| **Exact match, holdout cases** | 50% (1/2) | - |" in report
    assert "| Intent | 100% (1/1) | 100% (1/1) |" in report
    dev_failed = report.split("## Failed cases: fallback")[1].split("## Failed cases: test")[0]
    assert "None." in dev_failed
    holdout_failed = report.split("## Failed holdout cases: fallback")[1]
    assert "| salam | intent: unsupported | intent: search |" in holdout_failed
    assert "## Failed holdout cases: test-model" not in report


def test_attribute_precision_counts_attributes_that_were_not_asked_for() -> None:
    cases = [
        case("sakit kafe", categories=["cafe"], attributes=["quiet"]),
        case("wifi", attributes=["wifi"]),
        case("bar"),
        case("tort", "holdout"),
    ]
    run, _, _ = run_llm(
        cases,
        answer(categories=["cafe"], attributes=["quiet", "cheap"]),  # one of two asked for
        answer(attributes=["wifi"]),
        answer(attributes=["late_night"]),  # nothing asked for
        answer(attributes=["desserts"]),  # holdout: not counted
    )
    report = build_report(cases, [evaluate_fallback(cases), run])

    assert "| Attribute precision (not scored) | - | 50% (2/4) |" in report


def test_report_marks_unfinished_runs() -> None:
    cases = [case("a"), case("b")]
    run, _, _ = run_llm(cases, answer(), limit=1)
    report = build_report(cases, [run])

    assert "unfinished" in report
    assert "1 of 2 cases" in report


def test_report_shows_how_many_queries_got_no_valid_answer() -> None:
    cases = [case("a"), case("b")]
    run, _, _ = run_llm(cases, answer(), answer("bad"), answer("bad"))
    report = build_report(cases, [evaluate_fallback(cases), run])

    assert "| Cases run | 2 | 2 |" in report
    assert "| Without a valid answer | 0 | 1 |" in report
    assert "| Latency p50, valid answers only |" in report
