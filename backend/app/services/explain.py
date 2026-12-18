"""The API side of the "Why?" button: the explanation, from what the database holds.

The sentences and the guards live in app/ai/pipelines/explain.py - this only reads
the stored numbers and hands them over, so the review screen and the CLI answer the
same question the same way. Nothing here computes a score; where a number is missing
from the database the explanation simply says less, rather than estimating.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.pipelines.explain import explain_gap, explain_gap_with_ai
from app.ai.schemas import (
    ConfidenceBreakdown,
    Evidence,
    GapStatus,
    Lang,
    Quote,
    Route,
    RouteDecision,
    SkillKind,
    SkillSplit,
    SourceType,
    StabilityBreakdown,
)
from app.ai.scoring import IN_DEMAND_MIN_EMPLOYERS
from app.models import CompanyRequest, Skill, SkillGap, StabilityScore, Syllabus
from app.services._bridge import as_skill_gap
from app.services.gaps import build_evidence
from app.services.scoring import confidence_for_skill
from app.models import Vacancy
from app.services.stability import classification_type

_KIND = {
    "general": SkillKind.GENERAL,
    "mixed": SkillKind.MIXED,
    "product_specific": SkillKind.PRODUCT_SPECIFIC,
    "company_internal": SkillKind.COMPANY_INTERNAL,
}


def _evidence(payload: dict, skill_key: str) -> list[Evidence]:
    """The verified quotes the evidence chain already collected, as AI evidence."""
    items: list[Evidence] = []
    for quote in payload.get("quotes", []):
        items.append(Evidence(skill=skill_key, quote=Quote(
            text=quote["quote"],
            lang=Lang(quote.get("language") or "ru"),
            source_type=SourceType.VACANCY,
            source_id=str(quote.get("vacancy_id") or ""),
            employer=quote.get("employer"),
            verified=True,
        )))
    for quote in payload.get("mentor_quotes", []):
        items.append(Evidence(skill=skill_key, quote=Quote(
            text=quote["quote"],
            lang=Lang(quote.get("language") or "ru"),
            source_type=SourceType.MENTOR_REVIEW,
            source_id=str(quote.get("review_id") or ""),
            employer=quote.get("employer"),
            verified=True,
        )))
    return items


def explain(db: Session, syllabus: Syllabus, gap_row: SkillGap, *,
            language: str = "ru", use_llm: bool | None = None,
            vacancies: list[Vacancy] | None = None,
            region: str | None = None,
            occupation_code: str | None = None) -> dict:
    """One gap, explained in sentences. Safe to call with no model configured."""
    lang = Lang(language if language in {l.value for l in Lang} else "ru")
    skill: Skill = gap_row.skill
    payload = build_evidence(
        db, syllabus, skill, vacancies=vacancies,
        region=region, occupation_code=occupation_code,
    )

    confidence_row = confidence_for_skill(db, skill, vacancies=vacancies).as_dict()
    gap = as_skill_gap(gap_row, unique_employers=payload["unique_employers"])
    gap.status = (GapStatus.COVERED if payload["covered_by_module"]
                  else GAP_STATUS(gap_row.status))
    gap.in_demand = payload["unique_employers"] >= IN_DEMAND_MIN_EMPLOYERS
    gap.evidence = _evidence(payload, skill.key)
    gap.confidence = ConfidenceBreakdown(**{
        k: v for k, v in confidence_row.items()
        if k in ConfidenceBreakdown.model_fields
    })

    score = db.query(StabilityScore).filter(
        StabilityScore.skill_id == skill.id).one_or_none()
    kind = _KIND.get(classification_type(db, skill), SkillKind.MIXED)
    if score is not None:
        gap.stability = StabilityBreakdown(
            demand_points=score.demand_points,
            persistence_points=score.persistence_points,
            future_points=score.future_points,
            generality_points=score.generality_points,
            total=score.total,
            label=_label_for(score.total),
            unique_employers=score.unique_employers,
            distinct_months=score.distinct_months,
            history_months=score.history_months,
            enough_history=score.enough_history,
            future_companies=score.future_companies,
            kind=kind,
        )
        gap.route = RouteDecision(
            route=Route.from_api(score.decision or score.recommendation),
            stability=gap.stability,
            confidence=gap.confidence,
            corrected_by_methodist=bool(score.decision),
        )

    asked_by = [
        row.company for row in db.query(CompanyRequest).all()
        if any(rs.skill_id == skill.id for rs in getattr(row, "skills", []))
    ]
    split = SkillSplit(
        raw_text=skill.localized(language) or skill.name_en,
        stable_core=skill.key,
        stable_label={"en": skill.name_en, "ru": skill.name_ru, "kk": skill.name_kk},
        kind=kind,
    )

    # The client decides what a call means: with DEMO_MODE it answers from the
    # recorded files and opens no connection, with a key it asks the model, and
    # with neither it returns nothing and the templated wording stands. So the
    # AI path is the default here - it degrades on its own, and `use_llm=False`
    # is for callers that want the templates whatever is configured.
    builder = explain_gap if use_llm is False else explain_gap_with_ai
    result = builder(gap, split, asked_by=asked_by, lang=lang)

    explanation = result.data["explanation"]
    return {
        **explanation.model_dump(mode="json"),
        "warnings": [w.model_dump(mode="json") for w in result.warnings],
    }


def _label_for(total: int) -> str:
    from app.ai.scoring import SHIFTING_FROM, STABLE_FROM

    if total >= STABLE_FROM:
        return "stable"
    return "shifting" if total >= SHIFTING_FROM else "volatile"


def GAP_STATUS(value: str) -> GapStatus:
    from app.services._bridge import GAP_STATUS_FROM_DB

    return GAP_STATUS_FROM_DB.get(value, GapStatus.TO_ADD)
