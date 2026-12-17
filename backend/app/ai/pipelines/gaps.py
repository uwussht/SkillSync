"""Skill gaps and the changes proposed to close them.

This is the engine behind the review screen. Its contract with the methodist:

  * a gap exists only where real, verified evidence says so;
  * a suggestion carries the whole chain — quote -> skill -> missing outcome -> change;
  * nothing here changes the syllabus. Every suggestion starts PENDING.

The model is used, optionally, to word a topic title and an outcome well. If it is
unavailable the templates below produce the same structure in the chosen language, so
the demo never depends on the network.
"""
from __future__ import annotations

from collections import Counter
from datetime import date

from app.ai.normalize.dedupe import counted, unique_employers
from app.ai.normalize.skills import get_registry
from app.ai.pipelines.coverage import best_module_for, modules_covering
from app.ai.schemas import (
    CompanyRequest,
    Compensation,
    Evidence,
    GapStatus,
    Lang,
    Level,
    MentorReview,
    Module,
    SkillGap,
    Suggestion,
    SuggestionKind,
    Syllabus,
    TestTask,
    Vacancy,
    Warning_,
)
from app.ai.scoring import IN_DEMAND_MIN_EMPLOYERS, confidence_for_skill

MAX_EVIDENCE_PER_GAP = 6

# Hours a new topic needs, by the level employers ask for.
HOURS_BY_LEVEL = {Level.BEGINNER: 8.0, Level.MIDDLE: 14.0, Level.SENIOR: 20.0}

# A topic may never be cut below this share of its original hours.
MIN_REMAINING_SHARE = 0.5
HOURS_STEP = 2.0


# ----------------------------------------------------------------- gap analysis


def _recommended_level(vacancies: list[Vacancy], skill_key: str) -> Level:
    """The level employers ask for most often; middle when they do not say."""
    votes = Counter()
    for vacancy in vacancies:
        for mention in vacancy.skills:
            if mention.canonical != skill_key:
                continue
            level = mention.level or vacancy.required_level
            if level:
                votes[level] += 1
    if not votes:
        return Level.MIDDLE
    return votes.most_common(1)[0][0]


def _evidence_for(
    skill_key: str,
    vacancies: list[Vacancy],
    reviews: list[MentorReview],
    requests: list[CompanyRequest] | None = None,
) -> list[Evidence]:
    """Verified quotes only, at most one per employer, newest first."""
    items: list[Evidence] = []
    seen_employers: set[str] = set()
    ordered = sorted(
        vacancies, key=lambda v: (v.posted_at is None, -(v.posted_at.toordinal() if v.posted_at else 0))
    )
    for vacancy in ordered:
        key = vacancy.employer_key or vacancy.employer
        if key in seen_employers:
            continue
        for mention in vacancy.skills:
            if mention.canonical == skill_key and mention.quote and mention.quote.verified:
                items.append(Evidence(skill=skill_key, quote=mention.quote))
                seen_employers.add(key)
                break
    for review in reviews:
        for mention in review.skills:
            if mention.canonical == skill_key and mention.quote and mention.quote.verified:
                items.append(
                    Evidence(
                        skill=skill_key,
                        quote=mention.quote,
                        note="Подтверждено наставником",
                    )
                )
                break
    for request in requests or []:
        for mention in request.skills:
            if mention.canonical == skill_key and mention.quote and mention.quote.verified:
                items.append(
                    Evidence(
                        skill=skill_key,
                        quote=mention.quote,
                        note="Запрос компании",
                    )
                )
                break
    return items[:MAX_EVIDENCE_PER_GAP]


def analyze_gaps(
    syllabus: Syllabus,
    vacancies: list[Vacancy],
    mentor_reviews: list[MentorReview] | None = None,
    test_tasks: list[TestTask] | None = None,
    exclusions: dict[str, tuple[GapStatus, str]] | None = None,
    *,
    requests: list[CompanyRequest] | None = None,
    today: date | None = None,
) -> list[SkillGap]:
    """Compare employer demand against what the syllabus teaches.

    `exclusions` carries the methodist's own decisions: skill_key -> (status, reason).
    An excluded skill is never silently dropped; it keeps its evidence and its reason.

    `requests` are companies asking directly. A request is one company's voice, so it
    never makes a skill in demand on its own - `unique_employers` still counts adverts
    only - but a skill that nobody advertised and a company asked for by name is still
    a gap, and leaving it out was how the one company-internal skill in the sample fell
    off the decision screen entirely.
    """
    mentor_reviews = mentor_reviews or []
    test_tasks = test_tasks or []
    exclusions = exclusions or {}
    requests = requests or []
    registry = get_registry()
    usable = counted(vacancies)

    skill_keys: set[str] = set()
    for vacancy in usable:
        skill_keys.update(m.canonical for m in vacancy.skills if m.canonical)
    for review in mentor_reviews:
        skill_keys.update(m.canonical for m in review.skills if m.canonical)
    for task in test_tasks:
        if task.skill_key:
            skill_keys.add(task.skill_key)
    for request in requests:
        skill_keys.update(m.canonical for m in request.skills if m.canonical)
        skill_keys.update(s.stable_core for s in request.splits if s.stable_core)

    gaps: list[SkillGap] = []
    for skill_key in sorted(skill_keys):
        asking = [
            v for v in usable if any(m.canonical == skill_key for m in v.skills)
        ]
        employers = unique_employers(asking)
        confirming = [
            r for r in mentor_reviews if any(m.canonical == skill_key for m in r.skills)
        ]
        tasks = [t for t in test_tasks if t.skill_key == skill_key]
        covering = modules_covering(skill_key, syllabus)

        if skill_key in exclusions:
            status, reason = exclusions[skill_key]
        elif covering:
            status, reason = GapStatus.COVERED, None
        else:
            status, reason = GapStatus.TO_ADD, None

        levels = Counter()
        for vacancy in asking:
            for mention in vacancy.skills:
                if mention.canonical == skill_key and mention.level:
                    levels[mention.level.value] += 1

        gaps.append(
            SkillGap(
                skill_key=skill_key,
                label=registry.labels(skill_key),
                status=status,
                unique_employers=len(employers),
                vacancy_ids=[v.id for v in asking],
                mentor_ids=[r.id for r in confirming],
                test_task_ids=[t.id for t in tasks],
                recommended_level=_recommended_level(asking, skill_key),
                levels_requested=dict(levels),
                covered_by_module_ids=covering,
                evidence=_evidence_for(skill_key, asking, confirming, requests),
                confidence=confidence_for_skill(
                    skill_key, vacancies, mentor_reviews, today=today
                ),
                exclusion_reason=reason,
                in_demand=len(employers) >= IN_DEMAND_MIN_EMPLOYERS,
            )
        )

    gaps.sort(
        key=lambda g: (
            g.status is not GapStatus.TO_ADD,
            -g.unique_employers,
            -g.confidence.total,
        )
    )
    return gaps


# -------------------------------------------------------------------- wording


TOPIC_TEMPLATE = {
    Lang.RU: "{skill}: практикум на учебном стенде",
    Lang.KK: "{skill}: оқу стендіндегі практикум",
    Lang.EN: "{skill}: hands-on practical",
}
OUTCOME_TEMPLATE = {
    Lang.RU: "Выполняет задачи по направлению «{skill}» на уровне {level} "
             "и обосновывает принятые решения",
    Lang.KK: "«{skill}» бағыты бойынша тапсырмаларды {level} деңгейінде орындайды "
             "және шешімдерін негіздейді",
    Lang.EN: "Performs {skill} tasks at {level} level and justifies the decisions taken",
}
LEVEL_WORD = {
    Lang.RU: {Level.BEGINNER: "начальном", Level.MIDDLE: "среднем", Level.SENIOR: "продвинутом"},
    Lang.KK: {Level.BEGINNER: "бастапқы", Level.MIDDLE: "орта", Level.SENIOR: "жоғары"},
    Lang.EN: {Level.BEGINNER: "beginner", Level.MIDDLE: "middle", Level.SENIOR: "senior"},
}
RATIONALE_TEMPLATE = {
    Lang.RU: "{n} работодателей требуют навык «{skill}», но в программе нет ни одной "
             "темы по нему.{mentors}{recency} Уверенность: {total} ({label}).",
    Lang.KK: "{n} жұмыс беруші «{skill}» дағдысын талап етеді, бірақ бағдарламада "
             "бұл бойынша тақырып жоқ.{mentors}{recency} Сенімділік: {total} ({label}).",
    Lang.EN: "{n} employers require «{skill}», but the programme has no topic on it."
             "{mentors}{recency} Confidence: {total} ({label}).",
}
MENTORS_CLAUSE = {
    Lang.RU: " Подтверждено наставниками ({k}).",
    Lang.KK: " Тәлімгерлермен расталған ({k}).",
    Lang.EN: " Confirmed by {k} mentor review(s).",
}
RECENCY_CLAUSE = {
    Lang.RU: " Самая свежая вакансия — {d} дн. назад.",
    Lang.KK: " Ең соңғы вакансия — {d} күн бұрын.",
    Lang.EN: " Newest vacancy posted {d} days ago.",
}
COMPENSATION_REASON = {
    Lang.RU: "Сокращено для компенсации новых часов. Тема не закреплена методистом.",
    Lang.KK: "Жаңа сағаттарды өтеу үшін қысқартылды. Тақырыпты методист бекітпеген.",
    Lang.EN: "Shortened to compensate the added hours. Topic is not locked.",
}


def _rationale(gap: SkillGap, lang: Lang) -> str:
    mentors = (
        MENTORS_CLAUSE[lang].format(k=len(gap.mentor_ids)) if gap.mentor_ids else ""
    )
    age = gap.confidence.newest_posting_age_days
    recency = RECENCY_CLAUSE[lang].format(d=age) if age is not None else ""
    return RATIONALE_TEMPLATE[lang].format(
        n=gap.unique_employers,
        skill=gap.label.get(lang.value, gap.skill_key),
        mentors=mentors,
        recency=recency,
        total=gap.confidence.total,
        label=gap.confidence.label.value,
    )


# ------------------------------------------------------------------- hours


def plan_compensations(
    module: Module, hours_needed: float, lang: Lang
) -> tuple[list[Compensation], list[Warning_]]:
    """Find hours for a new topic inside the module, never touching locked topics."""
    if hours_needed <= 0:
        return [], []
    movable = [
        t for t in module.topics if not t.locked and not t.is_new and t.hours > 0
    ]
    available = sum(t.hours * (1 - MIN_REMAINING_SHARE) for t in movable)
    warnings: list[Warning_] = []
    if not movable:
        return [], [
            Warning_(
                code="hours_overflow",
                severity="warning",
                message=(
                    f"Модуль «{module.title}»: все темы закреплены методистом, "
                    f"+{hours_needed:g} ч. увеличат общий объём модуля."
                ),
            )
        ]

    compensations: list[Compensation] = []
    remaining = hours_needed
    total_movable = sum(t.hours for t in movable)
    for topic in sorted(movable, key=lambda t: -t.hours):
        if remaining <= 0:
            break
        share = topic.hours / total_movable
        cut = min(
            topic.hours * (1 - MIN_REMAINING_SHARE),
            max(HOURS_STEP, round(hours_needed * share / HOURS_STEP) * HOURS_STEP),
            remaining,
        )
        cut = round(cut / HOURS_STEP) * HOURS_STEP
        if cut <= 0:
            continue
        compensations.append(
            Compensation(
                module_id=module.id,
                topic_id=topic.id,
                topic_title=topic.title,
                hours_from=topic.hours,
                hours_to=topic.hours - cut,
                reason=COMPENSATION_REASON[lang],
            )
        )
        remaining -= cut

    if remaining > 0:
        warnings.append(
            Warning_(
                code="hours_overflow",
                severity="warning",
                message=(
                    f"Не хватает {remaining:g} ч. внутри модуля «{module.title}» — "
                    "общий объём вырастет. Закреплённые темы не сокращались."
                ),
            )
        )
    return compensations, warnings


def prerequisite_warnings(
    skill_key: str, syllabus: Syllabus, target: Module, lang: Lang
) -> list[Warning_]:
    registry = get_registry()
    skill = registry.skills.get(skill_key)
    if not skill or not skill.prerequisites:
        return []
    order = {m.id: m.order for m in syllabus.modules}
    warnings: list[Warning_] = []
    for prerequisite in skill.prerequisites:
        covering = modules_covering(prerequisite, syllabus)
        name = registry.label(prerequisite, lang)
        if not covering:
            warnings.append(
                Warning_(
                    code="prerequisite_missing",
                    severity="warning",
                    message=f"Навык опирается на «{name}», которого нет в программе.",
                )
            )
        elif min(order.get(m, 0) for m in covering) > target.order:
            warnings.append(
                Warning_(
                    code="prerequisite_later",
                    severity="warning",
                    message=f"«{name}» изучается позже — проверьте порядок модулей.",
                )
            )
    return warnings


# --------------------------------------------------------------- suggestions


def suggest_changes(
    syllabus: Syllabus,
    gaps: list[SkillGap],
    *,
    lang: Lang = Lang.RU,
    only_in_demand: bool = True,
) -> list[Suggestion]:
    """One topic suggestion and one outcome suggestion per uncovered skill.

    Both start PENDING. The topic suggestion carries the hours and the compensations;
    the outcome suggestion carries the missing learning outcome, so the methodist can
    accept the outcome wording and still reject the hours, or the reverse.
    """
    registry = get_registry()
    suggestions: list[Suggestion] = []
    for gap in gaps:
        if gap.status is not GapStatus.TO_ADD:
            continue
        if only_in_demand and not gap.in_demand:
            continue
        module = best_module_for(gap.skill_key, syllabus)
        if module is None:
            continue

        skill_label = gap.label.get(lang.value) or registry.label(gap.skill_key, lang)
        level = gap.recommended_level or Level.MIDDLE
        hours = HOURS_BY_LEVEL[level]
        topic_title = TOPIC_TEMPLATE[lang].format(skill=skill_label)
        outcome_text = OUTCOME_TEMPLATE[lang].format(
            skill=skill_label, level=LEVEL_WORD[lang][level]
        )
        rationale = _rationale(gap, lang)
        compensations, warnings = plan_compensations(module, hours, lang)
        warnings = warnings + prerequisite_warnings(
            gap.skill_key, syllabus, module, lang
        )

        suggestions.append(
            Suggestion(
                id=f"sg-{gap.skill_key}-topic",
                kind=SuggestionKind.ADD_TOPIC,
                module_id=module.id,
                skill_key=gap.skill_key,
                title=topic_title,
                before=None,
                after=f"{topic_title} — {hours:g} ч.",
                rationale=rationale,
                hours_delta=hours,
                level=level,
                evidence=gap.evidence,
                confidence=gap.confidence,
                compensations=compensations,
                warnings=warnings,
                lang=lang,
            )
        )
        suggestions.append(
            Suggestion(
                id=f"sg-{gap.skill_key}-outcome",
                kind=SuggestionKind.ADD_OUTCOME,
                module_id=module.id,
                skill_key=gap.skill_key,
                title=outcome_text,
                before=None,
                after=outcome_text,
                rationale=rationale,
                hours_delta=0,
                level=level,
                evidence=gap.evidence,
                confidence=gap.confidence,
                lang=lang,
            )
        )
    return suggestions
