# -*- coding: utf-8 -*-
"""Skill levels, lesson plans and hours balance.

Level detection from employer demand is done in code (count of required_level
across counted vacancies); the lesson plan text comes from the LLM / demo cache.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import Module, Skill, Syllabus, Vacancy

LEVELS = ("Beginner", "Middle", "Senior")
LEVEL_ORDER = {lvl: i for i, lvl in enumerate(LEVELS)}

# Minimum hours a level realistically needs (demo heuristic, in code).
MIN_HOURS = {"Beginner": 8, "Middle": 16, "Senior": 28}

# A topic is never proposed to go below this, and never loses more than a third.
MIN_TOPIC_HOURS = 8


@dataclass
class LevelDemand:
    counts: dict[str, int]
    recommended: str
    employers_per_level: dict[str, int]

    def as_dict(self) -> dict:
        return {
            "counts": self.counts,
            "recommended": self.recommended,
            "employers_per_level": self.employers_per_level,
        }


def detect_level(db: Session, skill: Skill, vacancies: list[Vacancy]) -> LevelDemand:
    """What level employers ask for. Recommendation = most requested level."""
    from .text import employer_key

    counts: Counter[str] = Counter()
    employers: dict[str, set[str]] = {lvl: set() for lvl in LEVELS}
    for v in vacancies:
        for vs in v.skills:
            if vs.skill_id != skill.id:
                continue
            lvl = vs.level or v.required_level
            if lvl in LEVEL_ORDER:
                counts[lvl] += 1
                employers[lvl].add(employer_key(v.employer))
    if not counts:
        return LevelDemand({lvl: 0 for lvl in LEVELS}, "Beginner",
                           {lvl: 0 for lvl in LEVELS})
    recommended = max(LEVELS, key=lambda l: (counts[l], -LEVEL_ORDER[l]))
    return LevelDemand(
        {lvl: counts[lvl] for lvl in LEVELS},
        recommended,
        {lvl: len(employers[lvl]) for lvl in LEVELS},
    )


def level_warnings(
    *,
    level: str,
    added_hours: int,
    module: Module | None,
    prerequisite_skills: list[str],
    taught_skills: set[str],
) -> list[dict]:
    """Warn when a level does not fit the hours or the prerequisites."""
    warnings: list[dict] = []
    need = MIN_HOURS.get(level, 0)
    if added_hours and added_hours < need:
        warnings.append({
            "code": "hours_too_low",
            "severity": "warning",
            "level": level,
            "detail": {"planned_hours": added_hours, "minimum_hours": need},
        })
    missing = [s for s in prerequisite_skills if s not in taught_skills]
    if missing:
        warnings.append({
            "code": "missing_prerequisites",
            "severity": "warning",
            "level": level,
            "detail": {"missing": missing},
        })
    if level == "Senior":
        warnings.append({
            "code": "senior_should_be_elective",
            "severity": "info",
            "level": level,
            "detail": {"suggestion": "advanced_or_elective"},
        })
    return warnings


# --------------------------------------------------------------------------- #
# Hours balance
# --------------------------------------------------------------------------- #
def hours_balance(
    db: Session,
    syllabus: Syllabus,
    *,
    module_id: int | None,
    added_hours: int,
) -> dict:
    """If a module grows, propose what to shorten - never a locked topic."""
    module = db.get(Module, module_id) if module_id else None
    if module is None or added_hours <= 0:
        return {"needs_balancing": False, "added_hours": added_hours, "candidates": []}

    # Spread the reduction over the longest topics instead of gutting one of
    # them: at most a third of a topic's hours, never below MIN_TOPIC_HOURS,
    # and stop as soon as the added hours are covered.
    candidates = []
    remaining = added_hours
    for t in sorted(module.topics, key=lambda t: -(t.hours or 0)):
        if t.locked or remaining <= 0:
            continue
        hours = t.hours or 0
        headroom = max(0, hours - MIN_TOPIC_HOURS)
        share = min(headroom, hours // 3, remaining)
        if share > 0:
            candidates.append({
                "topic_id": t.id,
                "title": t.title,
                "current_hours": hours,
                "can_reduce_by": share,
                "hours_after": hours - share,
            })
            remaining -= share
    locked = [{"topic_id": t.id, "title": t.title} for t in module.topics if t.locked]
    total_available = sum(c["can_reduce_by"] for c in candidates)
    return {
        "needs_balancing": True,
        "module_id": module.id,
        "module_title": module.title,
        "current_hours": module.total_hours,
        "added_hours": added_hours,
        "projected_hours": module.total_hours + added_hours,
        "candidates": candidates,
        "locked_topics_excluded": locked,
        "enough_to_balance": total_available >= added_hours,
    }
