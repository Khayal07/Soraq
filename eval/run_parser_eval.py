"""Measure the query parser on the labeled cases and write the report.

Run from the repo root: python -m eval.run_parser_eval [--parser fallback]
"""

import argparse
import asyncio
import logging
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

import httpx2

from app.config import REPO_ROOT, Settings
from app.services.fallback_parser import parse_with_rules
from app.services.llm_client import LlmClient, LlmError
from app.services.query_parser import TIMEOUT_S, create_llm_client, parse_with_llm
from eval.report import build_report
from eval.runs import Answer, Run
from eval.scoring import EvalCase, load_cases

RESULTS_DIR = REPO_ROOT / "eval" / "results"
NOTES_FILE = REPO_ROOT / "eval" / "notes.md"
REPORT_FILE = REPO_ROOT / "docs" / "parser-eval-02.md"

MAX_API_CALLS = 200  # per run, retries included
_RATE_LIMIT_WAITS_S = (15.0, 30.0, 60.0, 60.0, 60.0)

logger = logging.getLogger("parser_eval")


class CallLimitReachedError(Exception):
    pass


class CallCounter:
    """Counts every HTTP request and blocks the ones above the limit."""

    def __init__(self, limit: int = MAX_API_CALLS) -> None:
        self.limit = limit
        self.calls = 0
        self.refused = 0

    def attach(self, http: httpx2.AsyncClient) -> None:
        http.event_hooks = {"request": [self._before_request], "response": [self._after_response]}

    async def _before_request(self, _: httpx2.Request) -> None:
        if self.calls >= self.limit:
            raise CallLimitReachedError(f"safety cap reached after {self.limit} API calls")
        self.calls += 1

    async def _after_response(self, response: httpx2.Response) -> None:
        self.refused += response.status_code == 429


def evaluate_fallback(cases: Sequence[EvalCase]) -> Run:
    run = Run(parser="fallback", prompt_id=None, complete=True)
    for case in cases:
        started = time.perf_counter()
        filters = parse_with_rules(case.query)
        latency_ms = (time.perf_counter() - started) * 1000
        run.answers.append(Answer(query=case.query, got=filters, latency_ms=latency_ms))
    return run


async def evaluate_llm(
    cases: Sequence[EvalCase],
    client: LlmClient,
    counter: CallCounter,
    run: Run,
    *,
    delay_s: float = 0.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Run:
    """Ask for the answers that `run` doesn't have yet. Never uses the fallback parser."""
    run = run.model_copy(deep=True, update={"complete": False, "stopped": None})
    earlier_calls, earlier_refused = run.api_calls, run.refused_calls
    answered = {answer.query for answer in run.answers}
    missing = [case for case in cases if case.query not in answered]
    try:
        for number, case in enumerate(missing, start=1):
            if number > 1 and delay_s:
                await sleep(delay_s)
            run.answers.append(await _ask(client, case.query, sleep))
            logger.info("%d of %d: %s", number, len(missing), case.query)
        run.complete = True
    except (CallLimitReachedError, LlmError) as error:
        run.stopped = str(error)
    run.api_calls = earlier_calls + counter.calls
    run.refused_calls = earlier_refused + counter.refused
    return run


async def _ask(client: LlmClient, query: str, sleep: Callable[[float], Awaitable[None]]) -> Answer:
    """One answer. Raises LlmError if going on makes no sense: bad key, endless rate limit."""
    for wait in (*_RATE_LIMIT_WAITS_S, None):
        started = time.perf_counter()
        try:
            # The same time limit as in the API
            deadline = asyncio.get_running_loop().time() + TIMEOUT_S
            parsed = await parse_with_llm(client, query, deadline=deadline)
        except LlmError as error:
            rate_limited = error.status == 429
            if error.permanent or (rate_limited and wait is None):
                raise
            if rate_limited:
                logger.info("Rate limited, waiting %.0f s", wait)
                await sleep(wait)
                continue
            latency_ms = (time.perf_counter() - started) * 1000
            return Answer(query=query, got=None, error=str(error), latency_ms=latency_ms)
        return Answer(
            query=query,
            got=parsed.filters,
            latency_ms=parsed.latency_ms,
            input_tokens=parsed.input_tokens,
            output_tokens=parsed.output_tokens,
        )
    raise AssertionError("unreachable")


async def run_llm(cases: Sequence[EvalCase], settings: Settings, args: argparse.Namespace) -> Run:
    counter = CallCounter()
    async with httpx2.AsyncClient() as http:
        counter.attach(http)
        client = create_llm_client(settings, http)
        if client is None:
            raise SystemExit("Set LLM_API_KEY and LLM_MODEL first, see .env.example")
        run = Run(
            parser="llm",
            model=client.model,
            settings={
                "reasoning_effort": settings.llm_reasoning_effort,
                "temperature": settings.llm_temperature,
                "json_mode": settings.llm_json_mode,
            },
        )
        saved = RESULTS_DIR / run.file_name
        if args.resume and saved.exists():
            earlier = Run.load(saved)
            if earlier.settings != run.settings:
                raise SystemExit(f"{saved.name} was made with other settings, run without --resume")
            run = earlier
        return await evaluate_llm(cases, client, counter, run, delay_s=args.delay)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the query parser.")
    parser.add_argument("--parser", choices=("llm", "fallback"), default="llm")
    parser.add_argument("--model", help="use this model instead of LLM_MODEL")
    parser.add_argument(
        "--delay", type=float, default=0.0, metavar="SECONDS", help="pause between two queries"
    )
    parser.add_argument(
        "--env-file", type=Path, help="extra settings on top of .env, to try another provider"
    )
    parser.add_argument(
        "--resume", action="store_true", help="keep saved answers and ask only for missing ones"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles may default to cp1252
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    if args.env_file and not args.env_file.is_file():
        raise SystemExit(f"{args.env_file} does not exist")
    cases = load_cases()
    if args.parser == "fallback":
        run = evaluate_fallback(cases)
    else:
        env_files = [REPO_ROOT / ".env", *([args.env_file] if args.env_file else [])]
        settings = Settings(_env_file=env_files)
        if args.model:
            settings.llm_model = args.model
        run = asyncio.run(run_llm(cases, settings, args))
    run.save(RESULTS_DIR)

    runs = [Run.load(path) for path in RESULTS_DIR.glob("*.json")]
    runs.sort(key=lambda item: (item.parser != "fallback", item.date, item.name))
    notes = NOTES_FILE.read_text(encoding="utf-8") if NOTES_FILE.exists() else ""
    report = build_report(cases, runs, notes)
    REPORT_FILE.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    if not run.complete:
        logger.error("Stopped early: %s. Continue later with --resume.", run.stopped)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
