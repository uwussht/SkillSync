# -*- coding: utf-8 -*-
"""The sample company requests - read from the one file both sides share.

They live in `data/demo/company_requests.sample.json`, which the AI pipelines read
too. Each answers "Will you need this skill in 2-3 years?"; only "yes" feeds the
future-need signal of the stability score, and one request answers "no" on purpose,
about a company's own internal reporting, so the company_training route has
something to show.

Dates are stored as `months_ago` and resolved against the same reference date as the
vacancies, so a request is the same age on both screens.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[3] / "data" / "demo"
          / "company_requests.sample.json")


def _months_before(reference: dt.date, months: int) -> dt.date:
    month, year = reference.month - months, reference.year
    while month <= 0:
        month += 12
        year -= 1
    return dt.date(year, month, min(reference.day, 28))


def load_requests(*, today: dt.date | None = None) -> list[dict]:
    """The requests in the shape `app/seed/loader.py` stores."""
    from app.ai.demo import SAMPLE_TODAY

    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    reference = today or SAMPLE_TODAY
    return [
        {
            "company": row["company"],
            "position": row.get("contact"),
            "region": row.get("region"),
            "months_ago": row["months_ago"],
            "date": _months_before(reference, row["months_ago"]),
            "future_need": row["future_need"],
            "language": row.get("language", "ru"),
            "lines": row["lines"],
        }
        for row in payload["requests"]
    ]


SAMPLE_REQUESTS: list[dict] = load_requests()
