"""Skill levels, lesson plans and whether the hours are realistic.

For one skill the methodist sees all three levels side by side, with the hours each
would cost, what the student would be able to do, how it would be assessed, and what
would have to be true for it to work. The AI recommends one; the methodist picks.

The recommendation comes from what employers actually asked for — counted in code from
the vacancies, not guessed by the model.
"""
from __future__ import annotations

from collections import Counter

from app.ai.content import LEVEL_CASE, LEVEL_NAME, rubric
from app.ai.normalize.dedupe import counted
from app.ai.normalize.skills import get_registry
from app.ai.pipelines.coverage import best_module_for, modules_covering
from app.ai.pipelines.gaps import (
    HOURS_BY_LEVEL,
    MIN_REMAINING_SHARE,
    prerequisite_warnings,
)
from app.ai.pipelines.inclusivity import adaptations_for
from app.ai.schemas import (
    Lang,
    LessonPlan,
    LessonStep,
    Level,
    Module,
    Syllabus,
    Vacancy,
    Warning_,
)

# Share of the hours spent on theory. Practice grows with the level.
THEORY_SHARE = {Level.BEGINNER: 0.5, Level.MIDDLE: 0.4, Level.SENIOR: 0.3}
ASSESSMENT_HOURS = 2.0

LEVEL_ORDER = {Level.BEGINNER: 0, Level.MIDDLE: 1, Level.SENIOR: 2}


# ------------------------------------------------------------- level detection


def detect_levels(skill_key: str, vacancies: list[Vacancy]) -> Counter:
    """How many relevant, non-duplicate vacancies ask for each level."""
    votes: Counter = Counter()
    for vacancy in counted(vacancies):
        for mention in vacancy.skills:
            if mention.canonical != skill_key:
                continue
            level = mention.level or vacancy.required_level
            if level:
                votes[level] += 1
    return votes


def recommend_level(skill_key: str, vacancies: list[Vacancy]) -> tuple[Level, str]:
    """The level employers ask for most, and why. Middle when nobody says."""
    votes = detect_levels(skill_key, vacancies)
    if not votes:
        return Level.MIDDLE, "no_signal"
    top = max(votes.items(), key=lambda kv: (kv[1], -LEVEL_ORDER[kv[0]]))
    return top[0], "employer_demand"


# ------------------------------------------------------------------- hours


def movable_hours(module: Module) -> float:
    """Hours that could be freed inside a module without touching locked topics."""
    return sum(
        topic.hours * (1 - MIN_REMAINING_SHARE)
        for topic in module.topics
        if not topic.locked and not topic.is_new
    )


# ------------------------------------------------------------- lesson content


STEP_PLANS = {
    Level.BEGINNER: [
        ("theory", 0.5, {
            Lang.RU: "Назначение, устройство и типовые задачи: {skill}",
            Lang.KK: "Мақсаты, құрылымы және типтік міндеттері: {skill}",
            Lang.EN: "Purpose, parts and typical tasks: {skill}"}),
        ("practice", 0.35, {
            Lang.RU: "Практика по образцу на учебном стенде под руководством педагога",
            Lang.KK: "Оқытушының жетекшілігімен оқу стендінде үлгі бойынша практика",
            Lang.EN: "Guided practice at the training rig, following a worked example"}),
        ("assessment", 0.15, {
            Lang.RU: "Контрольное задание: выполнение типовой операции",
            Lang.KK: "Бақылау тапсырмасы: типтік операцияны орындау",
            Lang.EN: "Assessment: carry out a standard operation"}),
    ],
    Level.MIDDLE: [
        ("theory", 0.3, {
            Lang.RU: "Методика работы и разбор типовых отказов: {skill}",
            Lang.KK: "Жұмыс әдістемесі және типтік ақаулықтарды талдау: {skill}",
            Lang.EN: "Method of work and common failure modes: {skill}"}),
        ("theory", 0.1, {
            Lang.RU: "Демонстрация на стенде с разбором ошибок",
            Lang.KK: "Қателерді талдай отырып стендте көрсету",
            Lang.EN: "Demonstration at the rig with errors talked through"}),
        ("practice", 0.45, {
            Lang.RU: "Самостоятельная работа: поиск и устранение внесённой неисправности",
            Lang.KK: "Өздік жұмыс: енгізілген ақаулықты табу және жою",
            Lang.EN: "Independent work: find and clear an injected fault"}),
        ("assessment", 0.15, {
            Lang.RU: "Контрольное задание с обоснованием последовательности действий",
            Lang.KK: "Әрекет ретін негіздей отырып бақылау тапсырмасы",
            Lang.EN: "Assessment, with the sequence of actions justified"}),
    ],
    Level.SENIOR: [
        ("theory", 0.25, {
            Lang.RU: "Анализ отказов, методики и нормативные требования: {skill}",
            Lang.KK: "Ақаулықтарды талдау, әдістемелер және нормативтік талаптар: {skill}",
            Lang.EN: "Failure analysis, procedures and standards: {skill}"}),
        ("practice", 0.55, {
            Lang.RU: "Проектная работа: разработка методики для участка и её проверка",
            Lang.KK: "Жобалық жұмыс: учаске үшін әдістеме әзірлеу және оны тексеру",
            Lang.EN: "Project work: write a procedure for a section and validate it"}),
        ("assessment", 0.2, {
            Lang.RU: "Защита проекта с обоснованием решений",
            Lang.KK: "Шешімдерді негіздей отырып жобаны қорғау",
            Lang.EN: "Project defence, with decisions justified"}),
    ],
}

OUTCOME = {
    Level.BEGINNER: {
        Lang.RU: "Выполняет типовые операции по направлению «{skill}» под руководством "
                 "и соблюдает требования безопасности",
        Lang.KK: "«{skill}» бағыты бойынша типтік операцияларды жетекшілікпен орындайды "
                 "және қауіпсіздік талаптарын сақтайды",
        Lang.EN: "Carries out standard {skill} operations under supervision and "
                 "observes safety requirements",
    },
    Level.MIDDLE: {
        Lang.RU: "Самостоятельно решает задачи по направлению «{skill}», находит "
                 "причину отказа и обосновывает выбранный порядок действий",
        Lang.KK: "«{skill}» бағыты бойынша міндеттерді өз бетінше шешеді, ақаулық "
                 "себебін табады және әрекет ретін негіздейді",
        Lang.EN: "Solves {skill} tasks independently, finds the cause of a failure and "
                 "justifies the sequence of actions chosen",
    },
    Level.SENIOR: {
        Lang.RU: "Разрабатывает методику работ по направлению «{skill}» для участка и "
                 "оценивает её результативность",
        Lang.KK: "«{skill}» бағыты бойынша учаскеге арналған жұмыс әдістемесін "
                 "әзірлейді және оның нәтижелілігін бағалайды",
        Lang.EN: "Designs a working procedure for {skill} at section level and "
                 "evaluates how well it performs",
    },
}

ASSESSMENT = {
    Level.BEGINNER: {
        Lang.RU: "На учебном стенде выполнить типовую операцию по теме «{skill}», "
                 "назвать используемые приборы и меры безопасности.",
        Lang.KK: "Оқу стендінде «{skill}» тақырыбы бойынша типтік операцияны орындау, "
                 "қолданылатын аспаптар мен қауіпсіздік шараларын атау.",
        Lang.EN: "At the training rig, carry out a standard {skill} operation and name "
                 "the instruments used and the safety measures taken.",
    },
    Level.MIDDLE: {
        Lang.RU: "Найти и устранить неисправность, внесённую преподавателем, описать "
                 "последовательность действий и обосновать каждый шаг.",
        Lang.KK: "Оқытушы енгізген ақаулықты тауып, жою, әрекет ретін сипаттап, "
                 "әр қадамды негіздеу.",
        Lang.EN: "Find and clear a fault injected by the teacher, describe the sequence "
                 "of actions and justify each step.",
    },
    Level.SENIOR: {
        Lang.RU: "Разработать методику по теме «{skill}» для производственного участка, "
                 "защитить её и предложить способ проверки результативности.",
        Lang.KK: "«{skill}» тақырыбы бойынша өндірістік учаскеге арналған әдістеме "
                 "әзірлеп, оны қорғау және нәтижелілігін тексеру жолын ұсыну.",
        Lang.EN: "Design a procedure for {skill} for a production section, defend it and "
                 "propose a way to check that it works.",
    },
}

SENIOR_NOTE = {
    Lang.RU: "Продвинутый уровень обычно выносится в факультатив или углублённый "
             "модуль: он требует опыта, которого у студента ещё нет.",
    Lang.KK: "Жоғары деңгей әдетте факультатив немесе тереңдетілген модульге шығарылады: "
             "ол студентте әлі жоқ тәжірибені талап етеді.",
    Lang.EN: "Senior level is normally an elective or an advanced module: it needs "
             "experience the student does not have yet.",
}
HOURS_NOTE = {
    Lang.RU: "Уровню нужно {needed:g} ч., а внутри модуля «{module}» можно "
             "перераспределить только {available:g} ч. без закреплённых тем.",
    Lang.KK: "Деңгейге {needed:g} сағат қажет, ал «{module}» модулі ішінде бекітілген "
             "тақырыптарсыз тек {available:g} сағатты қайта бөлуге болады.",
    Lang.EN: "This level needs {needed:g} h, but only {available:g} h can be freed "
             "inside «{module}» without touching locked topics.",
}


def build_lesson_plan(
    skill_key: str,
    level: Level,
    module: Module,
    syllabus: Syllabus,
    *,
    lang: Lang = Lang.RU,
    recommended: bool = False,
) -> LessonPlan:
    """A full plan for one skill at one level, with its warnings and adaptations."""
    registry = get_registry()
    skill_label = registry.label(skill_key, lang)
    hours = HOURS_BY_LEVEL[level]

    steps: list[LessonStep] = []
    for order, (kind, share, text) in enumerate(STEP_PLANS[level], start=1):
        steps.append(
            LessonStep(
                order=order,
                title=text[lang].format(skill=skill_label),
                hours=round(hours * share, 1),
                kind=kind,
            )
        )
    theory = round(sum(s.hours for s in steps if s.kind == "theory"), 1)
    practice = round(sum(s.hours for s in steps if s.kind != "theory"), 1)

    warnings: list[Warning_] = []
    available = movable_hours(module)
    if hours > available:
        warnings.append(
            Warning_(
                code="hours_unrealistic",
                severity="warning",
                message=HOURS_NOTE[lang].format(
                    needed=hours, module=module.title, available=available
                ),
            )
        )
    warnings += prerequisite_warnings(skill_key, syllabus, module, lang)
    if level is Level.SENIOR:
        warnings.append(
            Warning_(code="senior_elective", severity="info", message=SENIOR_NOTE[lang])
        )

    skill = registry.skills.get(skill_key)
    prerequisites = [
        registry.label(key, lang) for key in (skill.prerequisites if skill else [])
    ]

    return LessonPlan(
        skill_key=skill_key,
        level=level,
        lang=lang,
        outcome=OUTCOME[level][lang].format(skill=skill_label),
        steps=steps,
        hours_theory=theory,
        hours_practice=practice,
        assessment_task=ASSESSMENT[level][lang].format(skill=skill_label),
        rubric=rubric(lang),
        prerequisites=prerequisites,
        adaptations=adaptations_for(lang),
        warnings=warnings,
        is_elective=level is Level.SENIOR,
        recommended=recommended,
    )


def build_level_options(
    skill_key: str,
    syllabus: Syllabus,
    vacancies: list[Vacancy],
    *,
    lang: Lang = Lang.RU,
    module: Module | None = None,
) -> list[LessonPlan]:
    """All three levels for one skill, exactly one of them marked as recommended."""
    target = module or best_module_for(skill_key, syllabus)
    if target is None:
        return []
    recommended, _reason = recommend_level(skill_key, vacancies)
    return [
        build_lesson_plan(
            skill_key, level, target, syllabus,
            lang=lang, recommended=level is recommended,
        )
        for level in (Level.BEGINNER, Level.MIDDLE, Level.SENIOR)
    ]


def level_summary(plans: list[LessonPlan]) -> dict:
    """Small helper for the UI: which level is recommended and what each costs."""
    return {
        "recommended": next(
            (p.level.value for p in plans if p.recommended), None
        ),
        "hours": {
            p.level.value: round(p.hours_theory + p.hours_practice, 1) for p in plans
        },
        "blocked": [
            p.level.value
            for p in plans
            if any(w.severity == "blocker" for w in p.warnings)
        ],
    }
