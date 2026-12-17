"""Which teachers could take a module, and why.

The score is arithmetic over four things the college can check: does the teacher know
the skills, at the level required, in the language of instruction, and are there hours
left in their load. Nothing else enters it — `protected_attributes_in` guards the
reasons, and the tests assert the guard holds.

The recommendation is a shortlist. The methodist assigns.
"""
from __future__ import annotations

from app.ai.normalize.skills import _contains_tokens, _stem, get_registry
from app.ai.pipelines.coverage import _skill_forms
from app.ai.pipelines.inclusivity import protected_attributes_in
from app.ai.schemas import (
    Lang,
    Level,
    Module,
    Teacher,
    TeacherRecommendation,
    TeacherRecommendationSet,
    Warning_,
)

LEVEL_ORDER = {Level.BEGINNER: 0, Level.MIDDLE: 1, Level.SENIOR: 2}

SKILL_WEIGHT = 40.0
LEVEL_WEIGHT = 25.0
LANGUAGE_WEIGHT = 15.0
HOURS_WEIGHT = 20.0

TOP_N = 3
# Below this, the shortlist is not a real answer: the college needs to train someone.
TRAINING_THRESHOLD = 45.0
# A teacher this close to their ceiling is flagged even if they still fit.
NEAR_CAPACITY_SHARE = 0.9

REASONS = {
    "skills_all": {
        Lang.RU: "Владеет всеми требуемыми навыками: {skills}.",
        Lang.KK: "Барлық қажетті дағдыларды меңгерген: {skills}.",
        Lang.EN: "Has every required skill: {skills}.",
    },
    "skills_some": {
        Lang.RU: "Владеет {have} из {total} требуемых навыков: {skills}.",
        Lang.KK: "Қажетті {total} дағдының {have}-ін меңгерген: {skills}.",
        Lang.EN: "Has {have} of {total} required skills: {skills}.",
    },
    "skills_none": {
        Lang.RU: "Не владеет требуемыми навыками модуля.",
        Lang.KK: "Модульдің қажетті дағдыларын меңгермеген.",
        Lang.EN: "Does not have the module's required skills.",
    },
    "level_ok": {
        Lang.RU: "Уровень подготовки не ниже требуемого ({level}).",
        Lang.KK: "Дайындық деңгейі талап етілгеннен төмен емес ({level}).",
        Lang.EN: "Qualified at or above the level required ({level}).",
    },
    "level_below": {
        Lang.RU: "По части навыков уровень ниже требуемого ({level}) — "
                 "нужна подготовка.",
        Lang.KK: "Кейбір дағдылар бойынша деңгей талап етілгеннен төмен ({level}) — "
                 "дайындық қажет.",
        Lang.EN: "Below the required level ({level}) on some skills — training needed.",
    },
    "language_ok": {
        Lang.RU: "Преподаёт на языке обучения ({lang}).",
        Lang.KK: "Оқыту тілінде сабақ береді ({lang}).",
        Lang.EN: "Teaches in the language of instruction ({lang}).",
    },
    "language_missing": {
        Lang.RU: "Не указан язык обучения ({lang}).",
        Lang.KK: "Оқыту тілі көрсетілмеген ({lang}).",
        Lang.EN: "Does not list the language of instruction ({lang}).",
    },
    "hours_ok": {
        Lang.RU: "Свободно {free:g} ч. из {max:g} — нагрузки хватает на {needed:g} ч.",
        Lang.KK: "{max:g} сағаттың {free:g}-ы бос — {needed:g} сағатқа жүктеме жетеді.",
        Lang.EN: "{free:g} of {max:g} hours free — enough for {needed:g} h.",
    },
    "hours_tight": {
        Lang.RU: "Свободно только {free:g} ч. из нужных {needed:g} ч.",
        Lang.KK: "Қажетті {needed:g} сағаттың тек {free:g}-ы бос.",
        Lang.EN: "Only {free:g} h free of the {needed:g} h needed.",
    },
}

WARNINGS = {
    "overload": {
        Lang.RU: "Перегрузка: {free:g} ч. свободно, требуется {needed:g} ч. "
                 "Назначение превысит максимум ({max:g} ч.).",
        Lang.KK: "Шамадан тыс жүктеме: {free:g} сағат бос, {needed:g} сағат қажет. "
                 "Тағайындау максимумнан ({max:g} сағат) асады.",
        Lang.EN: "Overload: {free:g} h free, {needed:g} h needed. The assignment would "
                 "exceed the maximum ({max:g} h).",
    },
    "near_capacity": {
        Lang.RU: "После назначения нагрузка составит {after:g} из {max:g} ч.",
        Lang.KK: "Тағайындаудан кейін жүктеме {max:g} сағаттың {after:g}-ы болады.",
        Lang.EN: "After the assignment the load would be {after:g} of {max:g} h.",
    },
    "level_gap": {
        Lang.RU: "Требуется повышение квалификации по навыкам: {skills}.",
        Lang.KK: "Мына дағдылар бойынша біліктілікті арттыру қажет: {skills}.",
        Lang.EN: "Needs upskilling on: {skills}.",
    },
}

TRAINING_NOTE = {
    Lang.RU: "Подходящего преподавателя нет. Требуется обучение преподавателя по "
             "навыкам: {skills}.",
    Lang.KK: "Қолайлы оқытушы жоқ. Мына дағдылар бойынша оқытушыны дайындау қажет: "
             "{skills}.",
    Lang.EN: "No suitable teacher. Teacher training needed on: {skills}.",
}


# ------------------------------------------------------------ module skills


def module_required_skills(module: Module, extra: list[str] | None = None) -> list[str]:
    """Canonical skills a module's topics and outcomes actually name."""
    registry = get_registry()
    haystack = _stem(
        "\n".join(
            [module.title, *(t.title for t in module.topics),
             *(o.text for o in module.outcomes)]
        )
    )
    found = [
        key
        for key in registry.skills
        if any(
            _contains_tokens(haystack, _stem(form))
            for form in _skill_forms(key)
            if len(form) >= 5
        )
    ]
    for key in extra or []:
        if key not in found:
            found.append(key)
    return found


def required_level_for(module: Module, default: Level = Level.MIDDLE) -> Level:
    """The highest level the module's outcomes claim."""
    levels = [o.level for o in module.outcomes if o.level]
    return max(levels, key=lambda l: LEVEL_ORDER[l]) if levels else default


# ----------------------------------------------------------------- scoring


def score_teacher(
    teacher: Teacher,
    required_skills: list[str],
    *,
    required_level: Level = Level.MIDDLE,
    lang: Lang = Lang.RU,
    hours_needed: float = 0,
) -> TeacherRecommendation:
    """Score one teacher against one module. Skills, level, language, hours — only."""
    registry = get_registry()
    teacher_skills = set(teacher.skills)
    matched = [key for key in required_skills if key in teacher_skills]
    total = len(required_skills) or 1

    skill_fit = len(matched) / total * SKILL_WEIGHT

    below: list[str] = []
    level_points = 0.0
    for key in matched:
        held = teacher.skill_levels.get(key)
        if held is None:
            level_points += 0.5
            below.append(key)
        elif LEVEL_ORDER[held] >= LEVEL_ORDER[required_level]:
            level_points += 1.0
        else:
            level_points += 0.5
            below.append(key)
    level_fit = (level_points / len(matched) * LEVEL_WEIGHT) if matched else 0.0

    speaks = lang in teacher.languages
    language_fit = LANGUAGE_WEIGHT if speaks else 0.0

    free = teacher.free_hours
    if hours_needed <= 0:
        hours_fit = HOURS_WEIGHT if free > 0 else 0.0
    else:
        hours_fit = max(0.0, min(free / hours_needed, 1.0)) * HOURS_WEIGHT

    reasons: list[str] = []
    labels = ", ".join(registry.label(k, lang) for k in matched)
    if not matched:
        reasons.append(REASONS["skills_none"][lang])
    elif len(matched) == len(required_skills):
        reasons.append(REASONS["skills_all"][lang].format(skills=labels))
    else:
        reasons.append(
            REASONS["skills_some"][lang].format(
                have=len(matched), total=len(required_skills), skills=labels
            )
        )
    if matched:
        key = "level_ok" if not below else "level_below"
        reasons.append(REASONS[key][lang].format(level=required_level.value))
    reasons.append(
        REASONS["language_ok" if speaks else "language_missing"][lang].format(
            lang=lang.value
        )
    )
    if hours_needed > 0 and free < hours_needed:
        reasons.append(
            REASONS["hours_tight"][lang].format(free=max(free, 0), needed=hours_needed)
        )
    else:
        reasons.append(
            REASONS["hours_ok"][lang].format(
                free=max(free, 0), max=teacher.max_hours, needed=hours_needed
            )
        )

    warnings: list[Warning_] = []
    if hours_needed > 0 and free < hours_needed:
        warnings.append(
            Warning_(
                code="overload",
                severity="warning",
                message=WARNINGS["overload"][lang].format(
                    free=max(free, 0), needed=hours_needed, max=teacher.max_hours
                ),
            )
        )
    elif hours_needed > 0 and teacher.max_hours:
        after = teacher.assigned_hours + hours_needed
        if after / teacher.max_hours >= NEAR_CAPACITY_SHARE:
            warnings.append(
                Warning_(
                    code="near_capacity",
                    severity="info",
                    message=WARNINGS["near_capacity"][lang].format(
                        after=after, max=teacher.max_hours
                    ),
                )
            )
    if below:
        warnings.append(
            Warning_(
                code="level_gap",
                severity="info",
                message=WARNINGS["level_gap"][lang].format(
                    skills=", ".join(registry.label(k, lang) for k in below)
                ),
            )
        )

    recommendation = TeacherRecommendation(
        teacher_id=teacher.id,
        full_name=teacher.full_name,
        score=round(skill_fit + level_fit + language_fit + hours_fit, 1),
        reasons=reasons,
        warnings=warnings,
        skill_fit=round(skill_fit, 1),
        level_fit=round(level_fit, 1),
        language_fit=round(language_fit, 1),
        hours_fit=round(hours_fit, 1),
    )
    leaked = protected_attributes_in(" ".join(reasons))
    if leaked:  # pragma: no cover - guard, must never fire
        raise AssertionError(f"teacher reasoning used protected attributes: {leaked}")
    return recommendation


def recommend_teachers(
    module: Module,
    teachers: list[Teacher],
    *,
    lang: Lang = Lang.RU,
    required_level: Level | None = None,
    hours_needed: float = 0,
    extra_skills: list[str] | None = None,
    top_n: int = TOP_N,
) -> TeacherRecommendationSet:
    """The top candidates for a module, or an honest "nobody fits yet"."""
    required_skills = module_required_skills(module, extra_skills)
    level = required_level or required_level_for(module)
    # Default to the module's real load: a shortlist that ignores how many hours the
    # module actually takes would recommend teachers who have no room for it.
    if hours_needed <= 0:
        hours_needed = module.hours_total
    ranked = sorted(
        (
            score_teacher(
                teacher, required_skills, required_level=level,
                lang=lang, hours_needed=hours_needed,
            )
            for teacher in teachers
        ),
        key=lambda r: (-r.score, r.full_name),
    )
    shortlist = ranked[:top_n]

    registry = get_registry()
    covered = {
        key
        for key in required_skills
        for teacher in teachers
        if key in teacher.skills
        and LEVEL_ORDER.get(teacher.skill_levels.get(key, Level.BEGINNER), 0)
        >= LEVEL_ORDER[level]
    }
    uncovered = [k for k in required_skills if k not in covered]
    training_needed = bool(
        not shortlist or shortlist[0].score < TRAINING_THRESHOLD or uncovered
    )
    note = ""
    if training_needed:
        missing = uncovered or required_skills
        note = TRAINING_NOTE[lang].format(
            skills=", ".join(registry.label(k, lang) for k in missing)
        )

    return TeacherRecommendationSet(
        module_id=module.id,
        required_skills=required_skills,
        required_hours=hours_needed,
        lang=lang,
        recommendations=shortlist,
        training_needed=training_needed,
        training_note=note,
    )


# --------------------------------------------------------------- assignment


def assign_teacher(
    teacher: Teacher, hours: float, *, lang: Lang = Lang.RU
) -> list[Warning_]:
    """Record the methodist's assignment. Warns, never refuses: the decision is theirs."""
    warnings: list[Warning_] = []
    if hours > teacher.free_hours:
        warnings.append(
            Warning_(
                code="overload",
                severity="warning",
                message=WARNINGS["overload"][lang].format(
                    free=max(teacher.free_hours, 0), needed=hours, max=teacher.max_hours
                ),
            )
        )
    teacher.assigned_hours += hours
    return warnings
