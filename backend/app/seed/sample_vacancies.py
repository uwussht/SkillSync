# -*- coding: utf-8 -*-
"""The sample vacancies - read from the one file both sides share.

The adverts live in `data/demo/vacancies.sample.json`, which the AI pipelines read
too: there they are joined into raw_text and the skills are extracted from them,
here the stored `skills` labels are used directly, so the database holds exactly
what a person said each advert asks for and every quote is guaranteed to stand
word for word in the source text (the code still re-verifies it).

25 adverts, including duplicates and irrelevant postings on purpose. The
duplicates are *detected*, by the same rules the AI side uses, not declared.

Dates are stored as `days_ago`, so the sample never goes stale, and resolved
against one reference date shared with the AI layer - otherwise the same advert
would be a different age on the two screens and every score that reads an age
would differ by a little. To move the demo's "as of" date, change SAMPLE_TODAY in
`app/ai/demo.py`; to seed against the real clock instead, pass `today` to
`load_vacancies`.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[3] / "data" / "demo"
SOURCE = DEMO_DIR / "vacancies.sample.json"
# One file per specialty the college teaches, beside the deployment's own. Each
# advert keeps the specialty it was collected for, so one programme's demand is
# never counted towards another's: a web developer's SQL is not evidence for an
# automation syllabus.
EXTRA_SOURCES = sorted(DEMO_DIR.glob("vacancies.*.json"))

# The database and the screens spell levels Beginner / Middle / Senior; the AI
# layer's enum spells them lowercase, and the shared file uses that. This is the
# one place that translates, as Route.api_value is for the route names.
_LEVELS = {"beginner": "Beginner", "middle": "Middle", "senior": "Senior"}


def _level(value: str | None) -> str | None:
    return _LEVELS.get((value or "").lower()) if value else None


def load_vacancies(*, today: dt.date | None = None) -> list[dict]:
    """The adverts in the shape `app/seed/loader.py` stores."""
    from app.ai.demo import SAMPLE_TODAY

    reference = today or SAMPLE_TODAY
    rows: list[dict] = []
    seen: set[str] = set()
    for source in [SOURCE, *EXTRA_SOURCES]:
        if source.name in seen:
            continue
        seen.add(source.name)
        payload = json.loads(source.read_text(encoding="utf-8"))
        rows.extend(_rows(payload, reference))
    return rows


def _rows(payload: dict, reference: dt.date) -> list[dict]:
    # The catalog code, not the display name: "Industrial Automation" is what the
    # file calls the specialty for a reader, `industrial_automation` is what the
    # Specialty row is keyed by and what the scoping compares.
    specialty = payload.get("specialty_code", "")
    rows: list[dict] = []
    for row in payload["vacancies"]:
        rows.append({
            "specialty_code": row.get("specialty_code", specialty),
            "external_id": row["id"],
            "title": row["title"],
            "employer": row["employer"],
            "region": row.get("region"),
            "days_ago": row["days_ago"],
            "date_posted": reference - dt.timedelta(days=row["days_ago"]),
            "experience": row.get("experience"),
            "required_level": _level(row.get("required_level")),
            "tools": row.get("tools", []),
            "certificates": row.get("certificates", []),
            "source_url": row.get("source_url"),
            "language": row.get("language", "ru"),
            "relevant": row.get("relevant", True),
            "relevance_reason": row.get("relevance_reason"),
            "lines": row["lines"],
            "skills": [(key, _level(level), index) for key, level, index in row["skills"]],
        })
    return rows


VACANCIES: list[dict] = load_vacancies()
