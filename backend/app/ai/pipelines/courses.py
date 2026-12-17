# -*- coding: utf-8 -*-
"""Short courses for the part of a skill that will not hold still.

When a skill is in demand but tied to a product or a release, putting it in the
syllabus is the wrong move: the syllabus is slow to change and the product is not.
So the changing part becomes a short course - small on purpose, with the date it
should be re-checked written into it.

Two steps, in this order:

  1. `match_courses` - does something already exist? A course that covers the same
     skill at the same level, is current, and names the same product, is better
     than anything written from scratch. The comparison is shown, not hidden:
     what it covers, what it misses, and why it is or is not good enough.
  2. `build_course` - only when nothing fits. The outline is deterministic:
     sessions, hours, outcomes, a practical test with new tasks, and an assessment.

Everything here is templates and arithmetic. The model may later reword the title
and the rationale (pipelines/enrich.py), under the same guards as anywhere else.
"""
from __future__ import annotations

from datetime import date, timedelta

from app.ai.content import LEVEL_NAME
from app.ai.normalize.skills import get_registry, normalize_text
from app.ai.schemas import (
    CourseMatch,
    CourseOutline,
    CourseRecommendation,
    CourseSession,
    Evidence,
    ExistingCourse,
    Lang,
    Level,
    PracticeTask,
    PracticeTest,
    RubricRow,
    SkillKind,
    SkillSplit,
    Warning_,
)

# How long a course about a product stays believable before someone must look again.
FRESH_DAYS = 730                 # two years
COURSE_HOURS = {Level.BEGINNER: 16.0, Level.MIDDLE: 24.0, Level.SENIOR: 32.0}
SESSION_SHARES = (0.25, 0.35, 0.25, 0.15)   # intro, core practice, fault work, assessment
# How much of each session is theory. A product course is mostly hands on the rig.
THEORY_SHARES = (0.5, 0.2, 0.2, 0.0)
GOOD_ENOUGH = 70.0

COVERS_CORE = 50.0
COVERS_PRODUCT = 30.0
RIGHT_LEVEL = 10.0
IS_CURRENT = 10.0


TEXT: dict = {
    Lang.RU: {
        "title": "{product}: короткий курс",
        "subtitle": "Практический курс по изменяющейся части навыка «{core}»",
        "sessions": [
            "{product}: интерфейс, структура проекта",
            "{product}: типовые задачи на учебном стенде",
            "{product}: поиск и устранение неисправностей",
            "Зачёт: практическое задание",
        ],
        "outcomes": [
            "Ориентируется в интерфейсе и структуре проекта {product}",
            "Выполняет типовую задачу в {product} на учебном стенде",
            "Находит и устраняет неисправность, работая в {product}",
            "Выполняет практическое задание без подсказок",
        ],
        "assessment": "Практическое задание на учебном стенде: выполнение типовой задачи в {product} и защита решения.",
        "review": "Проверить актуальность при выходе новой версии {product} или через 12 месяцев.",
        "rationale": "Навык «{core}» запрашивают {n} работодателей, но запрос привязан к «{product}» (устойчивость {stability} из 100). Короткий курс можно переписать при смене версии, программу — нет.",
        "prereq": "Базовый навык «{core}» (из программы)",
        "task": "Задание {i}: выполните в {product} {what} и объясните порядок действий.",
        "what": ["настройку проекта", "загрузку программы в контроллер",
                 "онлайн-диагностику", "изменение параметра и проверку результата",
                 "сохранение и восстановление конфигурации"],
        "criterion": "Результат получен и объяснён",
        "excellent": "Задание выполнено полностью, порядок действий объяснён",
        "good": "Задание выполнено, объяснение неполное",
        "needs_work": "Задание не выполнено",
        "disclaimer": "Учебные задания написаны для курса. Это не задания работодателя.",
        "reuse": "Курс «{title}» закрывает навык — предлагаем использовать его.",
        "update": "Курс «{title}» близок, но {why} — предлагаем обновить его, а не писать новый.",
        "build": "Подходящего курса нет — предлагаем короткий курс на {hours} ч.",
        "covers_core": "закрывает базовый навык",
        "covers_product": "про тот же продукт",
        "wrong_version": "он про другую версию",
        "stale": "обновлялся {years} г. назад",
        "wrong_level": "рассчитан на другой уровень",
    },
    Lang.KK: {
        "title": "{product}: қысқа курс",
        "subtitle": "«{core}» дағдысының өзгермелі бөлігі бойынша практикалық курс",
        "sessions": [
            "{product}: интерфейс, жоба құрылымы",
            "{product}: оқу стендіндегі типтік тапсырмалар",
            "{product}: ақауларды іздеу және жою",
            "Сынақ: практикалық тапсырма",
        ],
        "outcomes": [
            "{product} интерфейсі мен жоба құрылымын біледі",
            "Оқу стендінде {product} ішінде типтік тапсырманы орындайды",
            "{product} ішінде жұмыс істей отырып ақауды тауып, жояды",
            "Практикалық тапсырманы өз бетінше орындайды",
        ],
        "assessment": "Оқу стендіндегі практикалық тапсырма: {product} ішінде типтік тапсырманы орындау және шешімді қорғау.",
        "review": "{product} жаңа нұсқасы шыққанда немесе 12 айдан кейін өзектілігін тексеру.",
        "rationale": "«{core}» дағдысын {n} жұмыс беруші сұрайды, бірақ сұраныс «{product}» өніміне байланған (тұрақтылық 100-ден {stability}). Қысқа курсты нұсқа ауысқанда қайта жазуға болады, бағдарламаны — жоқ.",
        "prereq": "Негізгі «{core}» дағдысы (бағдарламадан)",
        "task": "{i}-тапсырма: {product} ішінде {what} орындаңыз және әрекет тәртібін түсіндіріңіз.",
        "what": ["жобаны баптауды", "бағдарламаны контроллерге жүктеуді",
                 "онлайн диагностиканы", "параметрді өзгертіп, нәтижені тексеруді",
                 "конфигурацияны сақтау мен қалпына келтіруді"],
        "criterion": "Нәтиже алынды және түсіндірілді",
        "excellent": "Тапсырма толық орындалды, әрекет тәртібі түсіндірілді",
        "good": "Тапсырма орындалды, түсіндірме толық емес",
        "needs_work": "Тапсырма орындалмады",
        "disclaimer": "Оқу тапсырмалары курс үшін жазылған. Бұл жұмыс берушінің тапсырмалары емес.",
        "reuse": "«{title}» курсы дағдыны жабады — соны пайдалануды ұсынамыз.",
        "update": "«{title}» курсы жақын, бірақ {why} — жаңасын жазбай, соны жаңартуды ұсынамыз.",
        "build": "Қолайлы курс жоқ — {hours} сағаттық қысқа курс ұсынамыз.",
        "covers_core": "негізгі дағдыны жабады",
        "covers_product": "сол өнім туралы",
        "wrong_version": "басқа нұсқа туралы",
        "stale": "{years} жыл бұрын жаңартылған",
        "wrong_level": "басқа деңгейге арналған",
    },
    Lang.EN: {
        "title": "{product}: short course",
        "subtitle": "Hands-on course for the changing part of \u00ab{core}\u00bb",
        "sessions": [
            "{product}: interface and project structure",
            "{product}: routine tasks on the training rig",
            "{product}: finding and fixing faults",
            "Assessment: practical task",
        ],
        "outcomes": [
            "Finds their way around the {product} interface and project structure",
            "Completes a routine task in {product} on the training rig",
            "Locates and clears a fault while working in {product}",
            "Completes the practical task unaided",
        ],
        "assessment": "Practical task on the training rig: complete a routine job in {product} and talk through the solution.",
        "review": "Check this is still current when a new {product} release ships, or in 12 months.",
        "rationale": "\u00ab{core}\u00bb is asked for by {n} employers, but the ask is tied to \u00ab{product}\u00bb (stability {stability} of 100). A short course can be rewritten when the release moves; a programme cannot.",
        "prereq": "The stable core \u00ab{core}\u00bb (from the programme)",
        "task": "Task {i}: in {product}, {what}, and explain the steps you took.",
        "what": ["set up the project", "download the program to the controller",
                 "run online diagnostics", "change a parameter and verify the result",
                 "save and restore the configuration"],
        "criterion": "Result achieved and explained",
        "excellent": "Task completed in full, steps explained",
        "good": "Task completed, explanation incomplete",
        "needs_work": "Task not completed",
        "disclaimer": "These tasks were written for the course. They are not the employer's tasks.",
        "reuse": "\u00ab{title}\u00bb already covers this - use it.",
        "update": "\u00ab{title}\u00bb is close, but {why} - update it rather than writing a new one.",
        "build": "Nothing suitable exists - a short course of {hours} h is proposed.",
        "covers_core": "covers the stable core",
        "covers_product": "about the same product",
        "wrong_version": "it is about a different release",
        "stale": "last updated {years} years ago",
        "wrong_level": "written for a different level",
    },
}


def _product_name(split: SkillSplit) -> str:
    return split.changing or split.product or split.raw_text


def match_courses(
    courses: list[ExistingCourse],
    split: SkillSplit,
    *,
    level: Level = Level.MIDDLE,
    today: date | None = None,
    lang: Lang = Lang.RU,
) -> list[CourseMatch]:
    """Rank what already exists against what this skill needs."""
    today = today or date.today()
    words = TEXT[lang]
    registry = get_registry()
    product = normalize_text(split.product or "")
    version = normalize_text(split.version or "")
    core_label = split.stable_label.get(lang.value, split.stable_core)

    matches: list[CourseMatch] = []
    for course in courses:
        covers: list[str] = []
        missing: list[str] = []
        score = 0.0
        wrong_version = False
        stale = False

        if split.stable_core in course.skills:
            score += COVERS_CORE
            covers.append(words["covers_core"])
        else:
            missing.append(core_label)

        title = normalize_text(course.title)
        if product and product in title:
            score += COVERS_PRODUCT
            covers.append(words["covers_product"])
            if version and version not in title:
                missing.append(words["wrong_version"])
                wrong_version = True
        elif product:
            missing.append(_product_name(split))

        if course.level is None or course.level == level:
            score += RIGHT_LEVEL
        else:
            missing.append(words["wrong_level"])

        age_days = (today - course.updated_at).days if course.updated_at else None
        if age_days is not None and age_days <= FRESH_DAYS:
            score += IS_CURRENT
        elif age_days is not None:
            missing.append(words["stale"].format(years=max(1, round(age_days / 365))))
            stale = True

        # Points alone do not make a course good enough. A course about the wrong
        # release, or one nobody has touched in years, is exactly what this product
        # exists to catch - however well it scores on everything else.
        good = score >= GOOD_ENOUGH and not wrong_version and not stale
        reason = (
            words["reuse"].format(title=course.title)
            if good
            else words["update"].format(title=course.title, why=", ".join(missing))
            if score >= COVERS_CORE
            else ""
        )
        matches.append(
            CourseMatch(
                course=course,
                score=round(score, 1),
                covers=covers,
                missing=missing,
                reason=reason,
                good_enough=good,
            )
        )

    matches.sort(key=lambda m: (-m.score, m.course.id))
    return matches


def build_practical_test(
    split: SkillSplit, *, level: Level = Level.MIDDLE, lang: Lang = Lang.RU, count: int = 3
) -> PracticeTest:
    """New tasks for the course's own assessment. Never a copy of anyone else's test."""
    words = TEXT[lang]
    product = _product_name(split)
    tasks = [
        PracticeTask(
            id=f"pt-{split.stable_core}-{i + 1}",
            number=i + 1,
            text=words["task"].format(i=i + 1, product=product, what=words["what"][i]),
            skill_key=split.stable_core,
            level=level,
            points=1,
            rubric=[
                RubricRow(
                    criterion=words["criterion"],
                    weight=1,
                    excellent=words["excellent"],
                    good=words["good"],
                    needs_work=words["needs_work"],
                )
            ],
        )
        for i in range(min(count, len(words["what"])))
    ]
    return PracticeTest(
        id=f"practice-{split.stable_core}",
        title=words["title"].format(product=product),
        lang=lang,
        tasks=tasks,
        disclaimer=words["disclaimer"],
    )


def build_course(
    split: SkillSplit,
    *,
    level: Level = Level.MIDDLE,
    lang: Lang = Lang.RU,
    employers: int = 0,
    stability: float = 0,
    evidence: list[Evidence] | None = None,
    today: date | None = None,
) -> CourseOutline:
    """A short course for the changing part of one skill."""
    words = TEXT[lang]
    today = today or date.today()
    product = _product_name(split)
    core_label = split.stable_label.get(lang.value, split.stable_core)
    hours_total = COURSE_HOURS[level]

    sessions: list[CourseSession] = []
    for i, (title, outcome, share, theory_share) in enumerate(
        zip(words["sessions"], words["outcomes"], SESSION_SHARES, THEORY_SHARES)
    ):
        hours = round(hours_total * share, 1)
        practice = round(hours * (1 - theory_share), 1)
        sessions.append(
            CourseSession(
                id=f"cs{i + 1}",
                number=i + 1,
                title=title.format(product=product),
                hours=hours,
                theory_hours=round(hours - practice, 1),
                practice_hours=practice,
                outcome=outcome.format(product=product),
            )
        )

    warnings: list[Warning_] = []
    if split.kind is SkillKind.GENERAL:
        warnings.append(
            Warning_(
                code="course_for_general_skill",
                severity="warning",
                message="Навык не привязан к продукту — проверьте, не место ли ему в программе."
                if lang is Lang.RU
                else "Dағды өнімге байланбаған — оның орны бағдарламада болуы мүмкін."
                if lang is Lang.KK
                else "This skill is not tied to a product - check whether it belongs in the programme instead.",
            )
        )

    return CourseOutline(
        id=f"course-{split.stable_core}",
        skill_key=split.stable_core,
        title=words["title"].format(product=product),
        subtitle=words["subtitle"].format(core=core_label),
        lang=lang,
        level=level,
        hours_total=sum(s.hours for s in sessions),
        sessions=sessions,
        prerequisites=[words["prereq"].format(core=core_label)],
        assessment=words["assessment"].format(product=product),
        practical_test=build_practical_test(split, level=level, lang=lang),
        rationale=words["rationale"].format(
            core=core_label, n=employers, product=product, stability=stability
        ),
        evidence=list(evidence or []),
        review_after=(today + timedelta(days=365)).isoformat(),
        warnings=warnings,
    )


def recommend_course(
    split: SkillSplit,
    courses: list[ExistingCourse],
    *,
    level: Level = Level.MIDDLE,
    lang: Lang = Lang.RU,
    employers: int = 0,
    stability: float = 0,
    evidence: list[Evidence] | None = None,
    today: date | None = None,
) -> CourseRecommendation:
    """Reuse, update or build - with the comparison shown either way."""
    words = TEXT[lang]
    matches = match_courses(courses, split, level=level, today=today, lang=lang)
    best = matches[0] if matches else None

    if best and best.good_enough:
        return CourseRecommendation(
            skill_key=split.stable_core, matches=matches, recommendation=best.reason
        )

    outline = build_course(
        split, level=level, lang=lang, employers=employers,
        stability=stability, evidence=evidence, today=today,
    )
    recommendation = (
        best.reason
        if best and best.reason
        else words["build"].format(hours=f"{outline.hours_total:g}")
    )
    return CourseRecommendation(
        skill_key=split.stable_core,
        matches=matches,
        build_new=outline,
        recommendation=recommendation,
    )
