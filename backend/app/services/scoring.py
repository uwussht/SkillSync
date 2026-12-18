# -*- coding: utf-8 -*-
"""Scores for the API — computed by `app.ai.scoring`, never here.

Every number in SkillSync is computed in code, never returned by the LLM. That code
is `app/ai/scoring.py`: it is pure, it takes `today` as an argument, and it is covered
by the AI layer's tests. This module only:

  * selects the rows that may be counted (relevant, non-duplicate),
  * translates them with `_bridge`,
  * and reshapes the result into the dict shape the routers and the UI already use.

The weights and thresholds below are re-exported from `app.ai.scoring` so that nothing
can drift: there is one definition of "40 points at 5 employers" in the codebase.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field

from sqlalchemy.orm import Session

from app.ai import scoring as ai_scoring
from app.ai.schemas import Coverage, GapStatus

from ..models import (
    MentorReview,
    Skill,
    SkillGap,
    Syllabus,
    TestTask,
    Vacancy,
)
from ._bridge import COVERAGE_FROM_DB, as_mentor_review, as_skill_gap, as_vacancy
from .text import employer_key

# ---- weights (spec) — single source: app/ai/scoring.py -------------------- #
W_EMPLOYERS = int(ai_scoring.EMPLOYERS_MAX)
W_RECENCY = int(ai_scoring.RECENCY_MAX)
W_MENTOR = int(ai_scoring.MENTOR_MAX)
W_EVIDENCE = int(ai_scoring.DIRECT_EVIDENCE_MAX)
EMPLOYERS_FOR_FULL = ai_scoring.EMPLOYERS_FULL_AT
RECENCY_DAYS = ai_scoring.RECENCY_FULL_DAYS
IN_DEMAND_MIN_EMPLOYERS = ai_scoring.IN_DEMAND_MIN_EMPLOYERS

HIGH = int(ai_scoring.HIGH_FROM)
MEDIUM = int(ai_scoring.MEDIUM_FROM)

COVERED_WEIGHT = {
    db_value: ai_scoring.COVERAGE_WEIGHT[coverage]
    for db_value, coverage in COVERAGE_FROM_DB.items()
}


# --------------------------------------------------------------------------- #
# Confidence
# --------------------------------------------------------------------------- #
@dataclass
class ConfidenceBreakdown:
    """The breakdown the UI shows. Filled from `app.ai.schemas.ConfidenceBreakdown`."""

    unique_employers: int = 0
    employers_points: float = 0.0
    recent_vacancies: int = 0
    counted_vacancies: int = 0
    recency_points: float = 0.0
    mentor_confirmations: int = 0
    mentor_points: float = 0.0
    direct_quotes: int = 0
    evidence_points: float = 0.0
    total: float = 0.0
    label: str = "low"
    newest_posting_age_days: int | None = None
    max_points: dict[str, int] = field(
        default_factory=lambda: {
            "employers": W_EMPLOYERS,
            "recency": W_RECENCY,
            "mentor": W_MENTOR,
            "evidence": W_EVIDENCE,
        }
    )

    def as_dict(self) -> dict:
        return asdict(self)


def label_for(score: float) -> str:
    """high / medium / low, as `app.ai.scoring` decides."""
    return ai_scoring.label_for(score).value


def counted_vacancies(db: Session) -> list[Vacancy]:
    """Relevant, non-duplicate vacancies - the only ones that feed the counts."""
    return [v for v in db.query(Vacancy).all() if v.counts_towards_demand]


def confidence_for_skill(
    db: Session,
    skill: Skill,
    *,
    vacancies: list[Vacancy] | None = None,
    reviews: list[MentorReview] | None = None,
    today: dt.date | None = None,
) -> ConfidenceBreakdown:
    """Evidence strength for one skill (0-100), with the breakdown behind it."""
    rows = counted_vacancies(db) if vacancies is None else vacancies
    review_rows = list(db.query(MentorReview).all()) if reviews is None else reviews

    supporting = [r for r in rows if any(vs.skill_id == skill.id for vs in r.skills)]
    result = ai_scoring.confidence_for_skill(
        skill.key,
        [as_vacancy(r) for r in rows],
        [as_mentor_review(r) for r in review_rows],
        today=today,
    )

    # Counts the UI shows next to the points. The points themselves come from app/ai.
    recent = [
        v for v in supporting
        if v.date_posted and (today or dt.date.today() - v.date_posted).days <= RECENCY_DAYS
    ] if today is None else [
        v for v in supporting
        if v.date_posted and (today - v.date_posted).days <= RECENCY_DAYS
    ]
    direct_quotes = sum(
        1
        for v in supporting
        for vs in v.skills
        if vs.skill_id == skill.id and vs.quote_verified and vs.quote
    )

    return ConfidenceBreakdown(
        unique_employers=result.unique_employers,
        employers_points=result.unique_employers_points,
        recent_vacancies=len(recent),
        counted_vacancies=len(supporting),
        recency_points=result.recency_points,
        mentor_confirmations=result.mentor_confirmations,
        mentor_points=result.mentor_points,
        direct_quotes=direct_quotes,
        evidence_points=result.direct_evidence_points,
        total=result.total,
        label=result.label.value,
        newest_posting_age_days=result.newest_posting_age_days,
    )


# --------------------------------------------------------------------------- #
# Demand
# --------------------------------------------------------------------------- #
def unique_employers_per_skill(
    db: Session, vacancies: list[Vacancy] | None = None
) -> dict[int, set[str]]:
    """skill_id -> the distinct employers asking for it. Employers, not vacancies."""
    rows = counted_vacancies(db) if vacancies is None else vacancies
    out: dict[int, set[str]] = {}
    for v in rows:
        ek = v.employer_key or employer_key(v.employer)
        for vs in v.skills:
            if vs.skill_id:
                out.setdefault(vs.skill_id, set()).add(ek)
    return out


def in_demand_skill_ids(db: Session, vacancies: list[Vacancy] | None = None) -> set[int]:
    """>= IN_DEMAND_MIN_EMPLOYERS unique employers. One employer test never
    makes a skill in-demand on its own - tests only add evidence."""
    return {
        sid
        for sid, emps in unique_employers_per_skill(db, vacancies).items()
        if len(emps) >= IN_DEMAND_MIN_EMPLOYERS
    }


# --------------------------------------------------------------------------- #
# Match score
# --------------------------------------------------------------------------- #
@dataclass
class MatchScore:
    score: float
    covered: int
    total: int
    covered_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    excluded_skills: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def match_score(db: Session, syllabus: Syllabus, *, projected: bool = False,
                vacancies: list[Vacancy] | None = None) -> MatchScore:
    """Covered in-demand skills / all in-demand skills x 100.

    `projected` counts accepted (not yet applied) proposals as covered. Which statuses
    count as covered, and which leave the denominator, is decided in `app.ai.scoring`.
    """
    demand = in_demand_skill_ids(db, vacancies)
    stored = {
        g.skill_id: g
        for g in db.query(SkillGap).filter(SkillGap.syllabus_id == syllabus.id).all()
    }

    accepted_keys: set[str] = set()
    if projected:
        from ..models import ChangeProposal  # local import, avoids cycle

        for p in db.query(ChangeProposal).filter(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.status == "accepted",
        ).all():
            gap = db.get(SkillGap, p.gap_id) if p.gap_id else None
            if gap and gap.skill:
                accepted_keys.add(gap.skill.key)

    gaps = []
    names: dict[str, str] = {}
    for sid in demand:
        skill = db.get(Skill, sid)
        key = skill.key if skill else str(sid)
        names[key] = key
        row = stored.get(sid)
        if row is not None:
            gaps.append(as_skill_gap(row, unique_employers=IN_DEMAND_MIN_EMPLOYERS))
        else:
            from app.ai.schemas import SkillGap as AISkillGap

            gaps.append(AISkillGap(skill_key=key, status=GapStatus.TO_ADD,
                                   unique_employers=IN_DEMAND_MIN_EMPLOYERS))

    result = ai_scoring.match_score(gaps, accepted_keys)

    covered, missing, excluded = [], [], []
    for gap in gaps:
        if gap.status is GapStatus.NOT_FOR_SPECIALTY:
            excluded.append(gap.skill_key)
        elif (gap.status in (GapStatus.COVERED, GapStatus.LEARNED_IN_PRACTICE)
              or gap.skill_key in accepted_keys):
            covered.append(gap.skill_key)
        else:
            missing.append(gap.skill_key)

    return MatchScore(result.score, result.covered, result.in_demand_total,
                      sorted(covered), sorted(missing), sorted(excluded))


# --------------------------------------------------------------------------- #
# Employer-test readiness
# --------------------------------------------------------------------------- #
@dataclass
class Readiness:
    score: float
    earned: float
    total: float
    covered: int
    partly: int
    not_covered: int
    equal_weights: bool
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def test_readiness(
    tasks: list[TestTask], *, overrides: dict[int, str] | None = None
) -> Readiness:
    """Points of covered tasks / total points x 100 — computed in `app.ai.scoring`.

    Covered = full, partly = half, not covered = 0. When the test gives no points,
    every task weighs the same.
    """
    from ._bridge import as_test_task

    overrides = overrides or {}
    if not tasks:
        return Readiness(0.0, 0.0, 0.0, 0, 0, 0, True)

    ai_tasks = [as_test_task(t) for t in tasks]
    ai_overrides = {
        str(task_id): COVERAGE_FROM_DB.get(status, Coverage.NOT)
        for task_id, status in overrides.items()
    }
    result = ai_scoring.test_readiness(ai_tasks, ai_overrides)

    counts = {Coverage.COVERED: 0, Coverage.PARTLY: 0, Coverage.NOT: 0}
    for task in ai_tasks:
        counts[ai_overrides.get(task.id, task.coverage)] += 1

    return Readiness(
        result.score,
        result.points_earned,
        result.points_total,
        counts[Coverage.COVERED],
        counts[Coverage.PARTLY],
        counts[Coverage.NOT],
        result.equal_weight_used,
        result.note,
    )
