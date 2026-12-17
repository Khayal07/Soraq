import math
from collections.abc import Collection, Sequence

from app.services.filters import SearchFilters
from eval.runs import Answer, Run
from eval.scoring import SCORED_FIELDS, EvalCase, score

_METRICS = {
    "intent": "Intent",
    "categories": "Categories, exact set",
    "radius_m": "Radius, within ±20%",
    "open_now": "Open now",
    "name_query": "Name",
    "attributes": "Attributes (not scored)",
}
# Holdout cases are a test set: they never count in the other rows.
_DEV_SOURCES = ("seed", "generated")
_HOLDOUT = ("holdout",)
_SOURCES = (*_DEV_SOURCES, *_HOLDOUT)


def percentile(values: Sequence[float], percent: int) -> float | None:
    """Nearest-rank percentile."""
    if not values:
        return None
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


def build_report(cases: Sequence[EvalCase], runs: Sequence[Run], notes: str = "") -> str:
    counts = {source: sum(case.source == source for case in cases) for source in _SOURCES}
    lines = [
        "# Query parser evaluation",
        "",
        f"{len(cases)} labeled queries: {counts['seed']} seed, {counts['generated']} generated, "
        f"{counts['holdout']} holdout (`eval/parser_cases.jsonl`).",
        "An exact match needs the right intent, categories, radius, open now and name.",
        "A query without a valid answer counts as wrong in every field.",
        "Attribute precision is the share of returned attributes that the label has: it counts",
        "attributes that were not asked for.",
        "",
        "The holdout cases were written by a real user and are a test set: the prompt, examples,",
        "rules and code are never changed to make one pass. They count only in their own row and",
        "their own lists of failed cases. Every other quality row covers the seed and generated",
        "cases. A run without answers for the holdout cases shows `-` there.",
        "",
        *([notes.strip(), ""] if notes.strip() else []),
        "## Results",
        "",
        *_results_table(cases, runs),
    ]
    for run in runs:
        lines += ["", f"## Failed cases: {run.name}", "", *_failed_cases(cases, run, _DEV_SOURCES)]
    for run in runs:
        if _answered(cases, run, _HOLDOUT):
            failed = _failed_cases(cases, run, _HOLDOUT)
            lines += ["", f"## Failed holdout cases: {run.name}", "", *failed]
    return "\n".join(lines) + "\n"


def _results_table(cases: Sequence[EvalCase], runs: Sequence[Run]) -> list[str]:
    def row(label: str, values: Sequence[str]) -> str:
        return f"| {label} | " + " | ".join(values) + " |"

    def accuracy(field: str, sources: Collection[str] = _DEV_SOURCES) -> list[str]:
        values = []
        for run in runs:
            answers = {answer.query: answer for answer in run.answers}
            # An unfinished run is measured on the cases it got to.
            scores = [
                score(case.expected, answers[case.query].got)[field]
                for case in _answered(cases, run, sources)
            ]
            right = sum(scores)
            values.append(f"{right / len(scores):.0%} ({right}/{len(scores)})" if scores else "-")
        return values

    def attribute_precision() -> list[str]:
        values = []
        for run in runs:
            answers = {answer.query: answer.got for answer in run.answers}
            right = returned = 0
            for case in _answered(cases, run, _DEV_SOURCES):
                got = answers[case.query]
                if got is not None:
                    returned += len(got.attributes)
                    right += len(set(got.attributes) & set(case.expected.attributes))
            values.append(f"{right / returned:.0%} ({right}/{returned})" if returned else "-")
        return values

    def milliseconds(percent: int) -> list[str]:
        values = [
            percentile([item.latency_ms for item in run.answers if item.got is not None], percent)
            for run in runs
        ]
        return ["-" if value is None else _format_ms(value) for value in values]

    return [
        row("", [run.name for run in runs]).replace("|  |", "| |", 1),
        "|---|" + "---:|" * len(runs),
        row("**Exact match, seed + generated**", accuracy("exact")),
        row("Exact match, seed cases", accuracy("exact", ["seed"])),
        row("Exact match, generated cases", accuracy("exact", ["generated"])),
        row("**Exact match, holdout cases**", accuracy("exact", _HOLDOUT)),
        *(row(label, accuracy(field)) for field, label in _METRICS.items()),
        row("Attribute precision (not scored)", attribute_precision()),
        row("Latency p50, valid answers only", milliseconds(50)),
        row("Latency p95, valid answers only", milliseconds(95)),
        row("Tokens, input / output", [_tokens(run) for run in runs]),
        row("API calls (refused with 429)", [_calls(run) for run in runs]),
        row("Cases run", [_progress(cases, run) for run in runs]),
        row("Without a valid answer", [_unanswered(run) for run in runs]),
        row("Date", [run.date for run in runs]),
        row("Settings", [_settings(run) for run in runs]),
    ]


def _format_ms(value: float) -> str:
    return f"{value:.0f} ms" if value >= 1 else "< 1 ms"


def _tokens(run: Run) -> str:
    if run.model is None:
        return "-"
    total_in = sum(answer.input_tokens for answer in run.answers)
    return f"{total_in} / {sum(answer.output_tokens for answer in run.answers)}"


def _calls(run: Run) -> str:
    return "-" if run.model is None else f"{run.api_calls} ({run.refused_calls})"


def _progress(cases: Sequence[EvalCase], run: Run) -> str:
    if run.complete:
        return str(len(run.answers))
    return f"unfinished, {len(run.answers)} of {len(cases)} cases ({_escape(run.stopped or '')})"


def _unanswered(run: Run) -> str:
    return str(sum(answer.got is None for answer in run.answers))


def _settings(run: Run) -> str:
    used = [f"{name}={value}" for name, value in run.settings.items() if value is not None]
    return ", ".join(used) or "-"


def _answered(cases: Sequence[EvalCase], run: Run, sources: Collection[str]) -> list[EvalCase]:
    answered = {answer.query for answer in run.answers}
    return [case for case in cases if case.query in answered and case.source in sources]


def _failed_cases(cases: Sequence[EvalCase], run: Run, sources: Collection[str]) -> list[str]:
    answers = {answer.query: answer for answer in run.answers}
    rows = [
        _failed_row(case, answers[case.query])
        for case in _answered(cases, run, sources)
        if not score(case.expected, answers[case.query].got)["exact"]
    ]
    if not rows:
        return ["None."]
    return ["| Query | Expected | Got | Note |", "|---|---|---|---|", *rows]


def _failed_row(case: EvalCase, answer: Answer) -> str:
    scores = score(case.expected, answer.got)
    wrong = [field for field in SCORED_FIELDS if not scores[field]]
    if answer.got is None:
        expected, got = _describe(case.expected, SCORED_FIELDS), f"no answer: {answer.error}"
    else:
        expected, got = _describe(case.expected, wrong), _describe(answer.got, wrong)
    cells = (case.query, expected, got, f"{case.note} ({case.source})")
    return "| " + " | ".join(_escape(cell) for cell in cells) + " |"


def _describe(filters: SearchFilters, fields: Sequence[str]) -> str:
    values = filters.model_dump(mode="json")
    return ", ".join(
        f"{field}: {', '.join(values[field]) or 'none'}"
        if isinstance(values[field], list)
        else f"{field}: {values[field]}"
        for field in fields
    )


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
