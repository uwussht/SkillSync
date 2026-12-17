"""Employer tests: what a company actually asks a candidate, mapped onto the syllabus.

Three rules this module enforces in code, not in a prompt:

  * a test is processed only after the methodist confirms the company allowed its use;
  * readiness is arithmetic over coverage statuses — the model never produces a number;
  * a generated practice task is compared against the company's tasks and rejected if it
    is a near copy, so the college never redistributes the employer's material.

And one rule about evidence: a task proves a skill matters to *one* company. It is added
to the "Why?" chain, but it never raises the unique-employer count that decides whether a
skill is in demand.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.ai.normalize.skills import (
    _contains_tokens,
    _stem,
    best_match,
    get_registry,
)
from app.ai.pipelines.coverage import _skill_forms, best_module_for, modules_covering
from app.ai.pipelines.gaps import HOURS_BY_LEVEL, plan_compensations
from app.ai.schemas import (
    AIMeta,
    AIResult,
    Coverage,
    EmployerTest,
    Evidence,
    Lang,
    Level,
    Module,
    PracticeResult,
    PracticeTask,
    PracticeTest,
    Quote,
    RubricRow,
    SkillGap,
    SourceType,
    Suggestion,
    SuggestionKind,
    Syllabus,
    TestTask,
    Warning_,
)
from app.ai.scoring import projected_test_readiness, test_readiness
from app.ai.verify.quotes import verify_quote

LEVEL_ORDER = {Level.BEGINNER: 0, Level.MIDDLE: 1, Level.SENIOR: 2}

# A practice task this similar to a company task counts as a copy.
COPY_SIMILARITY = 0.55
COPY_SHARED_RUN = 40

# Coverage explanations are shown to the methodist, so they follow the chosen
# interface language. Quotes from the test itself are never translated.
EXPLAIN = {
    "unmatched": {
        Lang.RU: "Навык не удалось сопоставить со справочником — проверьте вручную.",
        Lang.KK: "Дағдыны анықтамалықпен салыстыру мүмкін болмады — қолмен тексеріңіз.",
        Lang.EN: "The skill could not be matched to the dictionary — please check it.",
    },
    "not_in_programme": {
        Lang.RU: "Навык «{skill}» не встречается ни в одном модуле программы.",
        Lang.KK: "«{skill}» дағдысы бағдарламаның бірде-бір модулінде кездеспейді.",
        Lang.EN: "«{skill}» does not appear in any module of the programme.",
    },
    "no_outcome": {
        Lang.RU: "Тема есть в модуле «{module}», но результат обучения по ней "
                 "не сформулирован — уровень подготовки не подтверждён.",
        Lang.KK: "Тақырып «{module}» модулінде бар, бірақ оқу нәтижесі "
                 "тұжырымдалмаған — дайындық деңгейі расталмаған.",
        Lang.EN: "The topic is in «{module}», but it has no learning outcome, so the "
                 "level taught is not confirmed.",
    },
    "level_ok": {
        Lang.RU: "Модуль «{module}» даёт этот навык на уровне «{taught}», "
                 "задание требует «{needed}».",
        Lang.KK: "«{module}» модулі бұл дағдыны «{taught}» деңгейінде береді, "
                 "тапсырма «{needed}» талап етеді.",
        Lang.EN: "«{module}» teaches this at «{taught}» level; the task needs "
                 "«{needed}».",
    },
    "level_short": {
        Lang.RU: "Модуль «{module}» даёт уровень «{taught}», "
                 "а задание требует «{needed}».",
        Lang.KK: "«{module}» модулі «{taught}» деңгейін береді, ал тапсырма "
                 "«{needed}» талап етеді.",
        Lang.EN: "«{module}» reaches «{taught}» level, but the task needs «{needed}».",
    },
    "weak": {
        Lang.RU: " Навык определён по одному признаку — проверьте сопоставление.",
        Lang.KK: " Дағды бір белгі бойынша анықталды — сәйкестікті тексеріңіз.",
        Lang.EN: " Matched on a single signal — please check this mapping.",
    },
}

PERMISSION_MESSAGE = (
    "Тест не обработан: методист не подтвердил разрешение компании на использование. "
    "Подтвердите разрешение при загрузке."
)


class PermissionNotConfirmed(RuntimeError):
    """Raised when a test is used without the company's permission confirmed."""


# ------------------------------------------------------------------- levels


_LEVEL_MARKERS = {
    Level.SENIOR: [
        "разработайте методику", "составьте план", "обоснуйте выбор", "оптимизируйте",
        "design a", "develop a procedure",
    ],
    Level.MIDDLE: [
        "составьте программу", "настройте", "выполните", "определите", "по коду",
        "опишите порядок поиска", "локализац", "prepare a", "configure",
    ],
    Level.BEGINNER: [
        "перечислите", "назовите", "что такое", "чем отличается", "заполните",
        "опишите содержание", "state the", "read the",
    ],
}


def guess_level(text: str) -> Level:
    """Crude but transparent: the verb a task opens with says what it demands.

    Used when the model is unavailable. The methodist can change any level in the UI.
    """
    lowered = (text or "").lower()
    for level in (Level.SENIOR, Level.MIDDLE, Level.BEGINNER):
        if any(marker in lowered for marker in _LEVEL_MARKERS[level]):
            return level
    return Level.MIDDLE


def taught_level(skill_key: str, module: Module) -> Level | None:
    """The highest level this module's outcomes claim for the skill."""
    forms = [_stem(f) for f in _skill_forms(skill_key)]
    best: Level | None = None
    for outcome in module.outcomes:
        if not outcome.level:
            continue
        haystack = _stem(outcome.text)
        if any(_contains_tokens(haystack, f) for f in forms if f):
            if best is None or LEVEL_ORDER[outcome.level] > LEVEL_ORDER[best]:
                best = outcome.level
    return best


# -------------------------------------------------------------- classification


def classify_task(
    task: TestTask, test: EmployerTest, syllabus: Syllabus, *, lang: Lang = Lang.RU
) -> TestTask:
    """Identify skill, level, module and coverage for one task. Code decides coverage."""
    if task.corrected_by_methodist:
        return task

    registry = get_registry()
    matched, match_score = best_match(task.text, registry)
    weak_match = 0 < match_score <= 1

    task.skill_key = matched
    task.skill = registry.label(matched, lang) if matched else None
    task.level = task.level or guess_level(task.text)

    check = verify_quote(task.text, test.raw_text or task.text)
    if check.ok:
        task.quote = Quote(
            text=check.matched_text or task.text,
            source_type=SourceType.EMPLOYER_TEST,
            source_id=test.id,
            employer=test.company,
            posted_at=test.taken_at,
            char_start=check.char_start,
            char_end=check.char_end,
            verified=True,
        )

    if not matched:
        task.coverage = Coverage.NOT
        task.explanation = EXPLAIN["unmatched"][lang]
        return task

    weak_note = EXPLAIN["weak"][lang] if weak_match else ""
    covering = modules_covering(matched, syllabus)
    if not covering:
        task.coverage = Coverage.NOT
        task.explanation = (
            EXPLAIN["not_in_programme"][lang].format(skill=task.skill) + weak_note
        )
        return task

    module = next(m for m in syllabus.modules if m.id == covering[0])
    task.module_id = module.id
    level_taught = taught_level(matched, module)
    if level_taught is None:
        task.coverage = Coverage.PARTLY
        task.explanation = (
            EXPLAIN["no_outcome"][lang].format(module=module.title) + weak_note
        )
    elif LEVEL_ORDER[level_taught] >= LEVEL_ORDER[task.level]:
        task.coverage = Coverage.COVERED
        task.explanation = (
            EXPLAIN["level_ok"][lang].format(
                module=module.title,
                taught=LEVEL_NAME[lang][level_taught],
                needed=LEVEL_NAME[lang][task.level],
            )
            + weak_note
        )
    else:
        task.coverage = Coverage.PARTLY
        task.explanation = (
            EXPLAIN["level_short"][lang].format(
                module=module.title,
                taught=LEVEL_NAME[lang][level_taught],
                needed=LEVEL_NAME[lang][task.level],
            )
            + weak_note
        )
    return task


def analyze_employer_test(
    test: EmployerTest, syllabus: Syllabus, *, lang: Lang = Lang.RU
) -> AIResult:
    """Classify every task and compute readiness. Refuses an unconfirmed test."""
    if not test.permission_confirmed:
        return AIResult(
            ok=False,
            meta=AIMeta(error="permission_not_confirmed"),
            data=None,
            warnings=[
                Warning_(
                    code="permission_not_confirmed",
                    severity="blocker",
                    message=PERMISSION_MESSAGE,
                )
            ],
        )

    for task in test.tasks:
        classify_task(task, test, syllabus, lang=lang)

    readiness = test_readiness(test.tasks)
    counts = {
        status.value: sum(1 for t in test.tasks if t.coverage is status)
        for status in Coverage
    }
    return AIResult(
        ok=True,
        meta=AIMeta(model="dictionary-fallback"),
        data={"test": test, "readiness": readiness, "counts": counts},
    )


def set_task_coverage(test: EmployerTest, task_id: str, coverage: Coverage,
                      explanation: str | None = None) -> TestTask:
    """The methodist's correction wins and is remembered."""
    task = next(t for t in test.tasks if t.id == task_id)
    task.coverage = coverage
    task.corrected_by_methodist = True
    if explanation is not None:
        task.explanation = explanation
    return task


# ---------------------------------------------------------------- evidence


def test_evidence(test: EmployerTest, skill_key: str) -> list[Evidence]:
    """Verified task quotes for one skill, labelled as single-company evidence."""
    return [
        Evidence(
            skill=skill_key,
            quote=task.quote,
            note=(
                f"Задание {task.number} входного теста компании {test.company}. "
                "Один тест одной компании не делает навык востребованным."
            ),
        )
        for task in test.tasks
        if task.skill_key == skill_key and task.quote and task.quote.verified
    ]


def attach_test_evidence(gaps: list[SkillGap], test: EmployerTest) -> list[SkillGap]:
    """Add test evidence to the "Why?" chain without touching employer counts."""
    for gap in gaps:
        extra = test_evidence(test, gap.skill_key)
        if not extra:
            continue
        before = gap.unique_employers
        gap.evidence = gap.evidence + extra
        gap.test_task_ids = sorted(
            {*gap.test_task_ids, *(t.id for t in test.tasks if t.skill_key == gap.skill_key)}
        )
        assert gap.unique_employers == before  # demand comes from vacancies only
    return gaps


# -------------------------------------------------------------- suggestions


SUGGESTION_TITLE = {
    Lang.RU: "{skill}: довести до уровня «{level}» (входной тест {company})",
    Lang.KK: "{skill}: «{level}» деңгейіне жеткізу ({company} кіру тесті)",
    Lang.EN: "{skill}: raise to {level} level ({company} entry test)",
}
SUGGESTION_RATIONALE = {
    Lang.RU: "{n} {tasks_word} теста ({points:g} из {total:g} баллов) требуют навык "
             "«{skill}», программа закрывает его не полностью. {detail}",
    Lang.KK: "Тесттің {n} тапсырмасы ({total:g} баллдың {points:g}-ы) «{skill}» "
             "дағдысын талап етеді, бағдарлама оны толық қамтымайды. {detail}",
    Lang.EN: "{n} test {tasks_word} ({points:g} of {total:g} points) need «{skill}», "
             "which the programme does not fully cover. {detail}",
}
LEVEL_NAME = {
    Lang.RU: {Level.BEGINNER: "начальный", Level.MIDDLE: "средний",
              Level.SENIOR: "продвинутый"},
    Lang.KK: {Level.BEGINNER: "бастапқы", Level.MIDDLE: "орта", Level.SENIOR: "жоғары"},
    Lang.EN: {Level.BEGINNER: "beginner", Level.MIDDLE: "middle", Level.SENIOR: "senior"},
}


def _tasks_word(count: int, lang: Lang) -> str:
    """Russian needs three plural forms; English two; Kazakh none."""
    if lang is Lang.EN:
        return "task" if count == 1 else "tasks"
    if lang is Lang.KK:
        return ""
    tail, hundred = count % 10, count % 100
    if tail == 1 and hundred != 11:
        return "задание"
    if tail in (2, 3, 4) and hundred not in (12, 13, 14):
        return "задания"
    return "заданий"


def suggest_from_test(
    test: EmployerTest, syllabus: Syllabus, *, lang: Lang = Lang.RU
) -> list[Suggestion]:
    """A change proposal per skill the test exposes as not fully covered."""
    registry = get_registry()
    total_points = sum(t.points or 1 for t in test.tasks)
    by_skill: dict[str, list[TestTask]] = {}
    for task in test.tasks:
        if task.coverage is Coverage.COVERED or not task.skill_key:
            continue
        by_skill.setdefault(task.skill_key, []).append(task)

    suggestions: list[Suggestion] = []
    for skill_key, tasks in sorted(
        by_skill.items(), key=lambda kv: -sum(t.points or 1 for t in kv[1])
    ):
        module = best_module_for(skill_key, syllabus)
        if module is None:
            continue
        level = max((t.level or Level.MIDDLE for t in tasks), key=lambda l: LEVEL_ORDER[l])
        points = sum(t.points or 1 for t in tasks)
        skill_label = registry.label(skill_key, lang)
        hours = HOURS_BY_LEVEL[level]
        compensations, warnings = plan_compensations(module, hours, lang)
        detail = tasks[0].explanation or ""
        suggestions.append(
            Suggestion(
                id=f"sg-test-{test.id}-{skill_key}",
                kind=SuggestionKind.ADD_ASSESSMENT
                if any(t.coverage is Coverage.PARTLY for t in tasks)
                else SuggestionKind.ADD_TOPIC,
                module_id=module.id,
                skill_key=skill_key,
                title=SUGGESTION_TITLE[lang].format(
                    skill=skill_label,
                    level=LEVEL_NAME[lang][level],
                    company=test.company,
                ),
                after=f"{skill_label} — {hours:g} ч. ({level.value})",
                rationale=SUGGESTION_RATIONALE[lang].format(
                    n=len(tasks), points=points, total=total_points,
                    skill=skill_label, detail=detail,
                    tasks_word=_tasks_word(len(tasks), lang),
                ),
                hours_delta=hours,
                level=level,
                evidence=test_evidence(test, skill_key),
                compensations=compensations,
                warnings=warnings,
                lang=lang,
            )
        )
    return suggestions


def readiness_with_suggestions(test: EmployerTest, suggestions) -> TestReadiness:
    """Readiness now and after the accepted changes, both computed in code."""
    return projected_test_readiness(test.tasks, suggestions)


# ----------------------------------------------------------- practice test


PRACTICE_TEMPLATES = {
    Level.BEGINNER: {
        Lang.RU: "Перечислите основные понятия по теме «{skill}» и поясните назначение "
                 "каждого элемента на примере учебного стенда.",
        Lang.KK: "«{skill}» тақырыбы бойынша негізгі ұғымдарды атаңыз және оқу стендінің "
                 "мысалында әрқайсысының міндетін түсіндіріңіз.",
        Lang.EN: "List the key concepts of «{skill}» and explain what each element is "
                 "for, using the training rig as the example.",
    },
    Level.MIDDLE: {
        Lang.RU: "На учебном стенде выполните практическое задание по теме «{skill}»: "
                 "приведите порядок действий и обоснуйте каждый шаг.",
        Lang.KK: "Оқу стендінде «{skill}» тақырыбы бойынша практикалық тапсырманы "
                 "орындаңыз: әрекет тәртібін келтіріп, әр қадамды негіздеңіз.",
        Lang.EN: "Complete a hands-on task on «{skill}» at the training rig: give your "
                 "sequence of actions and justify each step.",
    },
    Level.SENIOR: {
        Lang.RU: "Разработайте методику по теме «{skill}» для участка и опишите, как "
                 "проверить её результативность.",
        Lang.KK: "«{skill}» тақырыбы бойынша учаске үшін әдістеме әзірлеп, оның "
                 "нәтижелілігін қалай тексеретініңізді сипаттаңыз.",
        Lang.EN: "Design a procedure for «{skill}» for your section and describe how you "
                 "would verify that it works.",
    },
}
RUBRIC = {
    Lang.RU: [("Полнота ответа", "Названы все существенные элементы",
               "Названы основные элементы", "Ответ фрагментарный"),
              ("Обоснование", "Каждый шаг обоснован", "Обоснованы ключевые шаги",
               "Обоснование отсутствует"),
              ("Безопасность", "Учтены требования безопасности",
               "Требования учтены частично", "Требования не учтены")],
    Lang.KK: [("Толықтығы", "Барлық маңызды элементтер аталған",
               "Негізгі элементтер аталған", "Жауап үзік-үзік"),
              ("Негіздеме", "Әр қадам негізделген", "Негізгі қадамдар негізделген",
               "Негіздеме жоқ"),
              ("Қауіпсіздік", "Қауіпсіздік талаптары ескерілген",
               "Ішінара ескерілген", "Ескерілмеген")],
    Lang.EN: [("Completeness", "All essential elements named", "Main elements named",
               "Fragmentary answer"),
              ("Justification", "Every step justified", "Key steps justified",
               "No justification"),
              ("Safety", "Safety requirements observed", "Partly observed",
               "Not observed")],
}
PRACTICE_DISCLAIMER = {
    Lang.RU: "Учебный тест составлен колледжем по тем же навыкам и уровням. "
             "Задания компании не копируются.",
    Lang.KK: "Оқу тесті дәл сол дағдылар мен деңгейлер бойынша колледжде құрастырылған. "
             "Компания тапсырмалары көшірілмейді.",
    Lang.EN: "This practice test was written by the college for the same skills and "
             "levels. The company's tasks are not copied.",
}


def looks_copied(candidate: str, originals: list[str]) -> bool:
    """Is this generated task too close to one of the company's tasks?"""
    probe = _stem(candidate)
    for original in originals:
        other = _stem(original)
        if not other:
            continue
        matcher = SequenceMatcher(None, probe, other)
        if matcher.ratio() >= COPY_SIMILARITY:
            return True
        block = matcher.find_longest_match(0, len(probe), 0, len(other))
        if block.size >= COPY_SHARED_RUN:
            return True
    return False


def generate_practice_test(
    test: EmployerTest, *, lang: Lang = Lang.RU, skills: list[str] | None = None
) -> AIResult:
    """New tasks for the same skills and levels. Never the company's own tasks."""
    if not test.permission_confirmed:
        return AIResult(
            ok=False,
            meta=AIMeta(error="permission_not_confirmed"),
            warnings=[Warning_(code="permission_not_confirmed", severity="blocker",
                               message=PERMISSION_MESSAGE)],
        )

    registry = get_registry()
    originals = [t.text for t in test.tasks]
    wanted: dict[tuple[str, Level], None] = {}
    for task in test.tasks:
        if not task.skill_key:
            continue
        if skills and task.skill_key not in skills:
            continue
        wanted[(task.skill_key, task.level or Level.MIDDLE)] = None

    tasks: list[PracticeTask] = []
    rejected = 0
    for number, (skill_key, level) in enumerate(wanted, start=1):
        text = PRACTICE_TEMPLATES[level][lang].format(
            skill=registry.label(skill_key, lang)
        )
        if looks_copied(text, originals):
            rejected += 1
            continue
        tasks.append(
            PracticeTask(
                id=f"pt{number:02d}",
                number=len(tasks) + 1,
                text=text,
                skill_key=skill_key,
                level=level,
                points=1,
                rubric=[
                    RubricRow(criterion=c, excellent=e, good=g, needs_work=n)
                    for c, e, g, n in RUBRIC[lang]
                ],
            )
        )

    warnings: list[Warning_] = []
    if rejected:
        warnings.append(
            Warning_(
                code="practice_task_rejected",
                severity="info",
                message=f"{rejected} сгенерированных заданий отклонены как слишком "
                        "близкие к заданиям компании.",
            )
        )
    practice = PracticeTest(
        id=f"pr-{test.id}",
        title=f"Учебный тест по навыкам входного теста ({test.company})",
        lang=lang,
        based_on_test_id=test.id,
        tasks=tasks,
        disclaimer=PRACTICE_DISCLAIMER[lang],
    )
    return AIResult(ok=True, meta=AIMeta(model="template"), data=practice,
                    warnings=warnings)


def aggregate_practice_results(rows: list[dict]) -> list[PracticeResult]:
    """Anonymous averages per skill. Shown separately from readiness, never merged."""
    grouped: dict[str, list[float]] = {}
    students: dict[str, int] = {}
    for row in rows:
        key = row["skill_key"]
        grouped.setdefault(key, []).append(float(row["score"]))
        students[key] = students.get(key, 0) + int(row.get("students", 1))
    return [
        PracticeResult(
            skill_key=key,
            average_score=round(sum(values) / len(values), 1),
            students_count=students[key],
        )
        for key, values in sorted(grouped.items())
    ]
