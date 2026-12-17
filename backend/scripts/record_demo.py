"""Record real AI answers so DEMO_MODE can replay them offline.

Needs a working LLM_API_KEY. Every answer it writes is a real response from the model,
validated against the schema — nothing is synthesised here. Run it once, commit
`app/ai/cache/`, then demo with DEMO_MODE=1 and no network.

    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py
    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py --only vacancies
    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py --only wording

The script is idempotent: an answer already in the cache is skipped unless --force.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["vacancies", "syllabus", "wording"],
                        default=None)
    parser.add_argument("--force", action="store_true",
                        help="re-record answers that are already cached")
    args = parser.parse_args()

    # Recording means: call the model for real and write what it returns.
    os.environ["AI_RECORD"] = "1"
    os.environ["DEMO_MODE"] = "0"

    from app.ai.config import reset_settings_cache
    reset_settings_cache()

    from app.ai.config import get_settings
    from app.ai.demo import cache_size, demo_status
    from app.ai.llm import set_client

    settings = get_settings()
    if not settings.llm_api_key:
        print("LLM_API_KEY is not set — nothing can be recorded.\n"
              "Set it in .env or in the environment and run this again.")
        return 2
    set_client(None)
    print(f"recording with model {settings.llm_model} at {settings.llm_base_url}")

    recorded = failed = skipped = 0
    before = demo_status()
    cached_keys = {t.cache_key for t in before.tasks if t.cached}

    if args.only in (None, "vacancies"):
        from app.ai.fixtures import load_sample_vacancies
        from app.ai.pipelines.vacancies import extract_vacancy

        for vacancy in load_sample_vacancies():
            result = extract_vacancy(vacancy)
            key = result.meta.cache_key
            if key in cached_keys and not args.force:
                skipped += 1
                continue
            if result.meta.error:
                failed += 1
                print(f"  FAILED  {vacancy.id}: {result.meta.error}")
            else:
                recorded += 1
                print(f"  ok      {vacancy.id}  {vacancy.employer}")

    if args.only in (None, "syllabus"):
        from app.ai.documents import read_path
        from app.ai.fixtures import DEMO_DIR
        from app.ai.pipelines.syllabus import parse_syllabus

        for name in ("syllabus.sample.docx", "syllabus.sample.pdf"):
            path = Path(DEMO_DIR) / name
            if not path.exists():
                continue
            result = parse_syllabus(read_path(path), use_llm=True)
            if result.meta.error:
                failed += 1
                print(f"  FAILED  {name}: {result.meta.error}")
            else:
                recorded += 1
                print(f"  ok      {name}")

    if args.only in (None, "wording"):
        from app.ai.demo import SAMPLE_TODAY
        from app.ai.fixtures import (
            load_sample_mentor_reviews, load_sample_syllabus, load_sample_vacancies,
        )
        from app.ai.pipelines.enrich import enrich_suggestion
        from app.ai.pipelines.gaps import analyze_gaps, suggest_changes
        from app.ai.pipelines.mentors import analyze_mentor_reviews
        from app.ai.pipelines.vacancies import analyze_vacancies

        syllabus = load_sample_syllabus()
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        gaps = analyze_gaps(syllabus, vacancies,
                            analyze_mentor_reviews(load_sample_mentor_reviews()),
                            today=SAMPLE_TODAY)
        by_skill = {g.skill_key: g for g in gaps}
        titles = {m.id: m.title for m in syllabus.modules}

        for suggestion in suggest_changes(syllabus, gaps):
            _, meta, warnings = enrich_suggestion(
                suggestion,
                by_skill.get(suggestion.skill_key or ""),
                module_title=titles.get(suggestion.module_id, suggestion.module_id),
            )
            if meta.cache_key in cached_keys and not args.force:
                skipped += 1
                continue
            if meta.error:
                failed += 1
                print(f"  FAILED  {suggestion.id}: {meta.error}")
            else:
                recorded += 1
                rejected = len([w for w in warnings
                                if w.code == "ai_wording_rejected"])
                note = f"  ({rejected} field(s) rejected by the guards)" if rejected else ""
                print(f"  ok      {suggestion.id}{note}")

    files, size = cache_size()
    print(f"\nrecorded {recorded}, skipped {skipped}, failed {failed}")
    print(f"cache now holds {files} answers ({size / 1024:.0f} KB) in app/ai/cache/")
    print("commit that directory, then demo with DEMO_MODE=1")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
