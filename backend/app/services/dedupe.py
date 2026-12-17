"""Duplicate detection for vacancies.

Duplicates are kept in the database and shown as 'excluded', never deleted:
the methodist must be able to see what was dropped and why.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import Vacancy
from .text import employer_key, normalize, tokens

TITLE_SIMILARITY = 0.8
BODY_SIMILARITY = 0.85


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def duplicate_reason(new: Vacancy, other: Vacancy) -> str | None:
    """Why `new` is a duplicate of `other`, or None."""
    if new.external_id and new.external_id == other.external_id:
        return f"same source id ({new.external_id})"
    if new.source_url and new.source_url == other.source_url:
        return "same source URL"

    same_employer = employer_key(new.employer) == employer_key(other.employer)
    if not same_employer:
        return None

    t_sim = _jaccard(tokens(new.title), tokens(other.title))
    if normalize(new.title) == normalize(other.title):
        t_sim = 1.0
    if t_sim < TITLE_SIMILARITY:
        return None

    b_sim = _jaccard(tokens(new.raw_text), tokens(other.raw_text))
    if b_sim >= BODY_SIMILARITY or (t_sim >= 0.99 and b_sim >= 0.5):
        pct = int(round(max(b_sim, t_sim) * 100))
        return f"same employer and near-identical posting ({pct}% text match) as #{other.id}"
    return None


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
