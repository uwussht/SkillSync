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
# A syllabus change is expensive and slow; a short course is cheap and quick.
# Stability decides which one a demanded skill deserves. Like every other number
# here it is computed in Python and shown with its parts, so a methodist can
# disagree with the reasoning rather than with a verdict.
VENDOR_NEUTRALITY_MAX = 40.0
DEMAND_HISTORY_MAX = 30.0
BREADTH_MAX = 20.0
CURRICULUM_FIT_MAX = 10.0

HISTORY_FULL_DAYS = 365      # asked for over a year or more: it is not a fad
HISTORY_ZERO_DAYS = 30       # first seen this month: no history at all
BREADTH_FULL_AT = 5

STABLE_FROM = 70.0
SHIFTING_FROM = 40.0

# What each kind of skill is worth on vendor neutrality.
NEUTRALITY_POINTS = {
    SkillKind.GENERAL: VENDOR_NEUTRALITY_MAX,
    SkillKind.PRODUCT_SPECIFIC: VENDOR_NEUTRALITY_MAX / 2,
    SkillKind.VERSIONED: 0.0,
}


def stability_label_for(total: float) -> StabilityLabel:
    if total >= STABLE_FROM:
        return StabilityLabel.STABLE
    if total >= SHIFTING_FROM:
        return StabilityLabel.SHIFTING
    return StabilityLabel.VOLATILE


def stability_for_skill(
    split: SkillSplit,
    vacancies: list[Vacancy],
    *,
    requests: list[CompanyRequest] | None = None,
    today: date | None = None,
    lang: Lang = Lang.RU,
) -> StabilityBreakdown:
    """How stable this demand is (0-100), with every part of the number shown."""
    today = today or date.today()
    requests = requests or []
    key = split.stable_core

    relevant = [
        v for v in counted(vacancies)
        if any(s.canonical == key for s in v.skills)
    ]
    employers = unique_employers(relevant)
    reasons: list[str] = []

    neutrality = NEUTRALITY_POINTS[split.kind]
    reasons.append(STABILITY_REASONS[lang][split.kind].format(
        product=split.changing or split.product or ""))

    dates = sorted(v.posted_at for v in relevant if v.posted_at)
    span = (dates[-1] - dates[0]).days if len(dates) >= 2 else 0
    if span >= HISTORY_FULL_DAYS:
        history = DEMAND_HISTORY_MAX
    elif span <= HISTORY_ZERO_DAYS:
        history = 0.0
    else:
        width = HISTORY_FULL_DAYS - HISTORY_ZERO_DAYS
        history = DEMAND_HISTORY_MAX * (span - HISTORY_ZERO_DAYS) / width
    reasons.append(STABILITY_REASONS[lang]["history"].format(days=span))

    breadth = min(len(employers) / BREADTH_FULL_AT, 1.0) * BREADTH_MAX
    reasons.append(STABILITY_REASONS[lang]["breadth"].format(n=len(employers)))

    # A core the skill dictionary already knows is one the programme can teach;
    # a key invented on the spot ("new:...") is not yet part of anyone's syllabus.
    known = not key.startswith("new:")
    fit = CURRICULUM_FIT_MAX if known else 0.0
    if not known:
        reasons.append(STABILITY_REASONS[lang]["unknown_core"])

    total = round(neutrality + history + breadth + fit, 1)
    return StabilityBreakdown(
        vendor_neutrality_points=round(neutrality, 1),
        demand_history_points=round(history, 1),
        breadth_points=round(breadth, 1),
        curriculum_fit_points=fit,
        total=total,
        label=stability_label_for(total),
        demand_span_days=span,
        unique_employers=len(employers),
        kind=split.kind,
        reasons=reasons,
    )


STABILITY_REASONS: dict = {
    Lang.RU: {
        SkillKind.GENERAL: "Навык не привязан к продукту одного поставщика.",
        SkillKind.PRODUCT_SPECIFIC: "Привязан к продукту «{product}».",
        SkillKind.VERSIONED: "Привязан к версии продукта «{product}» — она сменится.",
        "history": "Спрос прослеживается {days} дн.",
        "breadth": "Запрашивают работодателей: {n}.",
        "unknown_core": "Базовый навык пока не описан в справочнике.",
    },
    Lang.KK: {
        SkillKind.GENERAL: "Дағды бір жеткізушінің өніміне байланбаған.",
        SkillKind.PRODUCT_SPECIFIC: "«{product}» өніміне байланған.",
        SkillKind.VERSIONED: "«{product}» нұсқасына байланған — ол ауысады.",
        "history": "Сұраныс {days} күн бойы байқалады.",
        "breadth": "Сұрайтын жұмыс берушілер: {n}.",
        "unknown_core": "Негізгі дағды анықтамалықта әзірге жоқ.",
    },
    Lang.EN: {
        SkillKind.GENERAL: "Not tied to any one vendor's product.",
        SkillKind.PRODUCT_SPECIFIC: "Tied to the product \u00ab{product}\u00bb.",
        SkillKind.VERSIONED: "Tied to the release \u00ab{product}\u00bb, which will change.",
        "history": "Demand has been visible for {days} days.",
        "breadth": "Employers asking: {n}.",
        "unknown_core": "The stable core is not in the skill dictionary yet.",
    },
}


# --------------------------------------------------------------------------- #
# The route: syllabus, course or watch list
# --------------------------------------------------------------------------- #
# Three outcomes, decided from two numbers that are already on screen:
#
#   demand (unique employers)   ->  is it worth teaching at all?
#   stability                   ->  will it still be true in four years?
#
#   not in demand                       -> WATCH_LIST: keep counting, change nothing
#   in demand and stable                -> SYLLABUS:   the programme itself
#   in demand and shifting/volatile     -> COURSE:     a short course that can be
#                                                      rewritten when the release moves,
#                                                      plus the stable core in the
#                                                      syllabus when it is missing
ROUTE_REASONS: dict = {
    Lang.RU: {
        Route.WATCH_LIST: "Пока {n} работодателей из {need}. Наблюдаем, программу не меняем.",
        Route.SYLLABUS: "Устойчивый навык ({stability} из 100) и спрос от {n} работодателей — можно вносить в программу.",
        Route.COURSE: "Спрос есть ({n} работодателей), но навык привязан к «{product}» ({stability} из 100) — короткий курс, а не программа.",
        "core": "Базовый навык «{core}» при этом стоит добавить в программу.",
        "syllabus_young": "Навык не привязан к продукту, спрос от {n} работодателей — место в программе. Устойчивость пока {stability} из 100: спрос молодой, перепроверьте через семестр.",
    },
    Lang.KK: {
        Route.WATCH_LIST: "Әзірге {need} жұмыс берушінің {n}-уі. Бақылаймыз, бағдарламаны өзгертпейміз.",
        Route.SYLLABUS: "Тұрақты дағды (100-ден {stability}) және {n} жұмыс берушінің сұранысы — бағдарламаға енгізуге болады.",
        Route.COURSE: "Сұраныс бар ({n} жұмыс беруші), бірақ дағды «{product}» өніміне байланған (100-ден {stability}) — қысқа курс.",
        "core": "Негізгі «{core}» дағдысын бағдарламаға қосқан жөн.",
        "syllabus_young": "Дағды өнімге байланбаған, {n} жұмыс беруші сұрайды — орны бағдарламада. Тұрақтылық әзірге 100-ден {stability}: сұраныс жас, бір семестрден кейін тексеріңіз.",
    },
    Lang.EN: {
        Route.WATCH_LIST: "Only {n} of {need} employers so far. Keep watching; change nothing.",
        Route.SYLLABUS: "Stable ({stability} of 100) and asked for by {n} employers - it can go into the programme.",
        Route.COURSE: "Real demand ({n} employers), but tied to \u00ab{product}\u00bb ({stability} of 100) - a short course, not the programme.",
        "core": "The stable core \u00ab{core}\u00bb is worth adding to the programme as well.",
        "syllabus_young": "Not tied to a product and asked for by {n} employers, so it belongs in the programme. Stability is only {stability} of 100: the demand is young, re-check next term.",
    },
}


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

    if employers < IN_DEMAND_MIN_EMPLOYERS:
        return RouteDecision(
            route=Route.WATCH_LIST,
            reason=words[Route.WATCH_LIST].format(n=employers, need=IN_DEMAND_MIN_EMPLOYERS),
            stability=stability,
            confidence=confidence,
        )

    # Nothing is moving: there is no changing part to put in a course, so the only
    # question left is whether to teach it, and demand has already answered that.
    # A general skill can score below 70 simply for being young in the data; that is
    # a reason to say so on screen, not a reason to invent a product course for it.
    if not split.changing and split.kind is SkillKind.GENERAL:
        reason = (
            words[Route.SYLLABUS].format(stability=stability.total, n=employers)
            if stability.label is StabilityLabel.STABLE
            else words["syllabus_young"].format(stability=stability.total, n=employers)
        )
        return RouteDecision(
            route=Route.SYLLABUS, reason=reason, stability=stability, confidence=confidence,
        )

    if stability.label is StabilityLabel.STABLE:
        return RouteDecision(
            route=Route.SYLLABUS,
            reason=words[Route.SYLLABUS].format(stability=stability.total, n=employers),
            stability=stability,
            confidence=confidence,
        )

    reason = words[Route.COURSE].format(
        n=employers,
        product=split.changing or split.product or split.raw_text,
        stability=stability.total,
    )
    core = None if core_covered else split.stable_core
    if core:
        label = split.stable_label.get(lang.value, split.stable_core)
        reason = f"{reason} {words['core'].format(core=label)}"
    return RouteDecision(
        route=Route.COURSE,
        reason=reason,
        stability=stability,
        confidence=confidence,
        also_syllabus_core=core,
    )
