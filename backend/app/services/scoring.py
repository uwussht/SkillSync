"""All scores are computed here, in code. The LLM never returns a number
that reaches the user as a score.

* confidence_score   0..100  per skill (evidence strength)
* match_score        0..100  syllabus coverage of in-demand skills
* test_readiness     0..100  employer-test coverage
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field

from sqlalchemy.orm import Session

from ..models import (
    MentorReview,
    Skill,
    SkillGap,
    Syllabus,
    TestTask,
    Vacancy,
)
from .skills import skill_mentioned_in
from .text import employer_key

# ---- weights (spec) ------------------------------------------------------- #
W_EMPLOYERS = 40
W_RECENCY = 20
W_MENTOR = 20
W_EVIDENCE = 20
EMPLOYERS_FOR_FULL = 5
RECENCY_DAYS = 90
IN_DEMAND_MIN_EMPLOYERS = 3

HIGH = 75
MEDIUM = 50

COVERED_WEIGHT = {"covered": 1.0, "partly": 0.5, "not_covered": 0.0}


# --------------------------------------------------------------------------- #
# Confidence
# --------------------------------------------------------------------------- #
@dataclass
class ConfidenceBreakdown:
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
    if score >= HIGH:
        return "high"
    if score >= MEDIUM:
        return "medium"
    return "low"


def counted_vacancies(db: Session) -> list[Vacancy]:
    """Relevant, non-duplicate vacancies - the only ones that feed the counts."""
    return [v for v in db.query(Vacancy).all() if v.relevant and v.duplicate_of_id is None]


def confidence_for_skill(
    db: Session,
    skill: Skill,
    *,
    vacancies: list[Vacancy] | None = None,
    reviews: list[MentorReview] | None = None,
    today: dt.date | None = None,
) -> ConfidenceBreakdown:
    today = today or dt.date.today()
    vacancies = counted_vacancies(db) if vacancies is None else vacancies
    reviews = list(db.query(MentorReview).all()) if reviews is None else reviews

    supporting = [v for v in vacancies if any(vs.skill_id == skill.id for vs in v.skills)]

    b = ConfidenceBreakdown()
    employers = {employer_key(v.employer) for v in supporting if v.employer}
    b.unique_employers = len(employers)
    b.employers_points = round(
        min(b.unique_employers / EMPLOYERS_FOR_FULL, 1.0) * W_EMPLOYERS, 1
    )

    b.counted_vacancies = len(supporting)
    recent = [
        v for v in supporting
        if v.date_posted and (today - v.date_posted).days <= RECENCY_DAYS
    ]
    b.recent_vacancies = len(recent)
    b.recency_points = (
        round(len(recent) / len(supporting) * W_RECENCY, 1) if supporting else 0.0
    )

    confirmations = 0
    for r in reviews:
        if any(rs.skill_id == skill.id for rs in r.skills) or skill_mentioned_in(r.text, skill):
            confirmations += 1
    b.mentor_confirmations = confirmations
    b.mentor_points = float(W_MENTOR) if confirmations else 0.0

    direct = 0
    for v in supporting:
        for vs in v.skills:
            if vs.skill_id == skill.id and vs.quote_verified and vs.quote:
                if skill_mentioned_in(vs.quote, skill):
                    direct += 1
    b.direct_quotes = direct
    b.evidence_points = float(W_EVIDENCE) if direct else 0.0

    b.total = round(
        b.employers_points + b.recency_points + b.mentor_points + b.evidence_points, 1
    )
    b.label = label_for(b.total)
    return b


# --------------------------------------------------------------------------- #
# Demand
# --------------------------------------------------------------------------- #
def unique_employers_per_skill(db: Session, vacancies: list[Vacancy] | None = None) -> dict[int, set[str]]:
    vacancies = counted_vacancies(db) if vacancies is None else vacancies
    out: dict[int, set[str]] = {}
    for v in vacancies:
        ek = employer_key(v.employer)
        for vs in v.skills:
            if vs.skill_id:
                out.setdefault(vs.skill_id, set()).add(ek)
    return out


def in_demand_skill_ids(db: Session, vacancies: list[Vacancy] | None = None) -> set[int]:
    """>= IN_DEMAND_MIN_EMPLOYERS unique employers. One employer test never
    makes a skill in-demand on its own - tests only add evidence."""
    return {
        sid for sid, emps in unique_employers_per_skill(db, vacancies).items()
        if len(emps) >= IN_DEMAND_MIN_EMPLOYERS
    }


# --------------------------------------------------------------------------- #
# Match score
# --------------------------------------------------------------------------- #
COVERED_STATUSES = {"covered", "learned_in_practice"}
EXCLUDED_STATUSES = {"not_for_specialty"}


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


def match_score(
    db: Session,
    syllabus: Syllabus,
    *,
    projected: bool = False,
) -> MatchScore:
    """covered in-demand skills / all in-demand skills * 100.

    `projected` counts accepted (not yet applied) proposals as covered.
    """
    demand = in_demand_skill_ids(db)
    gaps = {
        g.skill_id: g
        for g in db.query(SkillGap).filter(SkillGap.syllabus_id == syllabus.id).all()
    }
    accepted_skills: set[int] = set()
    if projected:
        from ..models import ChangeProposal  # local import, avoids cycle
        for p in db.query(ChangeProposal).filter(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.status == "accepted",
        ).all():
            g = db.get(SkillGap, p.gap_id) if p.gap_id else None
            if g:
                accepted_skills.add(g.skill_id)

    covered, missing, excluded = [], [], []
    for sid in demand:
        skill = db.get(Skill, sid)
        name = skill.key if skill else str(sid)
        g = gaps.get(sid)
        status = g.status if g else "to_add"
        if status in EXCLUDED_STATUSES:
            excluded.append(name)
            continue
        if status in COVERED_STATUSES or sid in accepted_skills:
            covered.append(name)
        else:
            missing.append(name)

    total = len(covered) + len(missing)
    score = round(len(covered) / total * 100, 1) if total else 100.0
    return MatchScore(score, len(covered), total, sorted(covered), sorted(missing), sorted(excluded))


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

    def as_dict(self) -> dict:
        return asdict(self)


def test_readiness(tasks: list[TestTask], *, overrides: dict[int, str] | None = None) -> Readiness:
    """points of covered tasks / total points * 100.
    covered = full, partly = half, not covered = 0.
    If no points are given anywhere, every task weighs the same."""
    overrides = overrides or {}
    if not tasks:
        return Readiness(0.0, 0.0, 0.0, 0, 0, 0, True)

    equal = all(t.points in (None, 0) for t in tasks)
    earned = total = 0.0
    counts = {"covered": 0, "partly": 0, "not_covered": 0}
    for t in tasks:
        pts = 1.0 if equal else float(t.points or 0.0)
        status = overrides.get(t.id, t.status) or "not_covered"
        if status not in COVERED_WEIGHT:
            status = "not_covered"
        counts[status] += 1
        total += pts
        earned += pts * COVERED_WEIGHT[status]
    score = round(earned / total * 100, 1) if total else 0.0
    return Readiness(score, round(earned, 2), round(total, 2),
                     counts["covered"], counts["partly"], counts["not_covered"], equal)
