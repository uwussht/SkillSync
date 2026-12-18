# -*- coding: utf-8 -*-
"""Skill-gap analysis: evidence -> gap -> suggested change.

Everything the methodist sees as a number is computed in scoring.py.
The LLM only supplies wording (lesson plans, outcomes, adaptations).
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    ChangeProposal,
    MentorReview,
    Module,
    Skill,
    SkillGap,
    Syllabus,
    TestTask,
    Topic,
    Vacancy,
)
from . import llm
from .ai_schemas import SkillPlan
from .levels import detect_level, hours_balance, level_warnings
from .scoring import (
    confidence_for_skill,
    counted_vacancies,
    in_demand_skill_ids,
    unique_employers_per_skill,
)
from .skills import skill_mentioned_in
from .vacancy_scope import filter_vacancies, scoped_vacancies, specialty_of

DEMO_DIR = Path(__file__).resolve().parent.parent / "seed" / "demo_ai"


# --------------------------------------------------------------------------- #
# Coverage
# --------------------------------------------------------------------------- #
def taught_skill_keys(db: Session, syllabus: Syllabus) -> set[str]:
    """Skills the syllabus already teaches: explicit topic tags + text match."""
    keys: set[str] = set()
    all_skills = list(db.scalars(select(Skill)))
    for module in syllabus.modules:
        for t in module.topics:
            if t.skill_key:
                keys.add(t.skill_key)
        text = " ".join(
            [module.title]
            + [t.title for t in module.topics]
            + [o.text for o in module.outcomes]
        )
        for sk in all_skills:
            if skill_mentioned_in(text, sk):
                keys.add(sk.key)
    return keys


def covering_module(db: Session, syllabus: Syllabus, skill: Skill) -> Module | None:
    for module in syllabus.modules:
        for t in module.topics:
            if t.skill_key == skill.key:
                return module
    for module in syllabus.modules:
        text = " ".join([module.title] + [t.title for t in module.topics])
        if skill_mentioned_in(text, skill):
            return module
    return None


def best_module_for(db: Session, syllabus: Syllabus, skill: Skill,
                    suggested_code: str | None) -> Module | None:
    if suggested_code:
        for m in syllabus.modules:
            if m.code == suggested_code:
                return m
    # same category as an existing tagged topic
    for m in syllabus.modules:
        for t in m.topics:
            if t.skill_key and skill.category:
                other = db.scalar(select(Skill).where(Skill.key == t.skill_key))
                if other is not None and other.category == skill.category:
                    return m
    return syllabus.modules[-1] if syllabus.modules else None


# --------------------------------------------------------------------------- #
# Evidence for the "Why?" button
# --------------------------------------------------------------------------- #
def build_evidence(db: Session, syllabus: Syllabus, skill: Skill, *,
                   vacancies: list[Vacancy] | None = None,
                   region: str | None = None,
                   occupation_code: str | None = None) -> dict:
    """quotes -> skill -> missing outcome -> change."""
    vacancies = (counted_vacancies(db) if vacancies is None else vacancies)
    supporting = [v for v in vacancies if any(vs.skill_id == skill.id for vs in v.skills)]
    quotes = []
    for v in supporting:
        for vs in v.skills:
            if vs.skill_id == skill.id and vs.quote and vs.quote_verified:
                quotes.append({
                    "type": "vacancy",
                    "vacancy_id": v.id,
                    "employer": v.employer,
                    "title": v.title,
                    "date_posted": v.date_posted.isoformat() if v.date_posted else None,
                    "source_url": v.source_url,
                    "language": vs.quote_language or v.language,
                    "quote": vs.quote,          # original language, never translated
                    "level": vs.level,
                })
    mentor_quotes = []
    for r in db.query(MentorReview).all():
        hit = [rs for rs in r.skills if rs.skill_id == skill.id and rs.quote_verified and rs.quote]
        if hit:
            mentor_quotes.append({
                "type": "mentor_review",
                "review_id": r.id,
                "mentor": r.mentor_name,
                "employer": r.employer,
                "date": r.date.isoformat() if r.date else None,
                "language": r.language,
                "quote": hit[0].quote,
            })
    test_quotes = []
    for t in db.query(TestTask).filter(TestTask.skill_id == skill.id).all():
        if t.quote and t.quote_verified:
            test_quotes.append({
                "type": "employer_test",
                "test_id": t.test_id,
                "company": t.test.company,
                "task_number": t.number,
                "level": t.level,
                "status": t.status,
                "quote": t.quote,
                "note_key": "tests.one_test_note",
            })

    employers = unique_employers_per_skill(db, vacancies).get(skill.id, set())
    confidence = confidence_for_skill(db, skill, vacancies=vacancies)
    scoped_rows = filter_vacancies(
        db, db.query(Vacancy).all(), region=region,
        occupation_code=occupation_code,
    )
    duplicates_excluded = [
        {"vacancy_id": v.id, "employer": v.employer, "reason": v.duplicate_reason}
        for v in scoped_rows if v.duplicate_of_id is not None
        if any(vs.skill_id == skill.id for vs in v.skills)
    ]

    covered_by = covering_module(db, syllabus, skill)
    missing_outcome = None
    if covered_by is None:
        missing_outcome = {
            # `detail` stays for callers that have no translations; the UI
            # shows `detail_key` so the sentence follows the chosen language.
            "detail": "no learning outcome in the syllabus covers this skill",
            "detail_key": "why.no_outcome",
            "skill_key": skill.key,
        }

    return {
        "skill": {"id": skill.id, "key": skill.key, "name_en": skill.name_en,
                  "name_ru": skill.name_ru, "name_kk": skill.name_kk},
        "quotes": quotes,
        "mentor_quotes": mentor_quotes,
        "test_quotes": test_quotes,
        "unique_employers": len(employers),
        "employer_names": sorted({v.employer for v in supporting}),
        "vacancies_counted": len(supporting),
        "duplicates_excluded": duplicates_excluded,
        "confidence": confidence.as_dict(),
        "missing_outcome": missing_outcome,
        "covered_by_module": (
            {"id": covered_by.id, "code": covered_by.code, "title": covered_by.title}
            if covered_by else None
        ),
    }


# --------------------------------------------------------------------------- #
# Lesson plans from the AI (or the demo cache)
# --------------------------------------------------------------------------- #
def skill_plan(db: Session, skill: Skill, *, language: str = "ru") -> tuple[SkillPlan, str]:
    task = f"lesson_plan__{skill.key}"
    if not (DEMO_DIR / f"{task}.json").exists():
        raw = llm.demo_answer("lesson_plan__default")
        if raw is not None:
            text = json.dumps(raw, ensure_ascii=False)
            text = text.replace("{{skill}}", skill.key).replace(
                "{{skill_name}}", skill.localized(language)
            )
            return SkillPlan.model_validate(json.loads(text)), "demo"
    prompt = (
        f"Suggest lesson plans for the skill '{skill.name_en}' "
        f"({skill.name_ru} / {skill.name_kk}) for a college syllabus. "
        f"Write all wording in language code '{language}'. "
        "Give one plan per level (Beginner, Middle, Senior) with a learning "
        "outcome, lesson plan steps, theory and practice hours, an assessment "
        "task, a grading rubric, prerequisite skills and adaptations for "
        "students with visual, hearing, mobility and learning needs keeping the "
        "same learning outcome."
    )
    return llm.ask(task, SkillPlan, prompt=prompt)


# --------------------------------------------------------------------------- #
# Analysis entry point
# --------------------------------------------------------------------------- #
def analyze(db: Session, syllabus: Syllabus, *, language: str = "ru",
            region: str | None = None,
            occupation_code: str | None = None) -> dict:
    """(Re)build skill gaps and pending change proposals for a syllabus.

    Methodist decisions are preserved: gaps with status_overridden keep their
    status, and proposals already accepted/rejected are left alone.
    """
    vacancies = scoped_vacancies(
        db, region=region, occupation_code=occupation_code,
        specialty=specialty_of(syllabus),
    )
    demand = in_demand_skill_ids(db, vacancies)
    taught = taught_skill_keys(db, syllabus)

    existing_gaps = {
        g.skill_id: g
        for g in db.query(SkillGap).filter(SkillGap.syllabus_id == syllabus.id).all()
    }
    decided_proposals = {
        p.gap_id for p in db.query(ChangeProposal).filter(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.status != "pending",
        ).all()
    }

    created, updated = 0, 0
    for skill_id in sorted(demand):
        skill = db.get(Skill, skill_id)
        if skill is None:
            continue
        module = covering_module(db, syllabus, skill)
        is_covered = skill.key in taught or module is not None

        gap = existing_gaps.get(skill_id)
        if gap is None:
            gap = SkillGap(syllabus_id=syllabus.id, skill_id=skill_id)
            db.add(gap)
            created += 1
        else:
            updated += 1

        if not gap.status_overridden:
            gap.status = "covered" if is_covered else "to_add"
            gap.status_reason = (
                f"Навык встречается в программе (модуль {module.code})" if module
                else "Навык требуют работодатели, но он отсутствует в программе"
            )
        gap.module_id = module.id if module else None

        demand_levels = detect_level(db, skill, vacancies)
        plan, source = skill_plan(db, skill, language=language)
        gap.recommended_level = plan.recommended_level or demand_levels.recommended
        if gap.chosen_level is None:
            gap.chosen_level = gap.recommended_level

        target_module = module or best_module_for(db, syllabus, skill, plan.suggested_module_code)
        level_plans = {lp.level: lp for lp in plan.levels}
        warnings_by_level = {}
        for lvl, lp in level_plans.items():
            added = (lp.theory_hours or 0) + (lp.practice_hours or 0)
            warnings_by_level[lvl] = level_warnings(
                level=lvl,
                added_hours=added,
                module=target_module,
                prerequisite_skills=lp.prerequisite_skills,
                taught_skills=taught,
            )
        gap.analysis = {
            "ai_source": source,
            "demand_levels": demand_levels.as_dict(),
            "rationale": plan.rationale,
            "suggested_topic_title": plan.suggested_topic_title,
            "levels": {lvl: lp.model_dump() for lvl, lp in level_plans.items()},
            "warnings": warnings_by_level,
        }
        db.flush()

        # proposal only for uncovered, undecided gaps
        if gap.status == "to_add" and gap.id not in decided_proposals:
            _upsert_proposal(
                db, syllabus, gap, skill, plan, target_module, taught,
                vacancies=vacancies, region=region,
                occupation_code=occupation_code,
            )

    db.commit()
    return {"gaps_created": created, "gaps_updated": updated,
            "in_demand_skills": len(demand), "language": language}


def _upsert_proposal(
    db: Session,
    syllabus: Syllabus,
    gap: SkillGap,
    skill: Skill,
    plan: SkillPlan,
    module: Module | None,
    taught: set[str],
    *,
    vacancies: list[Vacancy],
    region: str | None,
    occupation_code: str | None,
) -> ChangeProposal | None:
    if module is not None and module.locked:
        existing = db.scalar(
            select(ChangeProposal).where(
                ChangeProposal.syllabus_id == syllabus.id,
                ChangeProposal.gap_id == gap.id,
                ChangeProposal.status == "pending",
            )
        )
        if existing is not None:
            db.delete(existing)
        gap.status = "not_for_specialty"
        gap.status_reason = "Модуль защищён методом; изменения для него не предлагаются"
        db.flush()
        return None

    level = gap.chosen_level or plan.recommended_level
    lp = next((l for l in plan.levels if l.level == level), None)
    theory = lp.theory_hours if lp else 0
    practice = lp.practice_hours if lp else 0
    added = theory + practice

    existing = db.scalar(
        select(ChangeProposal).where(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.gap_id == gap.id,
            ChangeProposal.status == "pending",
        )
    )
    payload = {
        "module_id": module.id if module else None,
        "module_code": module.code if module else None,
        "topic_title": plan.suggested_topic_title or skill.name_ru,
        "hours": added,
        "theory_hours": theory,
        "practice_hours": practice,
        "learning_outcome": lp.learning_outcome if lp else "",
        "lesson_plan": lp.lesson_plan if lp else [],
        "assessment_task": lp.assessment_task if lp else "",
        "rubric": [r.model_dump() for r in lp.rubric] if lp else [],
        "adaptations": [a.model_dump() for a in lp.adaptations] if lp else [],
        "skill_key": skill.key,
        "hours_balance": hours_balance(db, syllabus, module_id=module.id if module else None,
                                       added_hours=added),
        "warnings": (gap.analysis or {}).get("warnings", {}).get(level, []),
    }
    evidence = build_evidence(
        db, syllabus, skill, vacancies=vacancies,
        region=region, occupation_code=occupation_code,
    )
    title = f"Добавить тему «{payload['topic_title']}»"
    rationale = plan.rationale

    if existing:
        if not existing.edited:
            existing.payload = payload
            existing.original_payload = payload
            existing.title = title
            existing.rationale = rationale
            existing.level = level
        existing.evidence = evidence
        db.flush()
        return existing

    proposal = ChangeProposal(
        syllabus_id=syllabus.id, gap_id=gap.id, origin="vacancies",
        kind="add_topic", module_id=module.id if module else None,
        payload=payload, original_payload=payload, title=title,
        rationale=rationale, evidence=evidence, level=level, status="pending",
    )
    db.add(proposal)
    db.flush()
    return proposal
