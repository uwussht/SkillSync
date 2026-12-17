"""DEMO_MODE: run the whole product with no network and nothing invented.

Two pipelines call the LLM — vacancy extraction and syllabus parsing. Everything else
(skill merging, quote checking, every score, gaps, suggestions, levels, lesson plans,
teachers, employer tests, versions and diffs) is deterministic Python and works offline
by construction.

So DEMO_MODE has exactly two jobs:

  * replay recorded answers for those two pipelines, byte for byte, from `cache/`;
  * when an answer was never recorded, fall back to the skill dictionary and *say so*,
    rather than quietly showing a weaker result as if it were the AI's.

`demo_status()` reports which answers are recorded, so nobody discovers a gap on stage.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.ai.config import CACHE_DIR, get_settings
from app.ai.llm import read_cache

# Pipelines that never call the model: no recording needed, no network possible.
DETERMINISTIC = [
    "skill normalization (kk/ru/en merging)",
    "duplicate detection and unique-employer counting",
    "quote verification",
    "confidence, match and readiness scores",
    "gap analysis and change suggestions",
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
    def ready(self) -> bool:
        """Can the demo run offline at full strength?"""
        return bool(self.tasks) and not self.missing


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
                detail="the parser already reads this file without the model",
            )
        )
    return statuses


def demo_status() -> DemoStatus:
    """Which recorded answers exist for the current model."""
    settings = get_settings()
    return DemoStatus(
        model=settings.llm_model,
        demo_mode=settings.demo_mode,
        api_key_set=bool(settings.llm_api_key),
        tasks=_vacancy_tasks() + _syllabus_tasks(),
    )


def cache_size() -> tuple[int, int]:
    """(files, bytes) currently recorded."""
    if not CACHE_DIR.exists():
        return 0, 0
    files = list(CACHE_DIR.glob("*.json"))
    return len(files), sum(f.stat().st_size for f in files)
