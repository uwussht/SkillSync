# -*- coding: utf-8 -*-
"""Confidence score, syllabus match score and hours balance."""
import datetime as dt

import pytest

from app.models import Skill, SkillGap, Vacancy, VacancySkill
from app.services.scoring import (
    ConfidenceBreakdown,
    confidence_for_skill,
    label_for,
    match_score,
)
from app.services.text import employer_key


def _skill(db, key):
    return db.query(Skill).filter(Skill.key == key).one()


# --- confidence ------------------------------------------------------------ #
def test_labels_follow_the_spec():
    assert label_for(100) == "high"
    assert label_for(75) == "high"
    assert label_for(74.9) == "medium"
    assert label_for(50) == "medium"
    assert label_for(49.9) == "low"
    assert label_for(0) == "low"


def test_breakdown_sums_to_total_and_shows_max_points(seeded, db):
    b = confidence_for_skill(db, _skill(db, "plc_diagnostics"))
    assert b.total == pytest.approx(
        b.employers_points + b.recency_points + b.mentor_points + b.evidence_points
    )
    assert b.max_points == {"employers": 40, "recency": 20, "mentor": 20, "evidence": 20}
    assert b.total <= 100


def test_plc_diagnostics_is_high_confidence(seeded, db):
    b = confidence_for_skill(db, _skill(db, "plc_diagnostics"))
    assert b.unique_employers >= 5
    assert b.employers_points == 40            # full at 5+ employers
    assert b.mentor_points == 20               # mentors confirm it
    assert b.evidence_points == 20             # named directly in quotes
    assert b.label == "high"


def test_employer_points_scale_to_five(db):
    """40 points at 5 employers, proportional below that."""
    skill = Skill(key="scoring_probe", name_en="Probe", name_ru="Проба",
                  name_kk="Сынақ", aliases=["scoring probe"], is_sample=False)
    db.add(skill)
    db.flush()
    today = dt.date.today()
    made = []
    for i in range(5):
        v = Vacancy(title=f"Probe {i}", employer=f"Employer {i}",
                    employer_key=employer_key(f"Employer {i}"),
                    date_posted=today, raw_text="scoring probe required",
                    relevant=True)
        db.add(v)
        db.flush()
        db.add(VacancySkill(vacancy_id=v.id, skill_id=skill.id,
                            raw_name="scoring probe", quote="scoring probe required",
                            quote_verified=True))
        made.append(v)
        db.flush()
        b = confidence_for_skill(db, skill, reviews=[])
        expected = min((i + 1) / 5, 1.0) * 40
        assert b.employers_points == pytest.approx(round(expected, 1))
        assert b.recency_points == 20.0        # all posted today
        assert b.mentor_points == 0.0          # no mentor review
    db.rollback()


def test_recency_is_measured_on_the_freshest_posting(db):
    """Full 20 points while the newest ad is within 90 days, then it decays to 0 at a
    year. Reconciled rule: an old ad no longer drags the score down once a fresh one
    exists - what matters is whether employers are asking *now*. The earlier version of
    this test expected recency to be the share of ads inside the window, which gave a
    skill with one ad from last week only 10 points if it also had one from last year.
    The single definition now lives in app/ai/scoring.py."""
    skill = Skill(key="recency_probe", name_en="R", name_ru="R", name_kk="R",
                  aliases=["recency probe"])
    db.add(skill)
    db.flush()

    def _add(name, days):
        v = Vacancy(title=name, employer=f"{name} Co",
                    employer_key=employer_key(f"{name} Co"),
                    date_posted=dt.date.today() - dt.timedelta(days=days),
                    raw_text="recency probe", relevant=True)
        db.add(v)
        db.flush()
        db.add(VacancySkill(vacancy_id=v.id, skill_id=skill.id, raw_name="recency probe"))
        db.flush()

    # A year-old ad on its own: no recency credit left.
    _add("ancient", 400)
    assert confidence_for_skill(db, skill, reviews=[]).recency_points == 0.0

    # Four months old: part of the window has elapsed, so part of the points remain.
    _add("stale", 120)
    partly = confidence_for_skill(db, skill, reviews=[]).recency_points
    assert 0.0 < partly < 20.0

    # Inside the 90-day window: full points, and the old ads no longer matter.
    _add("fresh", 89)
    assert confidence_for_skill(db, skill, reviews=[]).recency_points == 20.0
    db.rollback()


def test_confidence_ignores_duplicate_vacancies(seeded, db):
    skill = _skill(db, "plc_diagnostics")
    b = confidence_for_skill(db, skill)
    dup_support = [
        v for v in db.query(Vacancy).filter(Vacancy.duplicate_of_id.isnot(None)).all()
        if any(vs.skill_id == skill.id for vs in v.skills)
    ]
    assert dup_support, "sample data must contain duplicate evidence"
    assert b.counted_vacancies == len([
        v for v in db.query(Vacancy).all()
        if v.counts_towards_demand and any(vs.skill_id == skill.id for vs in v.skills)
    ])


# --- match score ------------------------------------------------------------ #
def test_match_score_is_covered_over_in_demand(analyzed, db):
    ms = match_score(db, analyzed)
    assert ms.total == ms.covered + len(ms.missing_skills)
    assert ms.score == pytest.approx(round(ms.covered / ms.total * 100, 1))
    assert "plc_diagnostics" in ms.missing_skills


def test_projected_score_rises_when_a_change_is_accepted(analyzed, db):
    from app.models import ChangeProposal
    before = match_score(db, analyzed).score
    projected_before = match_score(db, analyzed, projected=True).score
    assert projected_before == before

    p = db.query(ChangeProposal).filter(
        ChangeProposal.syllabus_id == analyzed.id,
        ChangeProposal.status == "pending",
    ).first()
    p.status = "accepted"
    db.flush()
    projected_after = match_score(db, analyzed, projected=True).score
    assert projected_after > before
    assert match_score(db, analyzed).score == before    # current score unchanged
    p.status = "pending"
    db.flush()


def test_excluded_skills_stay_visible_and_leave_the_denominator(analyzed, db):
    gap = db.query(SkillGap).filter(
        SkillGap.syllabus_id == analyzed.id,
        SkillGap.skill_id == _skill(db, "technical_english").id,
    ).one()
    before = match_score(db, analyzed)
    gap.status = "not_for_specialty"
    gap.status_reason = "Преподаётся отдельной дисциплиной"
    gap.status_overridden = True
    db.flush()
    after = match_score(db, analyzed)
    assert "technical_english" in after.excluded_skills     # still visible
    assert after.total == before.total - 1
    gap.status = "to_add"
    gap.status_overridden = False
    db.flush()


def test_learned_in_practice_counts_as_covered(analyzed, db):
    gap = db.query(SkillGap).filter(
        SkillGap.syllabus_id == analyzed.id,
        SkillGap.skill_id == _skill(db, "plc_diagnostics").id,
    ).one()
    before = match_score(db, analyzed)
    gap.status = "learned_in_practice"
    gap.status_reason = "Осваивается на производственной практике"
    gap.status_overridden = True
    db.flush()
    after = match_score(db, analyzed)
    assert after.covered == before.covered + 1
    assert after.total == before.total
    gap.status = "to_add"
    gap.status_overridden = False
    db.flush()
