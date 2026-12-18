# -*- coding: utf-8 -*-
"""Dashboard summary."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    ChangeProposal,
    EmployerTest,
    MentorReview,
    SkillGap,
    Syllabus,
    SyllabusVersion,
    Teacher,
    Vacancy,
)
from ..services import llm
from ..services.scoring import (
    counted_vacancies,
    in_demand_skill_ids,
    match_score,
    test_readiness,
)
from ..services.text import employer_key
from ..services.vacancy_scope import filter_vacancies, specialty_of

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(syllabus_id: int | None = None, lang: str = "ru",
              include_sample: bool = True,
              db: Session = Depends(get_db)) -> dict:
    if syllabus_id is not None:
        candidate = db.get(Syllabus, syllabus_id)
        syllabus = candidate if candidate is not None and (include_sample or not candidate.is_sample) else None
    elif include_sample:
        syllabus = db.query(Syllabus).first()
    else:
        syllabus = db.query(Syllabus).filter(Syllabus.is_sample.is_(False)).order_by(Syllabus.id.desc()).first()
    # The dashboard is about one programme, so it counts that programme's own
    # adverts. A college teaching several specialties holds several sets, and a
    # total across all of them would mean nothing on this screen.
    specialty = specialty_of(syllabus)
    vacancies = filter_vacancies(db, db.query(Vacancy).all(), specialty=specialty)
    counted = filter_vacancies(db, counted_vacancies(db), specialty=specialty)
    tests = db.query(EmployerTest).all()

    gaps = []
    scores = None
    changes = {"pending": 0, "accepted": 0, "rejected": 0}
    if syllabus is not None:
        rows = db.query(SkillGap).filter(SkillGap.syllabus_id == syllabus.id).all()
        gaps = [
            {"skill_key": g.skill.key, "skill": g.skill.localized(lang),
             "status": g.status, "level": g.chosen_level or g.recommended_level}
            for g in rows
        ]
        scores = {
            "match": match_score(db, syllabus).as_dict(),
            "projected_match": match_score(db, syllabus, projected=True).as_dict(),
        }
        for p in db.query(ChangeProposal).filter(
                ChangeProposal.syllabus_id == syllabus.id).all():
            changes[p.status] = changes.get(p.status, 0) + 1

    return {
        "syllabus": ({"id": syllabus.id, "title": syllabus.title,
                      "is_sample": syllabus.is_sample,
                      # Region and specialty are catalog rows: show them in the
                      # methodist's language, not always in English.
                      "region": (syllabus.region.localized(lang) if syllabus.region else None),
                      "specialty": (syllabus.specialty.localized(lang)
                                    if syllabus.specialty else None),
                      "modules": len(syllabus.modules),
                      # Version 1 is written when the syllabus is confirmed, so
                      # more than one version means a change was approved.
                      "versions": db.query(SyllabusVersion).filter(
                          SyllabusVersion.syllabus_id == syllabus.id).count(),
                      "total_hours": sum(m.total_hours for m in syllabus.modules)}
                     if syllabus else None),
        "vacancies": {
            "total": len(vacancies),
            "counted": len(counted),
            "duplicates": sum(1 for v in vacancies if v.duplicate_of_id),
            "irrelevant": sum(1 for v in vacancies if not v.relevant),
            "unique_employers": len({employer_key(v.employer) for v in counted}),
            "samples": sum(1 for v in vacancies if v.is_sample),
            "inclusivity_flags": sum(len(v.inclusivity_flags or []) for v in vacancies),
        },
        "mentor_reviews": db.query(MentorReview).count(),
        "teachers": db.query(Teacher).count(),
        "in_demand_skills": len(in_demand_skill_ids(db)),
        "gaps": gaps,
        "gap_counts": {
            s: sum(1 for g in gaps if g["status"] == s)
            for s in ("covered", "to_add", "learned_in_practice", "not_for_specialty")
        },
        "changes": changes,
        "scores": scores,
        "employer_tests": [
            {"id": t.id, "company": t.company, "tasks": len(t.tasks),
             "readiness": test_readiness(t.tasks).as_dict()} for t in tests
        ],
        "ai": llm.status(),
    }
