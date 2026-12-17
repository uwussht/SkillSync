"""Duplicate detection for vacancies - the database side of one set of rules.

Duplicates are kept in the database and shown as 'excluded', never deleted:
the methodist must be able to see what was dropped and why.

Which adverts are the same advert is decided by `app/ai/normalize/dedupe.py`, the
same function the CLI and the AI pipelines use, so an advert excluded on one
screen is excluded on the other. This module turns database rows into the plain
`Posting` that function takes, walks the stored pool, and words the reason for
the methodist.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.normalize.dedupe import (
    BODY_SIMILARITY,
    TITLE_SIMILARITY,
    DuplicateMatch,
    Posting,
    duplicate_match,
)

from ..models import Vacancy

__all__ = ["BODY_SIMILARITY", "TITLE_SIMILARITY", "duplicate_reason", "mark_duplicates"]

# What the methodist reads. The rules are shared; the wording is this screen's.
REASONS = {
    "same_external_id": "same source id ({external_id})",
    "same_url": "same source URL",
    "same_title": "same employer and near-identical posting ({pct}% text match) as #{id}",
    "near_identical_body":
        "same employer and near-identical posting ({pct}% text match) as #{id}",
}


def _posting(v: Vacancy) -> Posting:
    return Posting(
        employer=v.employer or "",
        title=v.title or "",
        body=v.raw_text or "",
        external_id=v.external_id,
        source_url=v.source_url,
    )


def _word(match: DuplicateMatch, new: Vacancy, other: Vacancy) -> str:
    return REASONS[match.code].format(
        external_id=new.external_id, pct=match.match_pct, id=other.id
    )


def duplicate_reason(new: Vacancy, other: Vacancy) -> str | None:
    """Why `new` is a duplicate of `other`, or None."""
    match = duplicate_match(_posting(new), _posting(other))
    return _word(match, new, other) if match else None


def mark_duplicates(db: Session, vacancies: list[Vacancy]) -> int:
    """Flag duplicates among `vacancies` plus everything already stored.

    The lowest-id vacancy of a group stays the original; the rest get
    duplicate_of_id and a human-readable reason. Nothing is deleted.
    """
    candidate_ids = {v.id for v in vacancies if v.id is not None}
    pool: list[Vacancy] = [
        v for v in db.query(Vacancy).order_by(Vacancy.id).all()
        if v.id not in candidate_ids and v.duplicate_of_id is None
    ]

    found = 0
    for v in sorted(vacancies, key=lambda x: (x.id or 0)):
        if v.duplicate_of_id is not None:
            continue
        for other in pool:
            if other.id == v.id:
                continue
            reason = duplicate_reason(v, other)
            if reason:
                v.duplicate_of_id = other.id
                v.duplicate_reason = reason
                found += 1
                break
        else:
            pool.append(v)
    return found
