"""DEMO_MODE: run the whole product with no network and nothing invented.

Three pipelines can call the LLM — vacancy extraction, syllabus parsing and the
wording of change proposals. Everything else (skill merging, quote checking, every
score, gaps, which changes to propose, levels, lesson plans, teachers, employer tests,
versions and diffs) is deterministic Python and works offline by construction.

So DEMO_MODE has exactly two jobs:

  * replay recorded answers for those three pipelines, byte for byte, from `cache/`;
  * when an answer was never recorded, fall back to the skill dictionary and *say so*,
    rather than quietly showing a weaker result as if it were the AI's.

`demo_status()` reports which answers are recorded, so nobody discovers a gap on stage.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from datetime import date

from app.ai.config import CACHE_DIR, get_settings
from app.ai.llm import no_live_calls, read_cache

# The sample vacancies are dated against this day, so the demo reads the same offline.
SAMPLE_TODAY = date(2026, 6, 1)

# Pipelines that never call the model: no recording needed, no network possible.
DETERMINISTIC = [
    "skill normalization (kk/ru/en merging)",
    "duplicate detection and unique-employer counting",
    "quote verification",
    "confidence, match and readiness scores",
    "gap analysis and which changes to propose",
    "reading company requests",
    "splitting a skill into its stable and changing parts",
    "the stability score and the syllabus / course / watch-list route",
    "matching existing courses and building a short course",
    "levels, lesson plans and adaptations",
    "employer-test coverage and practice tests",
    "teacher recommendations",
    "versions, diffs and restore",
]


@dataclass
class TaskStatus:
    name: str
    cache_key: str | None
    cached: bool
    detail: str = ""
    # True when the deterministic path already covers this work, so the model is
    # only a fallback and nothing is lost if the answer was never recorded. The
    # sample syllabi are like this: the parser reads them, so `use_llm=True` never
    # reaches the model and there is no answer to record. Counting them as required
    # set a target the recorder cannot hit and `cli demo --check` could never pass.
    optional: bool = False


@dataclass
class DemoStatus:
    model: str
    demo_mode: bool
    api_key_set: bool
    tasks: list[TaskStatus] = field(default_factory=list)

    @property
    def recorded(self) -> int:
        return sum(1 for t in self.tasks if t.cached)

    @property
    def missing(self) -> list[TaskStatus]:
        return [t for t in self.tasks if not t.cached]

    @property
    def required(self) -> list[TaskStatus]:
        return [t for t in self.tasks if not t.optional]

    @property
    def missing_required(self) -> list[TaskStatus]:
        return [t for t in self.missing if not t.optional]

    @property
    def ready(self) -> bool:
        """Can the demo run offline at full strength?

        Optional answers do not count: where the deterministic path already does the
        work, a missing recording costs the demo nothing.
        """
        return bool(self.tasks) and not self.missing_required


def _vacancy_tasks() -> list[TaskStatus]:
    from app.ai.fixtures import load_sample_vacancies
    from app.ai.llm import cache_key, sanitize
    from app.ai.prompts.vacancy import VACANCY_INSTRUCTIONS

    settings = get_settings()
    statuses: list[TaskStatus] = []
    for vacancy in load_sample_vacancies():
        key = cache_key(
            "vacancy",
            VACANCY_INSTRUCTIONS + "\n" + sanitize(vacancy.raw_text),
            settings.llm_model,
        )
        statuses.append(
            TaskStatus(
                name=f"vacancy {vacancy.id} ({vacancy.employer})",
                cache_key=key,
                cached=read_cache(key) is not None,
            )
        )
    return statuses


def _syllabus_tasks() -> list[TaskStatus]:
    from app.ai.documents import read_path
    from app.ai.fixtures import DEMO_DIR
    from app.ai.llm import cache_key, sanitize
    from app.ai.pipelines.syllabus import LLM_INSTRUCTIONS

    settings = get_settings()
    statuses: list[TaskStatus] = []
    for name in ("syllabus.sample.docx", "syllabus.sample.pdf"):
        path = Path(DEMO_DIR) / name
        if not path.exists():
            continue
        document = read_path(path)
        key = cache_key(
            "syllabus",
            LLM_INSTRUCTIONS + "\n" + sanitize(document.text),
            settings.llm_model,
        )
        statuses.append(
            TaskStatus(
                name=f"syllabus {name}",
                cache_key=key,
                cached=read_cache(key) is not None,
                detail="the parser already reads this file; the model is only a "
                       "fallback for odd layouts, so there is nothing to record",
                optional=True,
            )
        )
    return statuses


def _explain_tasks() -> list[TaskStatus]:
    """The "Why?" wording for each decided skill.

    Optional: the templates answer in full, in all three languages, and the model is
    only allowed to reword what they already say. The button must never wait on a
    network call, so a missing recording here costs the demo nothing.
    """
    from app.ai.fixtures import (
        load_sample_courses, load_sample_mentor_reviews, load_sample_requests,
        load_sample_syllabus, load_sample_vacancies,
    )
    from app.ai.llm import cache_key, sanitize
    from app.ai.pipelines.explain import (
        EXPLAIN_INSTRUCTIONS, collect_facts, wording_prompt,
    )
    from app.ai.pipelines.gaps import analyze_gaps
    from app.ai.pipelines.mentors import analyze_mentor_reviews
    from app.ai.pipelines.requests import analyze_requests
    from app.ai.pipelines.routing import decide_all
    from app.ai.pipelines.vacancies import analyze_vacancies
    from app.ai.schemas import Lang

    settings = get_settings()
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                        analyze_mentor_reviews(load_sample_mentor_reviews()),
                        requests=requests, today=SAMPLE_TODAY)
    decisions = decide_all(gaps, vacancies, requests=requests,
                           courses=load_sample_courses(), today=SAMPLE_TODAY)

    statuses: list[TaskStatus] = []
    for decision in decisions:
        facts = collect_facts(decision.gap, decision.split,
                              asked_by=list(decision.asked_by), lang=Lang.RU)
        key = cache_key(
            "explain",
            EXPLAIN_INSTRUCTIONS + "\n" + sanitize(wording_prompt(facts, Lang.RU)),
            settings.llm_model,
        )
        statuses.append(TaskStatus(
            name=f"why {decision.gap.skill_key}",
            cache_key=key,
            cached=read_cache(key) is not None,
            detail="the templated answer is complete on its own",
            optional=True,
        ))
    return statuses


def _wording_tasks() -> list[TaskStatus]:
    """The AI wording of each proposed change. Optional: the templates work offline."""
    from app.ai.fixtures import (
        load_sample_mentor_reviews, load_sample_syllabus, load_sample_vacancies,
    )
    from app.ai.pipelines.enrich import wording_cache_key
    from app.ai.pipelines.gaps import analyze_gaps, suggest_changes
    from app.ai.pipelines.mentors import analyze_mentor_reviews
    from app.ai.pipelines.vacancies import analyze_vacancies

    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    gaps = analyze_gaps(syllabus, vacancies,
                        analyze_mentor_reviews(load_sample_mentor_reviews()),
                        today=SAMPLE_TODAY)
    suggestions = suggest_changes(syllabus, gaps)
    by_skill = {g.skill_key: g for g in gaps}
    titles = {m.id: m.title for m in syllabus.modules}

    statuses: list[TaskStatus] = []
    for suggestion in suggestions:
        key = wording_cache_key(
            suggestion,
            by_skill.get(suggestion.skill_key or ""),
            module_title=titles.get(suggestion.module_id, suggestion.module_id),
        )
        statuses.append(
            TaskStatus(
                name=f"wording {suggestion.id} ({suggestion.kind.value})",
                cache_key=key,
                cached=read_cache(key) is not None,
                detail="optional: the template wording works without the model",
            )
        )
    return statuses


def demo_status() -> DemoStatus:
    """Which recorded answers exist for the current model.

    The task builders run the pipelines to learn each call's cache key, and the
    vacancy pipeline calls the model once per advert. Asking what still needs
    recording must not itself spend the key, so the whole plan is built with
    live calls off: a cached answer is read, a missing one is simply missing,
    which is the question being asked.
    """
    settings = get_settings()
    with no_live_calls():
        tasks = (_vacancy_tasks() + _syllabus_tasks() + _wording_tasks()
                 + _explain_tasks())
    return DemoStatus(
        model=settings.llm_model,
        demo_mode=settings.demo_mode,
        api_key_set=bool(settings.llm_api_key),
        tasks=tasks,
    )


def cache_size() -> tuple[int, int]:
    """(files, bytes) currently recorded."""
    if not CACHE_DIR.exists():
        return 0, 0
    files = list(CACHE_DIR.glob("*.json"))
    return len(files), sum(f.stat().st_size for f in files)
