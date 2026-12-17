"""Every number in SkillSync is computed here, in Python. The LLM never scores.

Three scores:
  * confidence  — how well-evidenced one skill gap is (0-100, breakdown shown)
  * match       — how much of employer demand the syllabus covers (0-100)
  * readiness   — how much of an employer's test the syllabus covers (0-100)

`today` is a parameter everywhere so results are reproducible in tests and in the demo.
"""
from __future__ import annotations

from datetime import date

from app.ai.normalize.dedupe import counted, unique_employers
from app.ai.normalize.skills import _stem, get_registry, normalize_text
from app.ai.schemas import (
    CompanyRequest,
    ConfidenceBreakdown,
    ConfidenceLabel,
    Coverage,
    FutureNeed,
    GapStatus,
    Lang,
    MatchScore,
    MentorReview,
    Route,
    RouteDecision,
    SkillGap,
    SkillKind,
    SkillSplit,
    StabilityBreakdown,
    StabilityLabel,
    SuggestionStatus,
    TestReadiness,
    TestTask,
    Vacancy,
)

# Weights from the spec. Changing a number here changes the UI breakdown too.
EMPLOYERS_MAX = 40.0
EMPLOYERS_FULL_AT = 5
RECENCY_MAX = 20.0
RECENCY_FULL_DAYS = 90
RECENCY_ZERO_DAYS = 365
MENTOR_MAX = 20.0
DIRECT_EVIDENCE_MAX = 20.0

HIGH_FROM = 75.0
MEDIUM_FROM = 50.0

IN_DEMAND_MIN_EMPLOYERS = 3

COVERAGE_WEIGHT = {
    Coverage.COVERED: 1.0,
    Coverage.PARTLY: 0.5,
    Coverage.NOT: 0.0,
}


def label_for(total: float) -> ConfidenceLabel:
    if total >= HIGH_FROM:
        return ConfidenceLabel.HIGH
    if total >= MEDIUM_FROM:
        return ConfidenceLabel.MEDIUM
    return ConfidenceLabel.LOW


def _mentions_skill_literally(text: str, skill_key: str) -> bool:
    """Is the skill named directly in this text, not merely implied?"""
    registry = get_registry()
    skill = registry.skills.get(skill_key)
    forms = [skill_key.removeprefix("new:").replace("_", " ")]
    if skill:
        forms += list(skill.label.values()) + skill.aliases
    haystack = _stem(text)
    return any(_stem(form) in haystack for form in forms if len(normalize_text(form)) >= 4)


def confidence_for_skill(
    skill_key: str,
    vacancies: list[Vacancy],
    mentor_reviews: list[MentorReview] | None = None,
    *,
    today: date | None = None,
) -> ConfidenceBreakdown:
    """Confidence that employers really ask for this skill.

    Only relevant, non-duplicate vacancies count, and only verified quotes count as
    direct evidence.
    """
    today = today or date.today()
    mentor_reviews = mentor_reviews or []

    relevant = [
        v
        for v in counted(vacancies)
        if any(s.canonical == skill_key for s in v.skills)
    ]
    employers = unique_employers(relevant)
    employer_points = min(len(employers) / EMPLOYERS_FULL_AT, 1.0) * EMPLOYERS_MAX

    ages = [(today - v.posted_at).days for v in relevant if v.posted_at]
    newest = min(ages) if ages else None
    if newest is None:
        recency_points = 0.0
    elif newest <= RECENCY_FULL_DAYS:
        recency_points = RECENCY_MAX
    elif newest >= RECENCY_ZERO_DAYS:
        recency_points = 0.0
    else:
        span = RECENCY_ZERO_DAYS - RECENCY_FULL_DAYS
        recency_points = RECENCY_MAX * (1 - (newest - RECENCY_FULL_DAYS) / span)

    confirming_mentors = [
        m
        for m in mentor_reviews
        if any(s.canonical == skill_key for s in m.skills)
        or _mentions_skill_literally(m.text, skill_key)
    ]
    mentor_points = MENTOR_MAX if confirming_mentors else 0.0

    # Direct evidence is all or nothing: a verified quote that names the skill, or
    # nothing. An earlier version of this file gave half credit when a skill was only
    # implied by a vacancy; that inflated confidence for claims with no quote behind
    # them, which is the opposite of what the evidence rule is for.
    direct = any(
        q.verified and _mentions_skill_literally(q.text, skill_key)
        for v in relevant
        for q in v.quotes
    )
    direct_points = DIRECT_EVIDENCE_MAX if direct else 0.0

    total = round(employer_points + recency_points + mentor_points + direct_points, 1)
    return ConfidenceBreakdown(
        unique_employers_points=round(employer_points, 1),
        recency_points=round(recency_points, 1),
        mentor_points=mentor_points,
        direct_evidence_points=direct_points,
        total=total,
        label=label_for(total),
        unique_employers=len(employers),
        newest_posting_age_days=newest,
        mentor_confirmations=len(confirming_mentors),
    )


def is_in_demand(gap: SkillGap) -> bool:
    """In demand = asked for by at least 3 unique employers."""
    return gap.unique_employers >= IN_DEMAND_MIN_EMPLOYERS


def match_score(
    gaps: list[SkillGap], accepted_skill_keys: set[str] | None = None
) -> MatchScore:
    """Covered in-demand skills / all in-demand skills x 100.

    Skills excluded as "not for this specialty" leave the denominator (the methodist has
    judged they are not part of this programme) but stay visible in the UI with a reason.

    "Learned in practice" counts as covered: the methodist has judged that students do
    acquire the skill on placement, so the programme delivers it even though no module
    teaches it. Counting it as a gap would nag them about something already settled.

    With no in-demand skills at all the score is 0 and `in_demand_total` is 0. The UI
    must read that pair as "no demand data yet" rather than printing 0%: a syllabus
    cannot cover demand that has not been imported.
    """
    accepted_skill_keys = accepted_skill_keys or set()
    in_demand = [
        g
        for g in gaps
        if is_in_demand(g) and g.status is not GapStatus.NOT_FOR_SPECIALTY
    ]
    covered = [
        g
        for g in in_demand
        if g.status in (GapStatus.COVERED, GapStatus.LEARNED_IN_PRACTICE)
        or g.skill_key in accepted_skill_keys
    ]
    total = len(in_demand)
    score = round(len(covered) / total * 100, 1) if total else 0.0
    return MatchScore(
        covered=len(covered),
        in_demand_total=total,
        score=score,
        in_demand_threshold=IN_DEMAND_MIN_EMPLOYERS,
    )


def projected_match_score(gaps: list[SkillGap], suggestions) -> MatchScore:
    """Live score: what the match becomes once accepted changes are applied."""
    accepted = {
        s.skill_key
        for s in suggestions
        if s.skill_key
        and s.status in (SuggestionStatus.ACCEPTED, SuggestionStatus.EDITED)
    }
    current = match_score(gaps)
    projected = match_score(gaps, accepted)
    current.projected_score = projected.score
    return current


def test_readiness(
    tasks: list[TestTask], overrides: dict[str, Coverage] | None = None
) -> TestReadiness:
    """Points earned by tasks / total points x 100.

    Covered = full points, partly covered = half, not covered = 0. When the test gives no
    points, every task weighs the same.
    """
    overrides = overrides or {}
    if not tasks:
        return TestReadiness(points_earned=0, points_total=0, score=0)

    equal_weight = not any(t.points for t in tasks)
    total = 0.0
    earned = 0.0
    for task in tasks:
        weight = 1.0 if equal_weight else float(task.points or 0)
        coverage = overrides.get(task.id, task.coverage)
        total += weight
        earned += weight * COVERAGE_WEIGHT[coverage]
    score = round(earned / total * 100, 1) if total else 0.0
    return TestReadiness(
        points_earned=round(earned, 2),
        points_total=round(total, 2),
        score=score,
        equal_weight_used=equal_weight,
    )


def projected_test_readiness(tasks: list[TestTask], suggestions) -> TestReadiness:
    """Readiness after the accepted suggestions are applied.

    A task becomes covered when an accepted suggestion teaches its skill; a task that was
    not covered at all and gains a partial suggestion becomes partly covered.
    """
    accepted = {
        s.skill_key
        for s in suggestions
        if s.skill_key
        and s.status in (SuggestionStatus.ACCEPTED, SuggestionStatus.EDITED)
    }
    overrides: dict[str, Coverage] = {}
    for task in tasks:
        if task.skill_key in accepted and task.coverage is not Coverage.COVERED:
            overrides[task.id] = Coverage.COVERED
    current = test_readiness(tasks)
    current.projected_score = test_readiness(tasks, overrides).score
    return current


# --------------------------------------------------------------------------- #
# Stability: is this safe to write into a four-year programme?
# --------------------------------------------------------------------------- #
# A syllabus change is expensive and slow; a short course is cheap and quick; one
# company's internal procedure is neither of ours. Stability decides which a
# demanded skill deserves.
#
# Four signals, 100 points, every one of them counted here and nowhere else:
# app/services/stability.py reads the database and calls these functions, so the
# API, the screens and the CLI cannot drift apart into different numbers.
#
#   demand       30  employers hiring for it right now
#   persistence  25  months it has kept appearing
#   future       25  companies that promised they will still need it
#   generality   20  whether it outlives one vendor's product
#
# The model never contributes a point. All it may do is split a wording and
# propose its type, and the methodist can correct that; the score is then
# recalculated from the corrected type.

WINDOW_MONTHS = 12            # older evidence feeds no signal

DEMAND_MAX = 30
DEMAND_POINTS_PER_EMPLOYER = 6
DEMAND_EMPLOYERS_FOR_FULL = 5

PERSISTENCE_MAX = 25
PERSISTENCE_MONTHS_FOR_FULL = 6
MIN_HISTORY_MONTHS = 3        # under this much data the signal is 0 and we say so

FUTURE_MAX = 25
FUTURE_POINTS_BY_COMPANIES = {0: 0, 1: 9, 2: 17}   # 3 or more -> FUTURE_MAX

GENERALITY_MAX = 20
GENERALITY_POINTS = {
    SkillKind.GENERAL: 20,
    SkillKind.MIXED: 10,
    SkillKind.PRODUCT_SPECIFIC: 0,
    SkillKind.COMPANY_INTERNAL: 0,
    SkillKind.UNCLEAR: 0,
}

TOTAL_MAX = DEMAND_MAX + PERSISTENCE_MAX + FUTURE_MAX + GENERALITY_MAX   # 100

WATCH_LIST_BELOW = 40
SYLLABUS_FROM = 70            # 40..69 -> a short course

# The same two thresholds, read as a word for the badge on screen.
STABLE_FROM = SYLLABUS_FROM
SHIFTING_FROM = WATCH_LIST_BELOW


def round_half_up(value: float) -> int:
    """0.5 goes up, as the specification asks. Python's round() would give 8."""
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def month_of(day: date) -> tuple[int, int]:
    return (day.year, day.month)


def months_back(day: date, months: int) -> date:
    month, year = day.month - months, day.year
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, 1)


def window_start(today: date | None = None) -> date:
    """First day of the window: WINDOW_MONTHS back, to the first of that month."""
    return months_back(today or date.today(), WINDOW_MONTHS)


def stability_label_for(total: float) -> StabilityLabel:
    if total >= STABLE_FROM:
        return StabilityLabel.STABLE
    if total >= SHIFTING_FROM:
        return StabilityLabel.SHIFTING
    return StabilityLabel.VOLATILE


# --------------------------------------------------------------------------- #
# The four signals, each on its own, so the services layer can reuse one at a time
# --------------------------------------------------------------------------- #
def demand_points(unique_employer_count: int) -> int:
    counted_employers = min(unique_employer_count, DEMAND_EMPLOYERS_FOR_FULL)
    return min(round_half_up(counted_employers * DEMAND_POINTS_PER_EMPLOYER), DEMAND_MAX)


def persistence_points(distinct_months: int, *, enough_history: bool = True) -> int:
    """Months the skill appears in, out of six.

    With less than MIN_HISTORY_MONTHS of data in the whole dataset there is nothing
    to be persistent across, so the signal is 0 rather than a flattering fraction,
    and `enough_history` tells the UI to say why.
    """
    if not enough_history:
        return 0
    capped = min(distinct_months, PERSISTENCE_MONTHS_FOR_FULL)
    return min(
        round_half_up(PERSISTENCE_MAX * capped / PERSISTENCE_MONTHS_FOR_FULL),
        PERSISTENCE_MAX,
    )


def future_points(companies_saying_yes: int) -> int:
    return FUTURE_POINTS_BY_COMPANIES.get(companies_saying_yes, FUTURE_MAX)


def generality_points(kind: SkillKind) -> int:
    return GENERALITY_POINTS.get(kind, 0)


def stability_total(demand: int, persistence: int, future: int, generality: int) -> int:
    return min(demand + persistence + future + generality, TOTAL_MAX)


def stability_for_skill(
    split: SkillSplit,
    vacancies: list[Vacancy],
    *,
    requests: list[CompanyRequest] | None = None,
    today: date | None = None,
    lang: Lang = Lang.RU,
    dataset_months: int | None = None,
) -> StabilityBreakdown:
    """How safe this demand is to write into a programme (0-100), parts shown.

    `dataset_months` is how many months the whole dataset covers; pass it when the
    caller knows more than these vacancies (the database does). Left out, it is read
    from the vacancies and requests given here.
    """
    today = today or date.today()
    requests = requests or []
    since = window_start(today)
    key = split.stable_core

    relevant = [
        v for v in counted(vacancies)
        if any(s.canonical == key for s in v.skills)
        and v.posted_at is not None and v.posted_at >= since
    ]
    asking = [
        r for r in requests
        if any(s.canonical == key for s in r.skills)
        and r.created_at is not None and r.created_at >= since
    ]

    # A company that asks is a company that needs it: requests count towards demand
    # here, where the question is how lasting the need is. They still do not count
    # towards the confidence score, where the question is how many employers hire.
    employers = set(unique_employers(relevant))
    employers |= {(r.company_key or r.company).strip().lower() for r in asking if r.company}

    dates = [v.posted_at for v in relevant] + [r.created_at for r in asking]
    months = {month_of(d) for d in dates if d}

    if dataset_months is None:
        every_date = [v.posted_at for v in counted(vacancies) if v.posted_at and v.posted_at >= since]
        every_date += [r.created_at for r in requests if r.created_at and r.created_at >= since]
        dataset_months = len({month_of(d) for d in every_date})
    enough = dataset_months >= MIN_HISTORY_MONTHS

    promised = {
        (r.company_key or r.company).strip().lower()
        for r in asking
        if r.future_need is FutureNeed.YES and r.company
    }

    demand = demand_points(len(employers))
    persistence = persistence_points(len(months), enough_history=enough)
    future = future_points(len(promised))
    generality = generality_points(split.kind)
    total = stability_total(demand, persistence, future, generality)

    words = STABILITY_REASONS[lang]
    reasons = [words[split.kind].format(product=split.changing or split.product or "")]
    reasons.append(words["demand"].format(n=len(employers)))
    if enough:
        reasons.append(words["persistence"].format(n=len(months)))
    else:
        reasons.append(words["short_history"].format(n=dataset_months, need=MIN_HISTORY_MONTHS))
    reasons.append(
        words["future_yes"].format(n=len(promised)) if promised else words["future_none"]
    )

    return StabilityBreakdown(
        demand_points=demand,
        persistence_points=persistence,
        future_points=future,
        generality_points=generality,
        total=total,
        label=stability_label_for(total),
        unique_employers=len(employers),
        distinct_months=len(months),
        history_months=dataset_months,
        enough_history=enough,
        future_companies=len(promised),
        kind=split.kind,
        reasons=reasons,
    )


STABILITY_REASONS: dict = {
    Lang.RU: {
        SkillKind.GENERAL: "Навык не привязан к продукту одного поставщика.",
        SkillKind.MIXED: "Базовый навык запрашивают через «{product}» — продукт сменится, навык останется.",
        SkillKind.PRODUCT_SPECIFIC: "Это сам продукт «{product}», а не навык.",
        SkillKind.COMPANY_INTERNAL: "Это внутренний порядок одной компании.",
        "demand": "Запрашивают работодателей: {n}.",
        "persistence": "Встречается в {n} мес. из 12.",
        "short_history": "Данных всего за {n} мес., нужно {need} — устойчивость спроса пока не видна.",
        "future_yes": "Компаний, подтвердивших потребность через 2–3 года: {n}.",
        "future_none": "Ни одна компания не подтвердила потребность через 2–3 года.",
    },
    Lang.KK: {
        SkillKind.GENERAL: "Дағды бір жеткізушінің өніміне байланбаған.",
        SkillKind.MIXED: "Негізгі дағдыны «{product}» арқылы сұрайды — өнім ауысады, дағды қалады.",
        SkillKind.PRODUCT_SPECIFIC: "Бұл дағды емес, «{product}» өнімінің өзі.",
        SkillKind.COMPANY_INTERNAL: "Бұл бір компанияның ішкі тәртібі.",
        "demand": "Сұрайтын жұмыс берушілер: {n}.",
        "persistence": "12 айдың {n} айында кездеседі.",
        "short_history": "Деректер небәрі {n} айға, {need} ай керек — сұраныстың тұрақтылығы әзірге көрінбейді.",
        "future_yes": "2–3 жылдан кейін де қажет екенін растаған компаниялар: {n}.",
        "future_none": "2–3 жылдан кейінгі қажеттілікті бірде-бір компания растамады.",
    },
    Lang.EN: {
        SkillKind.GENERAL: "Not tied to any one vendor's product.",
        SkillKind.MIXED: "A lasting skill asked for through \u00ab{product}\u00bb: the product will move, the skill stays.",
        SkillKind.PRODUCT_SPECIFIC: "This is the product \u00ab{product}\u00bb itself, not a skill.",
        SkillKind.COMPANY_INTERNAL: "This is one company's internal procedure.",
        "demand": "Employers asking: {n}.",
        "persistence": "Appears in {n} of the last 12 months.",
        "short_history": "Only {n} months of data, {need} needed - how lasting the demand is cannot be seen yet.",
        "future_yes": "Companies that confirmed they will still need it in 2-3 years: {n}.",
        "future_none": "No company has confirmed a need in 2-3 years.",
    },
}


# --------------------------------------------------------------------------- #
# The route: programme, short course, watch list or the company's own training
# --------------------------------------------------------------------------- #
# Four outcomes, applied in this order, because the earlier rules are about what
# the college may teach at all and the later ones only about how much to invest:
#
#   company_internal        -> COMPANY_TRAINING, whatever it scores. One employer's
#                              procedure is not a public programme's business.
#   total < 40              -> WATCH_LIST: keep counting, change nothing yet.
#   product_specific, or
#   total 40..69            -> COURSE: a short course that can be rewritten when the
#                              release moves, plus the stable core in the syllabus
#                              when the programme does not teach it yet.
#   total >= 70             -> SYLLABUS: the programme itself.
ROUTE_REASONS: dict = {
    Lang.RU: {
        Route.COMPANY_TRAINING: "Внутренний порядок одной компании — обучение на стороне работодателя, не в программе.",
        Route.WATCH_LIST: "Пока неясно: {n} работодателей, устойчивость {stability} из 100 (порог {need}). Наблюдаем, программу не меняем.",
        Route.SYLLABUS: "Устойчивый навык: его просят {n}, и он не привязан к продукту — место в программе.",
        Route.COURSE: "Навык меняется вместе с продуктом — короткий курс, который можно переписать; программу переписывать нельзя.",
        "product": "Навык привязан к «{product}»: версия сменится раньше программы.",
        "core": "Базовый навык «{core}» при этом стоит добавить в программу.",
    },
    Lang.KK: {
        Route.COMPANY_TRAINING: "Бір компанияның ішкі тәртібі — оқыту жұмыс беруші жағында, бағдарламада емес.",
        Route.WATCH_LIST: "Әзірге белгісіз: {n} жұмыс беруші, тұрақтылық 100-ден {stability} (шегі {need}). Бақылаймыз, бағдарламаны өзгертпейміз.",
        Route.SYLLABUS: "Тұрақты дағды: оны {n} сұрайды және ол өнімге байланбаған — орны бағдарламада.",
        Route.COURSE: "Дағды өніммен бірге өзгереді — қайта жазуға болатын қысқа курс; бағдарламаны қайта жазу мүмкін емес.",
        "product": "Дағды «{product}» өніміне байланған: нұсқа бағдарламадан бұрын ауысады.",
        "core": "Негізгі «{core}» дағдысын бағдарламаға қосқан жөн.",
    },
    Lang.EN: {
        Route.COMPANY_TRAINING: "One company's internal procedure - training on the employer's side, not in the programme.",
        Route.WATCH_LIST: "Not clear yet: {n} employers, stability {stability} of 100 (the threshold is {need}). Keep watching; change nothing.",
        Route.SYLLABUS: "A stable skill: {n} ask for it and it is not tied to any product - it belongs in the syllabus.",
        Route.COURSE: "This skill moves with its product - a short course can be rewritten when the release moves; a syllabus cannot.",
        "product": "Tied to \u00ab{product}\u00bb: the release will move before the programme does.",
        "core": "The stable core \u00ab{core}\u00bb is worth adding to the programme as well.",
    },
}


# The specification's table, as a table. What the skill IS decides where it goes;
# the score decides only whether we yet know what it is.
#
#   Stable            reading electrical diagrams, PLC diagnostics  -> syllabus
#   Changing          a particular PLC model or software version    -> short course
#   Company-specific  one company's internal system                 -> that company
#   Unclear           a new skill seen in one vacancy               -> watch list
#
ROUTE_BY_KIND = {
    SkillKind.GENERAL: Route.SYLLABUS,
    SkillKind.MIXED: Route.COURSE,
    SkillKind.PRODUCT_SPECIFIC: Route.COURSE,
    SkillKind.COMPANY_INTERNAL: Route.COMPANY_TRAINING,
    SkillKind.UNCLEAR: Route.WATCH_LIST,
}


def is_unclear(total: int, *, employers: int, enough_history: bool) -> bool:
    """Is there too little evidence to call this skill anything yet?

    "A new skill seen in one vacancy" is the specification's example, so the test is
    about how much evidence there is, not about how good the skill looks: one
    employer, or a dataset too short to show whether the demand persists.
    """
    return (employers < IN_DEMAND_MIN_EMPLOYERS
            or not enough_history
            or total < WATCH_LIST_BELOW)


EMPLOYER_WORD = {
    Lang.RU: ("работодатель", "работодателя", "работодателей"),
    Lang.KK: ("жұмыс беруші", "жұмыс беруші", "жұмыс беруші"),
    Lang.EN: ("employer", "employers", "employers"),
}


def employers_phrase(n: int, lang: Lang = Lang.RU) -> str:
    """"1 работодатель", "2 работодателя", "5 работодателей" - Russian needs all three."""
    one, few, many = EMPLOYER_WORD.get(lang, EMPLOYER_WORD[Lang.EN])
    if lang is Lang.EN:
        return f"{n} {one if n == 1 else many}"
    if lang is Lang.KK:
        return f"{n} {one}"
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {few}"
    return f"{n} {many}"


# Why a skill is on the watch list: the specification's "unclear" is about how much
# evidence there is, so the sentence has to name which part is thin. "stability 40 of
# 100 (the threshold is 40)" told the methodist nothing when the real answer was that
# only two employers had asked.
WATCH_REASONS: dict = {
    Lang.RU: {
        "employers": "Пока неясно: навык просят только {who} (нужно {need}). Наблюдаем, программу не меняем.",
        "history": "Пока неясно: данных всего за {months} мес. — слишком мало, чтобы судить. Наблюдаем.",
        "stability": "Пока неясно: устойчивость {stability} из 100 (порог {need}). Наблюдаем, программу не меняем.",
    },
    Lang.KK: {
        "employers": "Әзірге белгісіз: дағдыны тек {who} сұрайды ({need} қажет). Бақылаймыз, бағдарламаны өзгертпейміз.",
        "history": "Әзірге белгісіз: бар болғаны {months} айлық дерек — баға беруге аз. Бақылаймыз.",
        "stability": "Әзірге белгісіз: тұрақтылық 100-ден {stability} (шегі {need}). Бақылаймыз.",
    },
    Lang.EN: {
        "employers": "Not clear yet: only {who} asked for it ({need} needed). Keep watching; change nothing.",
        "history": "Not clear yet: only {months} months of data - too little to judge. Keep watching.",
        "stability": "Not clear yet: stability {stability} of 100 (the threshold is {need}). Keep watching.",
    },
}


def watch_reason(stability: "StabilityBreakdown", employers: int,
                 lang: Lang = Lang.RU) -> str:
    """Name the thin part, in the order the rule tests it."""
    words = WATCH_REASONS.get(lang, WATCH_REASONS[Lang.RU])
    if employers < IN_DEMAND_MIN_EMPLOYERS:
        return words["employers"].format(
            who=employers_phrase(employers, lang),
            need=employers_phrase(IN_DEMAND_MIN_EMPLOYERS, lang),
        )
    if not stability.enough_history:
        return words["history"].format(months=stability.history_months)
    return words["stability"].format(stability=stability.total,
                                     need=WATCH_LIST_BELOW)


def recommend(
    total: int,
    kind: SkillKind,
    *,
    employers: int | None = None,
    enough_history: bool = True,
) -> Route:
    """Where a skill goes, by what kind of skill it is.

    A company's own procedure is that company's business whatever the evidence says,
    so it is answered first. Otherwise thin evidence makes the kind unclear, and an
    unclear skill is watched rather than guessed at. What is left is the table: a
    skill tied to a product or a release is a short course, because the course can be
    rewritten when the release moves and a syllabus cannot; anything general and
    evidenced belongs in the syllabus itself.
    """
    if kind is SkillKind.COMPANY_INTERNAL:
        return Route.COMPANY_TRAINING
    if employers is not None and is_unclear(total, employers=employers,
                                            enough_history=enough_history):
        return Route.WATCH_LIST
    if kind is SkillKind.UNCLEAR or total < WATCH_LIST_BELOW:
        return Route.WATCH_LIST
    return ROUTE_BY_KIND.get(kind, Route.WATCH_LIST)


def route_for(
    split: SkillSplit,
    stability: StabilityBreakdown,
    confidence: ConfidenceBreakdown,
    *,
    core_covered: bool = False,
    lang: Lang = Lang.RU,
) -> RouteDecision:
    """Where this skill should go. Code decides; the methodist approves or overrides."""
    words = ROUTE_REASONS[lang]
    employers = max(stability.unique_employers, confidence.unique_employers)
    route = recommend(stability.total, split.kind, employers=employers,
                      enough_history=stability.enough_history)

    if route is Route.WATCH_LIST:
        reason = watch_reason(stability, employers, lang)
    else:
        reason = words[route].format(
            stability=stability.total, n=employers_phrase(employers, lang),
            need=WATCH_LIST_BELOW,
        )
    if route is Route.COURSE and (split.changing or split.product):
        reason = f"{reason} {words['product'].format(product=split.changing or split.product)}"

    core = None
    if route is Route.COURSE and not core_covered and split.changing:
        core = split.stable_core
        label = split.stable_label.get(lang.value, split.stable_core)
        reason = f"{reason} {words['core'].format(core=label)}"

    return RouteDecision(
        route=route,
        reason=reason,
        stability=stability,
        confidence=confidence,
        also_syllabus_core=core,
    )
