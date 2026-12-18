"""Data report about the hookah facts. Nothing in it is edited by hand, so it can be rebuilt."""

from collections import Counter
from collections.abc import Sequence
from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Place, PlaceFact
from app.services.categories import Category
from app.services.enrichment_files import MatchRow
from app.services.enrichment_matching import MatchStatus
from app.services.filters import Attribute
from app.services.osm_import import escape_cell


def build_enrichment_report(session: Session, matches: Sequence[MatchRow], notes: str) -> str:
    waiting = _waiting_for_review(matches)
    lines = [
        "# Hookah enrichment report: Baku",
        "",
        "Which places offer hookah, from web pages found by hand. Rebuild it after a review:",
        "`python -m scripts.import_enrichment --report ../docs/data-report-04.md`.",
        "",
        "- Places: © OpenStreetMap contributors, ODbL",
        "- Facts: each one links to its source; no text is copied from there",
        "",
        "## Matches",
        "",
        "Venues found on the web, matched to OSM places by name and street.",
        "",
        "| Status | Venues |",
        "|---|---:|",
        *(
            f"| {status} | {len({row.venue_name for row in matches if row.status == status})} |"
            for status in MatchStatus
        ),
        "",
        f"Waiting for review: {len({row.venue_name for row in waiting})} venues, "
        f"{len(waiting)} candidate places.",
        "",
        *_hookah_places(session),
        "",
        *_stored_facts(session),
        "",
        *_review_table(waiting),
        "",
        "## Venues without a match",
        "",
        "Not in OSM under a similar name, or closed.",
        "",
        *(
            f"- {row.venue_name}: {row.reason}"
            for row in matches
            if row.status == MatchStatus.NO_MATCH
        ),
    ]
    if notes:
        lines += ["", notes.strip()]
    return "\n".join(lines) + "\n"


def _waiting_for_review(matches: Sequence[MatchRow]) -> list[MatchRow]:
    """Ambiguous rows without a review. An accepted candidate settles the whole venue."""
    settled = {row.venue_name for row in matches if row.review == "accept"}
    return [
        row
        for row in matches
        if row.status == MatchStatus.AMBIGUOUS and not row.review and row.venue_name not in settled
    ]


def _hookah_places(session: Session) -> list[str]:
    facts = select(PlaceFact.place_id, PlaceFact.value).where(
        PlaceFact.attribute == Attribute.HOOKAH.value
    )
    known = {place_id: value for place_id, value in session.execute(facts)}
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    for place_id, category in session.execute(select(Place.id, Place.category)):
        is_lounge = category == Category.HOOKAH_LOUNGE.value
        before[category] += is_lounge
        after[category] += known.get(place_id, is_lounge)
    shown = sorted(
        (category for category in Category if before[category] or after[category]),
        key=lambda category: -after[category],
    )
    return [
        "## Places known to offer hookah",
        "",
        "Before: the hookah lounges in OSM. After: these, and every place with a stored fact.",
        "",
        "| Category | Before | After |",
        "|---|---:|---:|",
        *(f"| {category} | {before[category]} | {after[category]} |" for category in shown),
        f"| **All** | {before.total()} | {after.total()} |",
    ]


def _stored_facts(session: Session) -> list[str]:
    query = (
        select(Place, PlaceFact)
        .join(PlaceFact, PlaceFact.place_id == Place.id)
        .where(PlaceFact.attribute == Attribute.HOOKAH.value)
        .order_by(PlaceFact.value.desc(), Place.name, Place.id)
    )
    return [
        "## Stored facts",
        "",
        "| Place | Category | Hookah | Confidence | Method | Source |",
        "|---|---|---|---|---|---|",
        *(
            f"| {_place_link(place.osm_type, place.osm_id, place.name)} | {place.category} "
            f"| {'yes' if fact.value else 'no'} | {fact.confidence} | {fact.method} "
            f"| [{escape_cell(fact.source_type or 'link')}]({fact.source_url}) |"
            for place, fact in session.execute(query)
        ),
    ]


def _review_table(waiting: Sequence[MatchRow]) -> list[str]:
    lines = [
        "## Waiting for review",
        "",
        "Write `accept` or `reject` in the `review` column of",
        "`data/enrichment/hookah_matches.csv`, then run the import again. Until then these places",
        "are not used.",
        "",
        "| Venue | Candidate | Category | Score | Why it is not clear |",
        "|---|---|---|---:|---|",
    ]
    for venue_name, rows in groupby(waiting, key=lambda row: row.venue_name):
        for number, row in enumerate(rows):
            venue = escape_cell(venue_name) if number == 0 else ""
            link = _place_link(row.osm_type, row.osm_id, row.osm_name)
            lines.append(
                f"| {venue} | {link} | {row.category} | {row.score:.2f} "
                f"| {escape_cell(row.reason)} |"
            )
    return lines


def _place_link(osm_type: str | None, osm_id: int | None, name: str | None) -> str:
    return f"[{escape_cell(name or '-')}](https://www.openstreetmap.org/{osm_type}/{osm_id})"
