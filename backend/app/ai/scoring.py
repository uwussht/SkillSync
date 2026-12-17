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
    ConfidenceBreakdown,
    ConfidenceLabel,
    Coverage,
    GapStatus,
    MatchScore,
    MentorReview,
    SkillGap,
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
