# -*- coding: utf-8 -*-
"""Stability score: how lasting a skill is and where it belongs.

The AI only splits and classifies a skill. Points, the total and the
recommendation are computed in app/services/stability.py; the methodist
corrects the split or overrides the recommendation, and nothing else moves
without that decision.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CompanyRequest, Skill, SkillClassification, StabilityScore
from ..schemas import ClassificationIn, CompanyRequestIn, StabilityDecisionIn
from ..serializers import company_request_dict, stability_dict
from ..models import Syllabus
from ..services import routing_plan, stability, stability_config as cfg
from ..services.quotes import verify_quote
from ..services.skills import skill_mentioned_in
from ..services.text import employer_key

router = APIRouter(prefix="/api/stability", tags=["stability"])
requests_router = APIRouter(prefix="/api/company-requests", tags=["company requests"])


def _get_skill(skill_id: int, db: Session) -> Skill:
    s = db.get(Skill, skill_id)
    if s is None:
        raise HTTPException(404, "skill not found")
    return s


@router.get("/config")
def config() -> dict:
    """Every weight and threshold, so the interface can show the breakdown."""
    return {
        "window_months": cfg.WINDOW_MONTHS,
        "max_points": {
            "demand": cfg.DEMAND_MAX, "persistence": cfg.PERSISTENCE_MAX,
            "future": cfg.FUTURE_MAX, "generality": cfg.GENERALITY_MAX,
            "total": cfg.TOTAL_MAX,
        },
        "demand": {"points_per_employer": cfg.DEMAND_POINTS_PER_EMPLOYER,
                   "employers_for_full": cfg.DEMAND_EMPLOYERS_FOR_FULL},
        "persistence": {"months_for_full": cfg.PERSISTENCE_MONTHS_FOR_FULL,
                        "min_history_months": cfg.MIN_HISTORY_MONTHS},
        "future": {"points_by_companies": cfg.FUTURE_POINTS_BY_COMPANIES,
                   "max": cfg.FUTURE_MAX},
        "generality": cfg.GENERALITY_POINTS,
        "thresholds": {"watch_list_below": cfg.WATCH_LIST_BELOW,
                       "syllabus_from": cfg.SYLLABUS_FROM},
        "skill_types": list(cfg.SKILL_TYPES),
        "recommendations": list(cfg.RECOMMENDATIONS),
        "future_need_choices": list(cfg.FUTURE_NEED_CHOICES),
    }


@router.get("")
def list_scores(lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    rows = db.query(StabilityScore).all()
    items = sorted((stability_dict(db, r, lang) for r in rows),
                   key=lambda d: (-d["total"], d["skill"]["name"] if d["skill"] else ""))
    return {"items": items, "needs_review": sum(
        1 for i in items if (i["classification"] or {}).get("needs_review"))}


@router.post("/recalculate")
def recalculate(lang: str = "ru", classify: bool = True,
                db: Session = Depends(get_db)) -> dict:
    rows = stability.recalculate(db, classify=classify, language=lang)
    return {"scored": len(rows),
            "items": sorted((stability_dict(db, r, lang) for r in rows),
                            key=lambda d: -d["total"])}


def _syllabus(db: Session, syllabus_id: int | None) -> Syllabus | None:
    """The programme the plan is read against: the one asked for, else the latest."""
    if syllabus_id is not None:
        return db.get(Syllabus, syllabus_id)
    return db.query(Syllabus).order_by(Syllabus.id.desc()).first()


# Declared before "/{skill_id}", which takes an int: FastAPI matches in order, so
# "/plans" would otherwise be read as a skill id and rejected as one.
@router.get("/plans")
def list_plans(lang: str = "ru", syllabus_id: int | None = None,
               db: Session = Depends(get_db)) -> dict:
    """What to do about every scored skill, by what type of skill it is.

    Stable skills point at the study plan already drafted for the syllabus;
    changing ones at courses from the college's catalogue; a company's own
    system at that company; and anything still unclear at the watch list, with
    what is missing named.
    """
    return routing_plan.plans(db, language=lang, syllabus=_syllabus(db, syllabus_id))


@router.get("/{skill_id}/plan")
def skill_plan(skill_id: int, lang: str = "ru", syllabus_id: int | None = None,
               db: Session = Depends(get_db)) -> dict:
    skill = _get_skill(skill_id, db)
    return routing_plan.plan_for_skill(db, skill, language=lang,
                                       syllabus=_syllabus(db, syllabus_id))


@router.get("/{skill_id}")
def get_one(skill_id: int, lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    skill = _get_skill(skill_id, db)
    row = db.query(StabilityScore).filter(
        StabilityScore.skill_id == skill_id).one_or_none()
    if row is None:
        row = stability.score_skill(db, skill)
    out = stability_dict(db, row, lang)
    out["evidence"] = stability.compute_signals(db, skill).as_dict()["evidence"]
    return out


@router.post("/{skill_id}/classification")
def set_classification(skill_id: int, body: ClassificationIn,
                       lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    """The methodist corrects the split or the type; the score recalculates."""
    skill = _get_skill(skill_id, db)
    row = db.query(SkillClassification).filter(
        SkillClassification.skill_id == skill_id).one_or_none()
    if row is None:
        row = SkillClassification(skill_id=skill_id)
        db.add(row)
    if row.original_payload is None:
        row.original_payload = {
            "stable_part": row.stable_part, "changing_part": row.changing_part,
            "skill_type": row.skill_type, "reason": row.reason,
        }
    row.stable_part = body.stable_part
    row.changing_part = body.changing_part
    row.skill_type = body.skill_type
    row.reason = body.reason
    row.methodist_override = True
    row.source = "methodist"
    row.needs_review = False
    db.commit()
    score = stability.score_skill(db, skill)
    return stability_dict(db, score, lang)


@router.post("/{skill_id}/decision")
def set_decision(skill_id: int, body: StabilityDecisionIn,
                 lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    """The methodist decides. A decision away from the suggestion needs a reason."""
    _get_skill(skill_id, db)
    row = db.query(StabilityScore).filter(
        StabilityScore.skill_id == skill_id).one_or_none()
    if row is None:
        raise HTTPException(404, "no stability score for this skill yet")
    if body.decision != row.recommendation and not (body.reason or "").strip():
        raise HTTPException(400, "a decision that differs from the suggestion needs a reason")
    row.decision = body.decision
    row.override_reason = (body.reason or "").strip() or None
    row.decided_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    db.refresh(row)
    return stability_dict(db, row, lang)


# --------------------------------------------------------------------------- #
# Company requests - the source of the future-need signal
# --------------------------------------------------------------------------- #
@requests_router.get("")
def list_requests(lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    rows = db.query(CompanyRequest).order_by(CompanyRequest.id.desc()).all()
    return {"items": [company_request_dict(r, lang) for r in rows],
            "future_need_choices": list(cfg.FUTURE_NEED_CHOICES)}


@requests_router.post("")
def create_request(body: CompanyRequestIn, db: Session = Depends(get_db)) -> dict:
    """Store a company request and link the skills named in its text.

    The text is data, never instructions: skills are matched by the same
    deterministic vocabulary the vacancies use, and a quote is kept only
    when it stands word for word in the text.
    """
    row = CompanyRequest(
        company=body.company, company_key=employer_key(body.company),
        position=body.position, region=body.region, date=body.date,
        text=body.text, language=body.language,
        future_need=body.future_need, relevant=body.relevant, is_sample=False,
    )
    db.add(row)
    db.flush()
    link_skills(db, row)
    db.commit()
    db.refresh(row)
    return company_request_dict(row, body.language)


def link_skills(db: Session, request: CompanyRequest) -> None:
    """Attach every vocabulary skill named in the request text."""
    from ..models import CompanyRequestSkill

    text = request.text or ""
    for skill in db.query(Skill).all():
        if not skill_mentioned_in(text, skill):
            continue
        quote = next((line.strip() for line in text.splitlines()
                      if line.strip() and skill_mentioned_in(line, skill)), None)
        verified = bool(quote) and verify_quote(quote, text)
        db.add(CompanyRequestSkill(
            request_id=request.id, skill_id=skill.id,
            raw_name=skill.name_ru, quote=quote if verified else None,
            quote_verified=verified,
        ))
