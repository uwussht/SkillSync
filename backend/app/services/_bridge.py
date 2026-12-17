# -*- coding: utf-8 -*-
"""ORM rows -> `app.ai.schemas` objects.

The rules and the numbers live in `app/ai`. This module is the only place that knows
how to express a database row in the shape those pure functions expect, so there is
one implementation of each rule and one translation into it.

Nothing here decides anything. If you find a threshold, a weight or a status rule in
this file, it is in the wrong file.
"""
from __future__ import annotations

from app.ai.schemas import (
    Coverage,
    Level,
    MentorReview as AIMentorReview,
    Quote,
    SkillGap as AISkillGap,
    SkillMention,
    SourceType,
    TestTask as AITestTask,
    Vacancy as AIVacancy,
)
from app.ai.schemas import GapStatus

from ..models import MentorReview, SkillGap, TestTask, Vacancy
from .text import employer_key

COVERAGE_FROM_DB = {
    "covered": Coverage.COVERED,
    "partly": Coverage.PARTLY,
    "not_covered": Coverage.NOT,
}
COVERAGE_TO_DB = {v: k for k, v in COVERAGE_FROM_DB.items()}

GAP_STATUS_FROM_DB = {
    "covered": GapStatus.COVERED,
    "to_add": GapStatus.TO_ADD,
    "learned_in_practice": GapStatus.LEARNED_IN_PRACTICE,
    "not_for_specialty": GapStatus.NOT_FOR_SPECIALTY,
}
GAP_STATUS_TO_DB = {v: k for k, v in GAP_STATUS_FROM_DB.items()}


def _level(value: str | None) -> Level | None:
    try:
        return Level(value) if value else None
    except ValueError:
        return None


def as_vacancy(row: Vacancy) -> AIVacancy:
    """One vacancy, with its skill mentions and its verified quotes."""
    skills: list[SkillMention] = []
    quotes: list[Quote] = []
    for vs in row.skills:
        key = vs.skill.key if vs.skill else None
        quote = None
        if vs.quote and vs.quote_verified:
            quote = Quote(
                text=vs.quote,
                source_type=SourceType.VACANCY,
                source_id=str(row.id),
                source_url=row.source_url,
                employer=row.employer,
                posted_at=row.date_posted,
                verified=True,          # the row only stores verified quotes
            )
            quotes.append(quote)
        skills.append(SkillMention(raw_text=vs.raw_name, canonical=key,
                                   level=_level(vs.level), quote=quote))
    return AIVacancy(
        id=str(row.id),
        title=row.title,
        employer=row.employer,
        employer_key=row.employer_key or employer_key(row.employer),
        region=row.region,
        posted_at=row.date_posted,
        source_url=row.source_url,
        raw_text=row.raw_text or "",
        is_sample=row.is_sample,
        skills=skills,
        quotes=quotes,
        tools=list(row.tools or []),
        certificates=list(row.certificates or []),
        required_level=_level(row.required_level),
        relevant=bool(row.relevant),
        relevance_reason=row.relevance_reason or "",
        duplicate_of=str(row.duplicate_of_id) if row.duplicate_of_id else None,
        excluded_reason=row.duplicate_reason,
    )


def as_mentor_review(row: MentorReview) -> AIMentorReview:
    skills = [
        SkillMention(raw_text=rs.raw_name,
                     canonical=rs.skill.key if rs.skill else None)
        for rs in row.skills
    ]
    return AIMentorReview(
        id=str(row.id),
        author=row.mentor_name,
        employer=row.employer,
        region=row.region,
        created_at=row.date,
        text=row.text,
        is_sample=row.is_sample,
        skills=skills,
    )


def as_skill_gap(row: SkillGap, *, unique_employers: int = 0) -> AISkillGap:
    """The gap as stored. `unique_employers` comes from the demand count."""
    skill = row.skill
    return AISkillGap(
        skill_key=skill.key if skill else str(row.skill_id),
        label={"en": skill.name_en, "ru": skill.name_ru, "kk": skill.name_kk}
        if skill else {},
        status=GAP_STATUS_FROM_DB.get(row.status, GapStatus.TO_ADD),
        unique_employers=unique_employers,
        recommended_level=_level(row.recommended_level),
        exclusion_reason=row.status_reason,
    )


def as_test_task(row: TestTask) -> AITestTask:
    """One test task. Attributes are read defensively: the readiness tests pass in a
    minimal stand-in that carries only an id, points and a status."""
    quote_text = getattr(row, "quote", None)
    quote = None
    if quote_text and getattr(row, "quote_verified", False):
        quote = Quote(text=quote_text, source_type=SourceType.EMPLOYER_TEST,
                      source_id=str(getattr(row, "test_id", "")), verified=True)
    skill = getattr(row, "skill", None)
    module_id = getattr(row, "module_id", None)
    return AITestTask(
        id=str(row.id),
        number=getattr(row, "number", 0),
        text=getattr(row, "text", ""),
        points=row.points,
        skill=getattr(row, "raw_skill", None),
        skill_key=skill.key if skill else None,
        level=_level(getattr(row, "level", None)),
        module_id=str(module_id) if module_id else None,
        quote=quote,
        coverage=COVERAGE_FROM_DB.get(row.status, Coverage.NOT),
        explanation=getattr(row, "explanation", "") or "",
        corrected_by_methodist=bool(getattr(row, "status_overridden", False)),
    )
