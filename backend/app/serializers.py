# -*- coding: utf-8 -*-
"""Model -> dict helpers shared by the routers."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import (
    ChangeProposal,
    CompanyRequest,
    EmployerTest,
    MentorReview,
    Module,
    Skill,
    SkillClassification,
    SkillGap,
    StabilityScore,
    Syllabus,
    SyllabusVersion,
    Teacher,
    TestTask,
    Vacancy,
)


def skill_dict(s: Skill | None, lang: str = "ru") -> dict | None:
    if s is None:
        return None
    return {"id": s.id, "key": s.key, "name": s.localized(lang),
            "name_en": s.name_en, "name_ru": s.name_ru, "name_kk": s.name_kk,
            "category": s.category, "aliases": s.aliases}


def module_dict(m: Module) -> dict:
    return {
        "id": m.id, "code": m.code, "title": m.title, "position": m.position,
        "theory_hours": m.theory_hours, "practice_hours": m.practice_hours,
        "total_hours": m.total_hours, "locked": m.locked,
        "topics": [{"id": t.id, "title": t.title, "hours": t.hours,
                    "locked": t.locked, "skill_key": t.skill_key, "position": t.position}
                   for t in m.topics],
        "outcomes": [{"id": o.id, "text": o.text, "level": o.level,
                      "locked": o.locked, "position": o.position}
                     for o in m.outcomes],
        "assignments": [{"teacher_id": a.teacher_id, "teacher": a.teacher.name,
                         "hours": a.hours} for a in m.assignments],
    }


def _hours_match_declared(s: Syllabus) -> bool | None:
    """Do the module hours add up to the total the document declares?

    None when the document declares no total: nothing to compare against, which
    is not the same as agreeing.
    """
    if not (s.declared_total_hours or 0):
        return None
    return sum(m.total_hours for m in s.modules) == s.declared_total_hours


def syllabus_dict(s: Syllabus, *, with_modules: bool = True) -> dict:
    out = {
        "id": s.id, "title": s.title, "language": s.language,
        "source_type": s.source_type, "source_filename": s.source_filename,
        "extraction_confirmed": s.extraction_confirmed, "is_sample": s.is_sample,
        "created_at": s.created_at,
        "region": ({"id": s.region.id, "code": s.region.code,
                    "name_en": s.region.name_en, "name_ru": s.region.name_ru,
                    "name_kk": s.region.name_kk} if s.region else None),
        "specialty": ({"id": s.specialty.id, "code": s.specialty.code,
                       "name_en": s.specialty.name_en, "name_ru": s.specialty.name_ru,
                       "name_kk": s.specialty.name_kk} if s.specialty else None),
        "total_hours": sum(m.total_hours for m in s.modules),
        "declared_total_hours": s.declared_total_hours or 0,
        "declared_theory_hours": s.declared_theory_hours or 0,
        "declared_practice_hours": s.declared_practice_hours or 0,
        "hours_match_declared": _hours_match_declared(s),
    }
    if with_modules:
        out["modules"] = [module_dict(m) for m in s.modules]
    return out


def vacancy_dict(v: Vacancy, lang: str = "ru") -> dict:
    return {
        "id": v.id, "title": v.title, "employer": v.employer,
        "region": v.region, "occupation_code": v.occupation_code,
        "occupation_name": v.occupation_name,
        "date_posted": v.date_posted.isoformat() if v.date_posted else None,
        "experience": v.experience, "required_level": v.required_level,
        "tools": v.tools, "certificates": v.certificates,
        "source_url": v.source_url, "language": v.language,
        "relevant": v.relevant, "relevance_reason": v.relevance_reason,
        "relevance_override": v.relevance_override,
        "duplicate_of_id": v.duplicate_of_id, "duplicate_reason": v.duplicate_reason,
        "excluded_from_counts": not v.counts_towards_demand,
        "inclusivity_flags": v.inclusivity_flags,
        "is_sample": v.is_sample,
        "raw_text": v.raw_text,
        "skills": [
            {"skill": skill_dict(vs.skill, lang), "raw_name": vs.raw_name,
             "level": vs.level, "quote": vs.quote,
             "quote_verified": vs.quote_verified, "quote_language": vs.quote_language}
            for vs in v.skills
        ],
    }


def mentor_dict(r: MentorReview, lang: str = "ru") -> dict:
    return {
        "id": r.id, "mentor_name": r.mentor_name, "employer": r.employer,
        "region": r.region, "date": r.date.isoformat() if r.date else None,
        "text": r.text, "language": r.language, "is_sample": r.is_sample,
        "skills": [{"skill": skill_dict(s.skill, lang), "quote": s.quote,
                    "quote_verified": s.quote_verified} for s in r.skills],
    }


def gap_dict(db: Session, g: SkillGap, lang: str = "ru",
             vacancies: list[Vacancy] | None = None) -> dict:
    from .services.scoring import confidence_for_skill
    conf = confidence_for_skill(db, g.skill, vacancies=vacancies)
    return {
        "id": g.id, "syllabus_id": g.syllabus_id,
        "skill": skill_dict(g.skill, lang),
        "status": g.status, "status_reason": g.status_reason,
        "status_overridden": g.status_overridden,
        "recommended_level": g.recommended_level, "chosen_level": g.chosen_level,
        "module_id": g.module_id,
        "confidence": conf.as_dict(),
        "analysis": g.analysis,
    }


def proposal_dict(db: Session, p: ChangeProposal, lang: str = "ru") -> dict:
    from .services.diff import proposal_diff
    return {
        "id": p.id, "syllabus_id": p.syllabus_id, "gap_id": p.gap_id,
        "origin": p.origin, "kind": p.kind, "module_id": p.module_id,
        "topic_id": p.topic_id, "title": p.title, "rationale": p.rationale,
        "level": p.level, "status": p.status, "edited": p.edited,
        "payload": p.payload, "original_payload": p.original_payload,
        "evidence": p.evidence,
        "diff": proposal_diff(db, p, lang=lang),
        "applied_version_id": p.applied_version_id,
        "decided_by": p.decided_by,
        "decided_at": p.decided_at.isoformat() if p.decided_at else None,
    }


def teacher_dict(t: Teacher) -> dict:
    return {
        "id": t.id, "name": t.name, "skills": t.skills,
        "skill_level": t.skill_level, "languages": t.languages,
        "max_hours": t.max_hours, "assigned_hours": t.assigned_hours,
        "free_hours": max(0, (t.max_hours or 0) - (t.assigned_hours or 0)),
        "overloaded": (t.assigned_hours or 0) > (t.max_hours or 0),
        "note": t.note, "is_sample": t.is_sample,
    }


def task_dict(t: TestTask, lang: str = "ru") -> dict:
    return {
        "id": t.id, "number": t.number, "text": t.text, "points": t.points,
        "skill": skill_dict(t.skill, lang), "raw_skill": t.raw_skill,
        "level": t.level, "module_id": t.module_id,
        "quote": t.quote, "quote_verified": t.quote_verified,
        "status": t.status, "status_overridden": t.status_overridden,
        "explanation": t.explanation,
    }


def test_dict(t: EmployerTest, lang: str = "ru") -> dict:
    return {
        "id": t.id, "company": t.company, "position": t.position,
        "date": t.date.isoformat() if t.date else None,
        "passing_score": t.passing_score,
        "permission_confirmed": t.permission_confirmed,
        "permission_note": t.permission_note,
        "source_type": t.source_type, "source_filename": t.source_filename,
        "language": t.language, "is_sample": t.is_sample,
        "tasks": [task_dict(x, lang) for x in t.tasks],
    }


def version_dict(v: SyllabusVersion) -> dict:
    return {
        "id": v.id, "syllabus_id": v.syllabus_id, "number": v.number,
        "author": v.author, "summary": v.summary, "reason": v.reason,
        "match_score": v.match_score, "changes": v.changes,
        "created_at": v.created_at.isoformat(),
    }


# --- stability score ---------------------------------------------------------- #
def company_request_dict(r: CompanyRequest, lang: str = "ru") -> dict:
    return {
        "id": r.id, "company": r.company, "position": r.position,
        "region": r.region, "date": r.date.isoformat() if r.date else None,
        "text": r.text, "language": r.language,
        "future_need": r.future_need, "relevant": r.relevant,
        "is_sample": r.is_sample,
        "skills": [
            {"skill": skill_dict(rs.skill, lang), "raw_name": rs.raw_name,
             "quote": rs.quote, "quote_verified": rs.quote_verified}
            for rs in r.skills
        ],
    }


def classification_dict(c: SkillClassification | None, lang: str = "ru") -> dict | None:
    if c is None:
        return None
    return {
        "id": c.id, "skill_id": c.skill_id,
        "stable_part": c.stable_part, "changing_part": c.changing_part,
        "skill_type": c.skill_type,
        # A reason produced by the deterministic splitter is an i18n key, so
        # it reads in the methodist's language; an LLM reason is plain text.
        "reason": None if (c.reason or "").startswith("stability.") else c.reason,
        "reason_key": c.reason if (c.reason or "").startswith("stability.") else None,
        "quote": c.quote, "quote_verified": c.quote_verified,
        "needs_review": c.needs_review, "source": c.source,
        "methodist_override": c.methodist_override,
        "original": c.original_payload,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def stability_dict(db: Session, score: StabilityScore, lang: str = "ru") -> dict:
    from .services import stability_config as cfg

    classification = db.query(SkillClassification).filter(
        SkillClassification.skill_id == score.skill_id).one_or_none()
    return {
        "skill": skill_dict(score.skill, lang),
        "classification": classification_dict(classification, lang),
        "points": {
            "demand": score.demand_points,
            "persistence": score.persistence_points,
            "future": score.future_points,
            "generality": score.generality_points,
        },
        "max_points": {
            "demand": cfg.DEMAND_MAX, "persistence": cfg.PERSISTENCE_MAX,
            "future": cfg.FUTURE_MAX, "generality": cfg.GENERALITY_MAX,
            "total": cfg.TOTAL_MAX,
        },
        "total": score.total,
        "signals": {
            "unique_employers": score.unique_employers,
            "distinct_months": score.distinct_months,
            "history_months": score.history_months,
            "enough_history": score.enough_history,
            "future_companies": score.future_companies,
            "skill_type": score.skill_type,
        },
        "recommendation": score.recommendation,
        "decision": score.decision,
        "override_reason": score.override_reason,
        "decided_at": score.decided_at.isoformat() if score.decided_at else None,
        "calculated_at": score.calculated_at.isoformat() if score.calculated_at else None,
        "not_enough_history_key": (
            None if score.enough_history else "stability.not_enough_history"
        ),
    }
