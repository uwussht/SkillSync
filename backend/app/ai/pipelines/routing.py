# -*- coding: utf-8 -*-
"""The decision the methodist sees: syllabus, course, or watch list.

This is the screen the jury should understand in ten seconds, so the pipeline
produces exactly what that screen needs, per skill, in one pass:

    what employers asked for       (the demanded wording, with its quotes)
    what lasts and what moves      (the split)
    how stable it is               (a score, with its parts)
    where it should go             (the route, with a sentence of reasoning)
    and then the artefact itself   (a syllabus change, or a course)

Nothing here invents a number: demand comes from the vacancy count, stability and
the route from `app/ai/scoring.py`, the course from `pipelines/courses.py`. The
model is not consulted at all - this runs offline, every time.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.ai.normalize.products import split_skill
from app.ai.pipelines.courses import recommend_course
from app.ai.pipelines.requests import request_employers
from app.ai.schemas import (
    CompanyRequest,
    CourseRecommendation,
    ExistingCourse,
    Evidence,
    GapStatus,
    Lang,
    Level,
    Route,
    SkillGap,
    SkillSplit,
    Vacancy,
)
from app.ai.scoring import route_for, stability_for_skill


@dataclass
class Decision:
    """One skill, from the ask to the artefact. What the decision screen renders."""

    gap: SkillGap
    split: SkillSplit
    course: CourseRecommendation | None = None
    asked_by: list[str] = field(default_factory=list)       # companies that wrote in
    evidence: list[Evidence] = field(default_factory=list)

    @property
    def route(self) -> Route:
        return self.gap.route.route if self.gap.route else Route.WATCH_LIST

    @property
    def reason(self) -> str:
        return self.gap.route.reason if self.gap.route else ""


def _demanded_wording(gap: SkillGap, vacancies: list[Vacancy],
                      requests: list[CompanyRequest]) -> str:
    """The words employers actually used, which is what carries the product name.

    The canonical label says "PLC programming"; the vacancy says "Siemens TIA Portal
    V18". Only the second can be split, so the split runs on the longest wording
    seen for this skill, preferring one that names a product.
    """
    wordings: list[str] = []
    for request in requests:
        for split in request.splits:
            if split.stable_core == gap.skill_key and split.changing:
                return split.raw_text
    for vacancy in vacancies:
        for mention in vacancy.skills:
            if mention.canonical == gap.skill_key:
                wordings.append(mention.raw_text)
                if mention.quote:
                    wordings.append(mention.quote.text)
    wordings.sort(key=len, reverse=True)
    for wording in wordings:
        if split_skill(wording, canonical=gap.skill_key).changing:
            return wording
    return wordings[0] if wordings else gap.label.get("ru", gap.skill_key)


def decide(
    gap: SkillGap,
    vacancies: list[Vacancy],
    *,
    requests: list[CompanyRequest] | None = None,
    courses: list[ExistingCourse] | None = None,
    lang: Lang = Lang.RU,
    today: date | None = None,
) -> Decision:
    """Split one gap, score its stability, route it, and prepare what it needs."""
    requests = requests or []
    courses = courses or []

    wording = _demanded_wording(gap, vacancies, requests)
    split = split_skill(wording, canonical=gap.skill_key)
    stability = stability_for_skill(split, vacancies, requests=requests,
                                    today=today, lang=lang)
    decision = route_for(
        split,
        stability,
        gap.confidence,
        core_covered=gap.status is GapStatus.COVERED,
        lang=lang,
    )

    gap.split = split
    gap.stability = stability
    gap.route = decision
    gap.request_ids = [
        r.id for r in requests
        if any(s.canonical == gap.skill_key for s in r.skills)
        or any(s.stable_core == gap.skill_key for s in r.splits)
    ]

    course = None
    if decision.route is Route.COURSE:
        course = recommend_course(
            split,
            courses,
            level=gap.recommended_level or Level.MIDDLE,
            lang=lang,
            employers=stability.unique_employers,
            stability=stability.total,
            evidence=gap.evidence[:3],
            today=today,
        )

    return Decision(
        gap=gap,
        split=split,
        course=course,
        asked_by=sorted(request_employers(requests, gap.skill_key)),
        evidence=gap.evidence[:3],
    )


def decide_all(
    gaps: list[SkillGap],
    vacancies: list[Vacancy],
    *,
    requests: list[CompanyRequest] | None = None,
    courses: list[ExistingCourse] | None = None,
    lang: Lang = Lang.RU,
    today: date | None = None,
) -> list[Decision]:
    """Every gap, routed. Sorted the way the screen reads: act first, watch last."""
    decisions = [
        decide(gap, vacancies, requests=requests, courses=courses, lang=lang, today=today)
        for gap in gaps
    ]
    # Act first, watch last. A company's own training sits between the two: there
    # is something to do about it, but not by us.
    order = {Route.SYLLABUS: 0, Route.COURSE: 1, Route.COMPANY_TRAINING: 2,
             Route.WATCH_LIST: 3}
    decisions.sort(
        key=lambda d: (
            order[d.route],
            d.gap.status is GapStatus.COVERED,   # what is missing comes first
            -d.gap.confidence.total,
            d.gap.skill_key,
        )
    )
    return decisions


def summary(decisions: list[Decision]) -> dict[str, int]:
    """How many of each route - the numbers on top of the screen."""
    return {
        route.value: sum(1 for d in decisions if d.route is route)
        for route in Route
    }
