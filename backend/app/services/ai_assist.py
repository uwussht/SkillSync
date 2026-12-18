# -*- coding: utf-8 -*-
"""The API side of "Ask AI" on the review screen.

The model is asked for two things and nothing else: the wording of the
explanation behind a proposal, and the wording of the proposal itself. Every
number, every quote, every score and the decision stay where they were computed.
Nothing here writes to the database - the answer is a suggestion the methodist
can take or leave, exactly like the proposal it talks about.

With DEMO_MODE on, `app.ai.llm` answers from the recorded files and never opens a
connection; with no key and no recording the templated wording stands and a
warning says so.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.pipelines.enrich import enrich_suggestion
from app.ai.schemas import (
    ConfidenceBreakdown,
    Evidence as AIEvidence,
    Lang,
    Level,
    Quote,
    SourceType,
    Suggestion,
    SuggestionKind,
)
from app.models import ChangeProposal, Module, SkillGap, Syllabus
from app.services.explain import explain
from app.services.gaps import build_evidence

_KIND = {
    "add_topic": SuggestionKind.ADD_TOPIC,
    "add_outcome": SuggestionKind.ADD_OUTCOME,
    "edit_topic": SuggestionKind.EDIT_TOPIC,
    "remove_topic": SuggestionKind.REMOVE_TOPIC,
    "change_hours": SuggestionKind.REALLOCATE_HOURS,
    "add_assessment": SuggestionKind.ADD_ASSESSMENT,
}

_LEVEL = {"beginner": Level.BEGINNER, "middle": Level.MIDDLE, "senior": Level.SENIOR}


def _lang(language: str) -> Lang:
    return Lang(language if language in {l.value for l in Lang} else "ru")


def _as_suggestion(proposal: ChangeProposal, evidence: dict) -> Suggestion:
    """The stored row, in the shape the wording pipeline expects.

    Only verified quotes travel: `build_evidence` has already dropped any quote
    that does not occur word for word in its source, so the model never sees one
    nobody checked.
    """
    payload = proposal.payload or {}
    quotes = [
        AIEvidence(
            skill=(evidence.get("skill") or {}).get("key", ""),
            quote=Quote(
                text=q["quote"],
                lang=Lang(q.get("language") or "ru"),
                source_type=SourceType.VACANCY,
                source_id=str(q.get("vacancy_id") or ""),
                employer=q.get("employer"),
                verified=True,
            ),
        )
        for q in (evidence.get("quotes") or [])[:5]
    ]
    confidence = evidence.get("confidence") or {}
    return Suggestion(
        id=str(proposal.id),
        kind=_KIND.get(proposal.kind, SuggestionKind.ADD_TOPIC),
        module_id=str(proposal.module_id or payload.get("module_code") or ""),
        skill_key=(evidence.get("skill") or {}).get("key"),
        title=proposal.title or payload.get("topic_title", ""),
        rationale=proposal.rationale or "",
        hours_delta=float(payload.get("hours") or 0),
        level=_LEVEL.get((proposal.level or "").lower()),
        evidence=quotes,
        confidence=ConfidenceBreakdown(**{
            k: v for k, v in confidence.items()
            if k in ConfidenceBreakdown.model_fields
        }),
        lang=_lang(payload.get("language") or "ru"),
    )


def ask_about_change(db: Session, syllabus: Syllabus, proposal: ChangeProposal, *,
                     language: str = "ru") -> dict:
    """What the model may offer for one proposal: wording, and only wording.

    Returns the explanation (always present, templated unless the model's wording
    passed the guards) and, when the model answered usably, a suggested rewording
    of the proposal's own title, outcome and rationale. The suggestion is not
    saved: the methodist applies it through the ordinary edit, or ignores it.
    """
    lang = _lang(language)
    gap_row = db.get(SkillGap, proposal.gap_id) if proposal.gap_id else None

    explanation: dict = {}
    evidence: dict = {}
    if gap_row is not None and gap_row.syllabus_id == syllabus.id:
        evidence = build_evidence(db, syllabus, gap_row.skill)
        explanation = explain(db, syllabus, gap_row, language=lang.value, use_llm=True)

    module = db.get(Module, proposal.module_id) if proposal.module_id else None
    suggestion = _as_suggestion(proposal, evidence)
    reworded, meta, warnings = enrich_suggestion(
        suggestion,
        None,
        lang=lang,
        module_title=(module.title if module else (proposal.payload or {}).get("module_code", "")),
    )

    wording: dict | None = None
    if reworded.title != suggestion.title or reworded.rationale != suggestion.rationale:
        wording = {
            "topic_title": reworded.title,
            "rationale": reworded.rationale,
        }

    return {
        "explanation": explanation,
        "wording": wording,
        "warnings": ([w.model_dump(mode="json") for w in warnings]
                     + list(explanation.get("warnings") or [])),
        "meta": {
            "model": meta.model,
            "demo_mode": meta.demo_mode,
            "cache_hit": meta.cache_hit,
            "error": meta.error,
        },
    }
