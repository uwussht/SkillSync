# -*- coding: utf-8 -*-
"""Skill gaps, change proposals, approval and scores."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChangeProposal, Module, SkillGap, Syllabus
from ..schemas import (
    ApproveIn,
    GapLevelIn,
    GapStatusIn,
    ProposalDecisionIn,
    ProposalEditIn,
)
from ..serializers import gap_dict, proposal_dict, version_dict
from ..services.ai_assist import ask_about_change
from ..services.explain import explain
from ..services.gaps import analyze, build_evidence
from ..services.levels import hours_balance
from ..services.scoring import in_demand_skill_ids, match_score
from ..services.specialty_match import demand_belongs_to_specialty
from ..services.vacancy_scope import scoped_vacancies, specialty_of
from ..services.versions import apply_accepted

router = APIRouter(prefix="/api/syllabi/{syllabus_id}", tags=["gaps & changes"])


def _syllabus(syllabus_id: int, db: Session) -> Syllabus:
    s = db.get(Syllabus, syllabus_id)
    if s is None:
        raise HTTPException(404, "syllabus not found")
    return s


@router.post("/analyze")
def run_analysis(syllabus_id: int, lang: str = "ru",
                 region: str | None = None,
                 occupation_code: str | None = None,
                 db: Session = Depends(get_db)) -> dict:
    s = _syllabus(syllabus_id, db)
    if not s.extraction_confirmed:
        raise HTTPException(
            409, "confirm the extracted syllabus before running the analysis")
    vacancies = scoped_vacancies(db, region=region, occupation_code=occupation_code,
                                 specialty=specialty_of(s))
    result = analyze(db, s, language=lang, region=region,
                     occupation_code=occupation_code)
    score = match_score(db, s, vacancies=vacancies).as_dict()
    result["match_score"] = score
    # Whether the vacancies behind that score are for this programme's trade at
    # all. Without it a 0 % reads as a verdict on the programme.
    result["specialty_coverage"] = demand_belongs_to_specialty(
        db, s, score["missing_skills"] + score["covered_skills"])
    return result


@router.get("/gaps")
def list_gaps(syllabus_id: int, lang: str = "ru",
              region: str | None = None,
              occupation_code: str | None = None,
              db: Session = Depends(get_db)) -> dict:
    s = _syllabus(syllabus_id, db)
    vacancies = scoped_vacancies(db, region=region, occupation_code=occupation_code,
                                 specialty=specialty_of(s))
    demanded = in_demand_skill_ids(db, vacancies)
    gaps = db.query(SkillGap).filter(SkillGap.syllabus_id == s.id).all()
    items = [gap_dict(db, g, lang, vacancies) for g in gaps if g.skill_id in demanded]
    items.sort(key=lambda g: (-g["confidence"]["total"], g["skill"]["key"]))
    return {
        "items": items,
        "match_score": match_score(db, s, vacancies=vacancies).as_dict(),
        "projected_match_score": match_score(db, s, projected=True,
                                              vacancies=vacancies).as_dict(),
        "statuses": ["covered", "to_add", "learned_in_practice", "not_for_specialty"],
    }


@router.post("/gaps/{gap_id}/status")
def set_gap_status(syllabus_id: int, gap_id: int, body: GapStatusIn,
                   lang: str = "ru", region: str | None = None,
                   occupation_code: str | None = None,
                   db: Session = Depends(get_db)) -> dict:
    g = db.get(SkillGap, gap_id)
    if g is None or g.syllabus_id != syllabus_id:
        raise HTTPException(404, "gap not found")
    if body.status in ("not_for_specialty", "learned_in_practice") and not body.reason.strip():
        raise HTTPException(400, "a reason is required for this status")
    g.status = body.status
    g.status_reason = body.reason or g.status_reason
    g.status_overridden = True
    db.commit()
    vacancies = scoped_vacancies(db, region=region, occupation_code=occupation_code,
                                 specialty=specialty_of(db.get(Syllabus, syllabus_id)))
    return gap_dict(db, g, lang, vacancies)


@router.post("/gaps/{gap_id}/level")
def set_gap_level(syllabus_id: int, gap_id: int, body: GapLevelIn,
                  lang: str = "ru", region: str | None = None,
                  occupation_code: str | None = None,
                  db: Session = Depends(get_db)) -> dict:
    """The methodist picks one of the 3 levels; the AI recommendation stays visible."""
    g = db.get(SkillGap, gap_id)
    if g is None or g.syllabus_id != syllabus_id:
        raise HTTPException(404, "gap not found")
    g.chosen_level = body.level
    plan = (g.analysis or {}).get("levels", {}).get(body.level, {})
    proposal = db.query(ChangeProposal).filter(
        ChangeProposal.gap_id == g.id, ChangeProposal.status == "pending"
    ).first()
    if proposal is not None and plan and not proposal.edited:
        payload = dict(proposal.payload or {})
        payload.update({
            "theory_hours": plan.get("theory_hours", 0),
            "practice_hours": plan.get("practice_hours", 0),
            "hours": plan.get("theory_hours", 0) + plan.get("practice_hours", 0),
            "learning_outcome": plan.get("learning_outcome", ""),
            "lesson_plan": plan.get("lesson_plan", []),
            "assessment_task": plan.get("assessment_task", ""),
            "rubric": plan.get("rubric", []),
            "adaptations": plan.get("adaptations", []),
            "warnings": (g.analysis or {}).get("warnings", {}).get(body.level, []),
        })
        payload["hours_balance"] = hours_balance(
            db, db.get(Syllabus, syllabus_id), module_id=proposal.module_id,
            added_hours=payload["hours"])
        proposal.payload = payload
        proposal.level = body.level
    db.commit()
    vacancies = scoped_vacancies(db, region=region, occupation_code=occupation_code,
                                 specialty=specialty_of(db.get(Syllabus, syllabus_id)))
    return gap_dict(db, g, lang, vacancies)


@router.get("/gaps/{gap_id}/why")
def why(syllabus_id: int, gap_id: int, lang: str = "ru",
    region: str | None = None, occupation_code: str | None = None,
        db: Session = Depends(get_db)) -> dict:
    """quotes -> skill -> missing outcome -> change, and the same in sentences.

    `explanation` is the chain written out: a headline, the reasons one by one, what
    changes and what does not. Every number in it is one of the numbers below it, so
    the prose and the table can never disagree. It is built from templates and only
    reworded by the model where the guards allow, which is why it is always present.
    """
    g = db.get(SkillGap, gap_id)
    if g is None or g.syllabus_id != syllabus_id:
        raise HTTPException(404, "gap not found")
    s = _syllabus(syllabus_id, db)
    vacancies = scoped_vacancies(db, region=region, occupation_code=occupation_code,
                                 specialty=specialty_of(s))
    evidence = build_evidence(db, s, g.skill, vacancies=vacancies,
                              region=region, occupation_code=occupation_code)
    evidence["explanation"] = explain(
        db, s, g, language=lang, vacancies=vacancies,
        region=region, occupation_code=occupation_code,
    )
    proposals = db.query(ChangeProposal).filter(ChangeProposal.gap_id == g.id).all()
    evidence["changes"] = [
        {"id": p.id, "title": p.title, "status": p.status, "level": p.level,
         "hours": (p.payload or {}).get("hours")}
        for p in proposals
    ]
    return evidence


# --------------------------------------------------------------------------- #
# Proposals
# --------------------------------------------------------------------------- #
@router.post("/changes/{change_id}/ask")
def ask_about_proposal(syllabus_id: int, change_id: int, lang: str = "ru",
                       db: Session = Depends(get_db)) -> dict:
    """"Ask AI" on the review screen: wording only, and nothing is saved.

    The answer carries the explanation behind the proposal and, where the model
    answered within the guards, a suggested rewording of the proposal's own title
    and reason. Applying it is an ordinary edit the methodist makes.
    """
    s = _syllabus(syllabus_id, db)
    p = db.get(ChangeProposal, change_id)
    if p is None or p.syllabus_id != s.id:
        raise HTTPException(404, "change not found")
    return ask_about_change(db, s, p, language=lang)


@router.get("/changes")
def list_changes(syllabus_id: int, status: str | None = None, lang: str = "ru",
                 db: Session = Depends(get_db)) -> dict:
    s = _syllabus(syllabus_id, db)
    q = db.query(ChangeProposal).filter(ChangeProposal.syllabus_id == s.id)
    if status:
        q = q.filter(ChangeProposal.status == status)
    items = [proposal_dict(db, p, lang) for p in q.order_by(ChangeProposal.id).all()]
    return {
        "items": items,
        "match_score": match_score(db, s).as_dict(),
        "projected_match_score": match_score(db, s, projected=True).as_dict(),
        "counts": {
            "pending": sum(1 for i in items if i["status"] == "pending"),
            "accepted": sum(1 for i in items if i["status"] == "accepted"),
            "rejected": sum(1 for i in items if i["status"] == "rejected"),
        },
    }


@router.post("/changes/{proposal_id}/decision")
def decide(syllabus_id: int, proposal_id: int, body: ProposalDecisionIn,
           lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    """Accept or reject. Accepting does NOT write to the syllabus - the
    methodist still has to approve the whole set."""
    p = db.get(ChangeProposal, proposal_id)
    if p is None or p.syllabus_id != syllabus_id:
        raise HTTPException(404, "change not found")
    if p.applied_version_id is not None:
        raise HTTPException(409, "this change is already applied to a version")
    p.status = body.status
    p.decided_by = "methodist"
    p.decided_at = dt.datetime.now(dt.timezone.utc)
    if body.note:
        p.rationale = f"{p.rationale}\n[методист] {body.note}".strip()
    db.commit()
    s = _syllabus(syllabus_id, db)
    return {
        "change": proposal_dict(db, p, lang),
        "match_score": match_score(db, s).as_dict(),
        "projected_match_score": match_score(db, s, projected=True).as_dict(),
    }


@router.patch("/changes/{proposal_id}")
def edit(syllabus_id: int, proposal_id: int, body: ProposalEditIn,
         lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    p = db.get(ChangeProposal, proposal_id)
    if p is None or p.syllabus_id != syllabus_id:
        raise HTTPException(404, "change not found")
    if p.applied_version_id is not None:
        raise HTTPException(409, "this change is already applied to a version")
    payload = dict(p.payload or {})
    data = body.model_dump(exclude_none=True)
    level = data.pop("level", None)
    module_id = data.pop("module_id", None)
    if module_id is not None:
        m = db.get(Module, module_id)
        if m is None or m.syllabus_id != syllabus_id:
            raise HTTPException(400, "unknown module")
        p.module_id = module_id
        payload["module_id"] = module_id
        payload["module_code"] = m.code
    payload.update(data)
    if "theory_hours" in data or "practice_hours" in data:
        payload["hours"] = int(payload.get("theory_hours", 0) or 0) + \
            int(payload.get("practice_hours", 0) or 0)
    if level:
        p.level = level
    payload["hours_balance"] = hours_balance(
        db, _syllabus(syllabus_id, db), module_id=p.module_id,
        added_hours=int(payload.get("hours", 0) or 0))
    p.payload = payload
    p.edited = True
    db.commit()
    return proposal_dict(db, p, lang)


@router.post("/approve")
def approve(syllabus_id: int, body: ApproveIn, db: Session = Depends(get_db)) -> dict:
    """Write every accepted change into the syllabus and save a version."""
    s = _syllabus(syllabus_id, db)
    try:
        version = apply_accepted(db, s, author=body.author, reason=body.reason)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {
        "version": version_dict(version),
        "match_score": match_score(db, s).as_dict(),
    }


@router.get("/scores")
def scores(syllabus_id: int, db: Session = Depends(get_db)) -> dict:
    s = _syllabus(syllabus_id, db)
    current = match_score(db, s).as_dict()
    return {
        "match_score": current,
        "projected_match_score": match_score(db, s, projected=True).as_dict(),
        # Shown next to the score, because a 0 % against another trade's
        # vacancies is not a statement about this programme.
        "specialty_coverage": demand_belongs_to_specialty(
            db, s, current["missing_skills"] + current["covered_skills"]),
    }
