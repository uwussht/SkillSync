# -*- coding: utf-8 -*-
"""What to do about one skill, once its type is known.

The methodist's own table is the specification:

| Type                | Example                                  | Where it goes        |
| ------------------- | ---------------------------------------- | -------------------- |
| Stable              | Reading electrical diagrams, PLC diagnostics | Syllabus         |
| Changing            | A specific PLC model or software version | Short course         |
| Company-specific    | One company's internal system             | Training at that company |
| Unclear             | A new skill seen in one vacancy           | Watch list           |

The type is the AI's only say here: `services/stability.py` asks the model to
split a skill into its lasting and its changing part and to say which of the
four types it is, verifies the quote, and lets the methodist correct both. The
score and the route are then computed in `app/ai/scoring.py`.

This module is the step after that: the route turned into something the
methodist can act on, on steps 4-6 of the flow.

* **Stable -> syllabus.** The study plan is already there: `services/gaps.py`
  has built the gap, the suggested topic, its hours, its learning outcomes and
  the lesson plan per level, and `routers/gaps.py` turns them into a change
  proposal the methodist approves on step 6. This module finds that work and
  points at it, rather than proposing a second, parallel change.
* **Changing -> short course.** The courses come from the college's own
  catalogue (`services/course_catalog.py`, the delivered workbook), matched in
  code, each with the words it matched on. When nothing in the catalogue fits,
  the honest answer is "nothing fits, write one" - with the hours a short course
  of that level takes, which `app/ai/pipelines/courses.py` already settles.
* **Company-specific -> training at that company.** The companies are the ones
  whose adverts and requests mention the skill, named from the evidence.
* **Unclear -> watch list.** With what is missing said plainly - how many
  employers, how many months, whether anyone has answered the future-need
  question - so the methodist knows what would settle it.

Nothing here calls the model, and nothing here changes the syllabus. It reads
what the other services have computed and arranges it as one answer per skill.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from app.ai.pipelines.courses import COURSE_HOURS
from app.ai.schemas import Level
from app.ai.scoring import IN_DEMAND_MIN_EMPLOYERS, WATCH_LIST_BELOW

from ..models import (
    ChangeProposal,
    Module,
    Skill,
    SkillClassification,
    SkillGap,
    StabilityScore,
    Syllabus,
)
from . import stability, stability_config as cfg
from .course_catalog import SkillTerms, load_catalog, match_courses

#: How long before a watch-list skill is looked at again.
RECHECK_DAYS = 90
MAX_COURSES = 5
MAX_ALIASES = 8

#: Which action belongs to which route. The route comes from the score; this is
#: only the name of the panel the screen draws.
ACTION_FOR_ROUTE = {
    "syllabus": "study_plan",
    "short_course": "courses",
    "company_training": "company_training",
    "watch_list": "watch",
}


# --------------------------------------------------------------------------- #
# The wordings a skill is known by
# --------------------------------------------------------------------------- #
def skill_terms(skill: Skill, classification: SkillClassification | None,
                *, level: str | None = None) -> SkillTerms:
    """Everything this skill is called, split into the lasting and the changing.

    The stable part leads, because it is what a course has to cover; the
    aliases follow, because an advert's wording ("ladder logic") is often the
    one a course title uses while the dictionary label is not.
    """
    core: list[str] = []
    if classification and (classification.stable_part or "").strip():
        core.append(classification.stable_part.strip())
    for name in (skill.name_ru, skill.name_en, skill.name_kk):
        if name and name not in core:
            core.append(name)
    for alias in (skill.aliases or [])[:MAX_ALIASES]:
        if alias and alias not in core:
            core.append(alias)

    product: list[str] = []
    if classification and (classification.changing_part or "").strip():
        product.append(classification.changing_part.strip())
    return SkillTerms(core=core, product=product, level=level)


# --------------------------------------------------------------------------- #
# The four actions
# --------------------------------------------------------------------------- #
def _study_plan_action(db: Session, skill: Skill, syllabus: Syllabus | None) -> dict:
    """Where this stable skill goes in the programme, and what is already proposed."""
    action: dict = {
        "kind": "study_plan",
        "headline_key": "plan.study_plan_headline",
        "gap_id": None,
        "gap_status": None,
        "module": None,
        "topic_title": None,
        "level": None,
        "hours": None,
        "outcomes": [],
        "proposal": None,
        "next_step_key": "plan.next_add_to_syllabus",
    }
    if syllabus is None:
        action["next_step_key"] = "plan.next_no_syllabus"
        return action

    gap = (db.query(SkillGap)
           .filter(SkillGap.syllabus_id == syllabus.id, SkillGap.skill_id == skill.id)
           .one_or_none())
    if gap is None:
        action["next_step_key"] = "plan.next_run_analysis"
        return action

    action["gap_id"] = gap.id
    action["gap_status"] = gap.status
    module = db.get(Module, gap.module_id) if gap.module_id else None
    if module is not None:
        action["module"] = {"id": module.id, "code": module.code, "title": module.title}

    analysis = gap.analysis or {}
    level = gap.chosen_level or gap.recommended_level
    action["level"] = level
    action["topic_title"] = analysis.get("suggested_topic_title")
    action["rationale"] = analysis.get("rationale")
    level_plan = (analysis.get("levels") or {}).get(level or "", {})
    theory = level_plan.get("theory_hours") or 0
    practice = level_plan.get("practice_hours") or 0
    if theory or practice:
        action["hours"] = {"theory": theory, "practice": practice,
                           "total": round(theory + practice, 1)}
    outcome = level_plan.get("learning_outcome")
    if outcome:
        action["outcomes"] = [outcome]
    action["steps"] = level_plan.get("lesson_plan") or []

    proposal = (db.query(ChangeProposal)
                .filter(ChangeProposal.syllabus_id == syllabus.id,
                        ChangeProposal.gap_id == gap.id)
                .order_by(ChangeProposal.id.desc())
                .first())
    if proposal is not None:
        action["proposal"] = {"id": proposal.id, "kind": proposal.kind,
                              "title": proposal.title, "status": proposal.status}
        action["next_step_key"] = (
            "plan.next_already_approved" if proposal.status == "accepted"
            else "plan.next_review_change"
        )
    elif gap.status == "covered":
        action["next_step_key"] = "plan.next_already_taught"
    return action


def _courses_action(skill: Skill, classification: SkillClassification | None,
                    level: str | None) -> dict:
    """Courses from the catalogue for the part of the skill that keeps moving."""
    catalog = load_catalog()
    terms = skill_terms(skill, classification, level=level)
    matches = match_courses(terms, limit=MAX_COURSES)
    hours = COURSE_HOURS.get(_level(level), COURSE_HOURS[Level.MIDDLE])
    return {
        "kind": "courses",
        "headline_key": "plan.courses_headline",
        "searched_for": {"core": terms.core[:1], "product": terms.product},
        "catalog": {"source_file": catalog.source_file, "count": catalog.count},
        "courses": [m.as_dict() for m in matches],
        "build_new": None if matches else {
            "hours": hours,
            "level": level or Level.MIDDLE.value,
            "title_key": "plan.build_course_title",
        },
        "next_step_key": ("plan.next_pick_course" if matches
                          else "plan.next_build_course" if catalog.count
                          else "plan.next_no_catalog"),
    }


def _company_action(signals: stability.Signals) -> dict:
    """Whose own system this is. Named from the evidence, never guessed."""
    companies: list[dict] = []
    seen: set[str] = set()
    for e in signals.evidence:
        if e.employer_key in seen or not e.employer:
            continue
        seen.add(e.employer_key)
        companies.append({"name": e.employer, "source": e.kind,
                          "date": e.date.isoformat() if e.date else None,
                          "quote": e.quote})
    return {
        "kind": "company_training",
        "headline_key": "plan.company_headline",
        "companies": companies,
        "next_step_key": "plan.next_company_training",
    }


def _watch_action(signals: stability.Signals, *, today: dt.date | None = None) -> dict:
    """Why it is not settled yet, and when to look again."""
    missing: list[dict] = []
    if signals.unique_employers < IN_DEMAND_MIN_EMPLOYERS:
        missing.append({"key": "plan.missing_employers",
                        "have": signals.unique_employers,
                        "need": IN_DEMAND_MIN_EMPLOYERS})
    if not signals.enough_history:
        missing.append({"key": "plan.missing_history",
                        "have": signals.history_months,
                        "need": cfg.MIN_HISTORY_MONTHS})
    elif signals.distinct_months < cfg.PERSISTENCE_MONTHS_FOR_FULL:
        missing.append({"key": "plan.missing_months",
                        "have": signals.distinct_months,
                        "need": cfg.PERSISTENCE_MONTHS_FOR_FULL})
    if signals.future_companies == 0:
        missing.append({"key": "plan.missing_future", "have": 0, "need": 1})
    if not missing and signals.total < WATCH_LIST_BELOW:
        missing.append({"key": "plan.missing_stability",
                        "have": signals.total, "need": WATCH_LIST_BELOW})
    base = today or dt.date.today()
    return {
        "kind": "watch",
        "headline_key": "plan.watch_headline",
        "missing": missing,
        "recheck_after": (base + dt.timedelta(days=RECHECK_DAYS)).isoformat(),
        "next_step_key": "plan.next_watch",
    }


def _level(level: str | None) -> Level:
    """The level as the AI layer spells it.

    The database stores "Middle", the AI layer's enum is "middle", and the
    workbook says "Intermediate". One of the three has to give way at each
    border; this is that border.
    """
    try:
        return Level((level or "").lower()) if level else Level.MIDDLE
    except ValueError:
        return Level.MIDDLE


# --------------------------------------------------------------------------- #
# One skill, end to end
# --------------------------------------------------------------------------- #
def plan_for_skill(db: Session, skill: Skill, *, language: str = "ru",
                   syllabus: Syllabus | None = None,
                   today: dt.date | None = None) -> dict:
    """Type -> route -> the one thing to do about it.

    The methodist's own decision wins over the suggestion: once they have
    decided a skill belongs in a short course, the panel shows courses, even
    though the score still recommends the syllabus. That is the point of the
    decision button - it would be strange to let them decide and then keep
    showing them the plan they rejected.
    """
    score = (db.query(StabilityScore)
             .filter(StabilityScore.skill_id == skill.id).one_or_none())
    if score is None:
        score = stability.score_skill(db, skill, today=today)
    classification = (db.query(SkillClassification)
                      .filter(SkillClassification.skill_id == skill.id).one_or_none())
    signals = stability.compute_signals(db, skill, today=today)

    route = score.decision or score.recommendation
    gap = None
    if syllabus is not None:
        gap = (db.query(SkillGap)
               .filter(SkillGap.syllabus_id == syllabus.id,
                       SkillGap.skill_id == skill.id).one_or_none())
    level = (gap.chosen_level or gap.recommended_level) if gap else None

    if route == "syllabus":
        action = _study_plan_action(db, skill, syllabus)
    elif route == "short_course":
        action = _courses_action(skill, classification, _level(level).value)
    elif route == "company_training":
        action = _company_action(signals)
    else:
        action = _watch_action(signals, today=today)

    return {
        "skill": {"id": skill.id, "key": skill.key,
                  "name": skill.localized(language) or skill.name_en},
        "skill_type": score.skill_type,
        "stable_part": classification.stable_part if classification else None,
        "changing_part": classification.changing_part if classification else None,
        "needs_review": bool(classification and classification.needs_review),
        "type_source": classification.source if classification else None,
        "total": score.total,
        "route": route,
        "recommendation": score.recommendation,
        "decision": score.decision,
        "decided": score.decision is not None,
        "why_key": f"plan.why_{route}",
        "action": action,
    }


def plans(db: Session, *, language: str = "ru", syllabus: Syllabus | None = None,
          today: dt.date | None = None) -> dict:
    """Every scored skill, grouped the way the screen reads: act first, watch last."""
    order = {"syllabus": 0, "short_course": 1, "company_training": 2, "watch_list": 3}
    items: list[dict] = []
    for score in db.query(StabilityScore).all():
        skill = db.get(Skill, score.skill_id)
        if skill is None:
            continue
        items.append(plan_for_skill(db, skill, language=language,
                                    syllabus=syllabus, today=today))
    items.sort(key=lambda p: (order.get(p["route"], 9), -p["total"], p["skill"]["name"]))
    counts = {route: sum(1 for p in items if p["route"] == route) for route in order}
    return {"items": items, "counts": counts,
            "catalog": {"source_file": load_catalog().source_file,
                        "count": load_catalog().count}}
