# -*- coding: utf-8 -*-
"""Teacher recommendations.

Scored on skill fit, level, language and free hours only. Gender, age,
ethnicity and disability are not stored and never used.
The methodist makes the final assignment; this only ranks and explains.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import Module, Skill, Teacher
from .levels import LEVEL_ORDER

W_SKILL = 50
W_LEVEL = 20
W_LANGUAGE = 15
W_HOURS = 15

FORBIDDEN_FIELDS = ("gender", "age", "ethnicity", "nationality", "disability")


@dataclass
class Recommendation:
    teacher: Teacher
    score: float
    reasons: list[str]
    warnings: list[str]
    matched_skills: list[str]
    free_hours: int

    def as_dict(self, lang: str = "ru") -> dict:
        return {
            "teacher_id": self.teacher.id,
            "name": self.teacher.name,
            "score": round(self.score, 1),
            "skill_level": self.teacher.skill_level,
            "languages": self.teacher.languages,
            "max_hours": self.teacher.max_hours,
            "assigned_hours": self.teacher.assigned_hours,
            "free_hours": self.free_hours,
            "matched_skills": self.matched_skills,
            "reasons": self.reasons,
            "warnings": self.warnings,
        }


def module_skill_keys(db: Session, module: Module) -> list[str]:
    keys = [t.skill_key for t in module.topics if t.skill_key]
    if keys:
        return sorted(set(keys))
    from .skills import skill_mentioned_in
    text = " ".join([module.title] + [t.title for t in module.topics])
    return sorted({s.key for s in db.query(Skill).all() if skill_mentioned_in(text, s)})


def required_level(module: Module) -> str:
    levels = [o.level for o in module.outcomes if o.level in LEVEL_ORDER]
    if not levels:
        return "Middle"
    return max(levels, key=lambda l: LEVEL_ORDER[l])


def recommend(
    db: Session,
    module: Module,
    *,
    language: str | None = None,
    limit: int = 3,
) -> dict:
    """Top-N teachers for a module, each with a reason."""
    needed = module_skill_keys(db, module)
    level = required_level(module)
    hours_needed = module.total_hours
    teachers = db.query(Teacher).all()

    results: list[Recommendation] = []
    for t in teachers:
        t_skills = set(t.skills or [])
        matched = sorted(t_skills & set(needed))
        skill_fit = (len(matched) / len(needed)) if needed else 0.0
        level_fit = 1.0 if LEVEL_ORDER.get(t.skill_level, 0) >= LEVEL_ORDER.get(level, 1) else 0.4
        lang_fit = 1.0 if (not language or language in (t.languages or [])) else 0.0
        free = max(0, (t.max_hours or 0) - (t.assigned_hours or 0))
        hours_fit = min(free / hours_needed, 1.0) if hours_needed else 1.0

        score = (W_SKILL * skill_fit + W_LEVEL * level_fit
                 + W_LANGUAGE * lang_fit + W_HOURS * hours_fit)

        reasons, warnings = [], []
        if matched:
            reasons.append(f"Совпадение навыков: {', '.join(matched)} "
                           f"({len(matched)} из {len(needed)})")
        else:
            reasons.append("Нет совпадений по навыкам модуля")
        reasons.append(f"Уровень {t.skill_level} при требуемом {level}")
        if language:
            reasons.append(
                f"Язык преподавания {language}: "
                + ("есть" if lang_fit else "нет в профиле")
            )
        reasons.append(f"Свободных часов: {free} из {t.max_hours}")

        if free < hours_needed:
            warnings.append(
                f"Перегрузка: модулю нужно {hours_needed} ч, свободно {free} ч"
            )
        if LEVEL_ORDER.get(t.skill_level, 0) < LEVEL_ORDER.get(level, 1):
            warnings.append(f"Уровень ниже требуемого ({t.skill_level} < {level})")
        if language and not lang_fit:
            warnings.append(f"В профиле нет языка {language}")

        results.append(Recommendation(t, score, reasons, warnings, matched, free))

    results.sort(key=lambda r: (-r.score, r.teacher.name))
    top = [r for r in results[:limit]]
    nobody_fits = not any(r.matched_skills for r in results)

    return {
        "module_id": module.id,
        "module_title": module.title,
        "required_skills": needed,
        "required_level": level,
        "hours_needed": hours_needed,
        "language": language,
        "recommendations": [r.as_dict() for r in top],
        "teacher_training_needed": nobody_fits,
        "note": ("Никто из преподавателей не владеет навыками модуля — "
                 "требуется обучение преподавателей" if nobody_fits else None),
        "decision_by": "methodist",
    }


def assign(db: Session, module: Module, teacher: Teacher, hours: int) -> dict:
    """Record the methodist's assignment; warn on overload but do not block."""
    from ..models import Assignment

    existing = [a for a in module.assignments if a.teacher_id == teacher.id]
    if existing:
        a = existing[0]
        teacher.assigned_hours = max(0, (teacher.assigned_hours or 0) - (a.hours or 0))
        a.hours = hours
    else:
        a = Assignment(module_id=module.id, teacher_id=teacher.id, hours=hours)
        db.add(a)
    teacher.assigned_hours = (teacher.assigned_hours or 0) + hours
    db.commit()
    overload = teacher.assigned_hours > (teacher.max_hours or 0)
    return {
        "module_id": module.id,
        "teacher_id": teacher.id,
        "hours": hours,
        "assigned_hours": teacher.assigned_hours,
        "max_hours": teacher.max_hours,
        "overload": overload,
        "warning": (f"Превышение нагрузки на "
                    f"{teacher.assigned_hours - (teacher.max_hours or 0)} ч"
                    if overload else None),
    }
