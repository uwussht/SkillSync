"""Record real AI answers so DEMO_MODE can replay them offline.

Needs a working LLM_API_KEY. Every answer it writes is a real response from the model,
validated against the schema — nothing is synthesised here. Run it once, commit
`app/ai/cache/`, then demo with DEMO_MODE=1 and no network.

    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py
    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py --only vacancies
    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py --only wording
    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py --only explain

The script is idempotent: an answer already in the cache is skipped unless --force.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only",
                        choices=["vacancies", "syllabus", "wording", "explain"],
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

    from app.ai.config import CACHE_DIR
    from app.ai.llm import no_live_calls, read_cache

    settings = get_settings()
    if not settings.llm_api_key:
        print("LLM_API_KEY is not set — nothing can be recorded.\n"
              "Set it in .env or in the environment and run this again.")
        return 2
    set_client(None)
    print(f"recording with model {settings.llm_model} at {settings.llm_base_url}")
    print(f"writing to {CACHE_DIR}")
    worst = settings.llm_timeout_s * (settings.llm_max_retries + 1)
    print(f"about 35 calls, one at a time; each waits up to {settings.llm_timeout_s:.0f}s "
          f"and retries {settings.llm_max_retries}x,\nso a single bad call can sit "
          f"quiet for {worst:.0f}s before it reports. Ctrl+C is safe -\nevery answer is "
          "written as it arrives, and re-running fetches only what is missing.\n")

    recorded = failed = skipped = 0
    before = demo_status()
    cached_keys = {t.cache_key for t in before.tasks if t.cached}

    def on_disk() -> set[str]:
        return {p.name for p in CACHE_DIR.glob("*.json")} if CACHE_DIR.exists() else set()

    capped = ""

    def fail(message: str) -> None:
        """Print a failure, and remember a daily cap so the summary can say so."""
        nonlocal capped
        if not capped and re.search(r"per day|RPD|TPD|daily", message, re.I):
            match = re.search(r"try again in [^.]+", message, re.I)
            capped = match.group(0) if match else "see the message above"
        print(f"FAILED: {message}")

    def announce(label: str) -> None:
        """Name the item before the call, not after it.

        Each line was printed once its call came back, so the first model call
        left the screen silent for as long as it took - and with a 60s timeout
        and two retries that is three minutes of nothing, which reads exactly
        like a hang. The label goes out first now and the outcome finishes the
        line.
        """
        print(f"  {label:<34} ", end="", flush=True)

    def wrote(seen_before: set[str], key: str | None = None) -> bool:
        """Is this item's answer in the cache now?

        A pipeline can finish without an error and record nothing - a syllabus that
        parses structurally never calls the model at all. Counting "no error" as
        "recorded" let this script report success while the cache stayed empty and
        `cli demo --check` still failed, with nothing to explain the contradiction.

        A new file is not the only way to be covered, though. Two sample adverts
        are word-for-word duplicates of two others, so they share a cache key:
        the answer is already on disk and nothing new appears. Where the caller
        knows the key, those count as recorded instead of looking like failures.
        """
        if key is not None and read_cache(key) is not None:
            return True
        return bool(on_disk() - seen_before)

    if args.only in (None, "vacancies"):
        from app.ai.fixtures import load_sample_vacancies
        from app.ai.pipelines.vacancies import extract_vacancy

        # demo_status names these "vacancy <id> (<employer>)", so the id is the
        # second word. Matching on the end of the name instead compared the id
        # against the employer, matched nothing, and re-fetched all 25 adverts on
        # every run - paying for answers that were already on disk.
        by_id = {t.name.split(" ")[1]: t for t in before.tasks
                 if t.name.startswith("vacancy ")}
        keys_this_run: set[str] = set()

        for vacancy in load_sample_vacancies():
            task = by_id.get(vacancy.id)
            if task is not None and task.cached and not args.force:
                skipped += 1
                continue
            seen = on_disk()
            announce(vacancy.id)
            result = extract_vacancy(vacancy)
            key = result.meta.cache_key
            if result.meta.error:
                failed += 1
                fail(result.meta.error)
            elif not wrote(seen, key):
                failed += 1
                print("NOT SAVED: the call left no answer in the cache")
            else:
                recorded += 1
                # Two sample adverts repeat two others word for word. That is a
                # shared cache key, not an advert already recorded earlier.
                note = "  (same text as an earlier advert)" if key in keys_this_run else ""
                print(f"ok  {vacancy.employer}{note}")
            keys_this_run.add(key)

    if args.only in (None, "syllabus"):
        from app.ai.documents import read_path
        from app.ai.fixtures import DEMO_DIR
        from app.ai.pipelines.syllabus import parse_syllabus

        for name in ("syllabus.sample.docx", "syllabus.sample.pdf"):
            path = Path(DEMO_DIR) / name
            if not path.exists():
                continue
            seen = on_disk()
            announce(name)
            result = parse_syllabus(read_path(path), use_llm=True)
            if result.meta.error:
                failed += 1
                fail(result.meta.error)
            elif not wrote(seen):
                # Not a failure: this document parsed without needing the model.
                skipped += 1
                print("skipped: parsed structurally, no model call to record")
            else:
                recorded += 1
                print("ok")

    if args.only in (None, "wording"):
        from app.ai.demo import SAMPLE_TODAY
        from app.ai.fixtures import (
            load_sample_mentor_reviews, load_sample_syllabus, load_sample_vacancies,
        )
        from app.ai.pipelines.enrich import enrich_suggestion
        from app.ai.pipelines.gaps import analyze_gaps, suggest_changes
        from app.ai.pipelines.mentors import analyze_mentor_reviews
        from app.ai.pipelines.vacancies import analyze_vacancies

        # Working out which suggestions exist re-runs the vacancy pipeline, which
        # calls the model once per advert - 25 live calls, for answers recorded
        # minutes earlier in this same run. The adverts are already in the cache
        # by now, so read them.
        syllabus = load_sample_syllabus()
        with no_live_calls():
            vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
            gaps = analyze_gaps(syllabus, vacancies,
                                analyze_mentor_reviews(load_sample_mentor_reviews()),
                                today=SAMPLE_TODAY)
            suggestions = list(suggest_changes(syllabus, gaps))
        by_skill = {g.skill_key: g for g in gaps}
        titles = {m.id: m.title for m in syllabus.modules}

        for suggestion in suggestions:
            seen = on_disk()
            announce(suggestion.id)
            _, meta, warnings = enrich_suggestion(
                suggestion,
                by_skill.get(suggestion.skill_key or ""),
                module_title=titles.get(suggestion.module_id, suggestion.module_id),
            )
            if meta.cache_key in cached_keys and not args.force:
                skipped += 1
                print("already recorded")
                continue
            if meta.error:
                failed += 1
                fail(meta.error)
            elif not wrote(seen):
                failed += 1
                print("NOT SAVED: the call left no answer in the cache")
            else:
                recorded += 1
                rejected = len([w for w in warnings
                                if w.code == "ai_wording_rejected"])
                note = f"  ({rejected} field(s) rejected by the guards)" if rejected else ""
                print(f"ok{note}")

    if args.only in (None, "explain"):
        from app.ai.demo import SAMPLE_TODAY
        from app.ai.fixtures import (
            load_sample_courses, load_sample_mentor_reviews, load_sample_requests,
            load_sample_syllabus, load_sample_vacancies,
        )
        from app.ai.pipelines.explain import explain_gap_with_ai
        from app.ai.pipelines.gaps import analyze_gaps
        from app.ai.pipelines.mentors import analyze_mentor_reviews
        from app.ai.pipelines.requests import analyze_requests
        from app.ai.pipelines.routing import decide_all
        from app.ai.pipelines.vacancies import analyze_vacancies

        # Same again: the plan is read from what is already recorded, and only
        # the explanations themselves are fetched.
        with no_live_calls():
            vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
            requests = analyze_requests(load_sample_requests()).data["requests"]
            gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                                analyze_mentor_reviews(load_sample_mentor_reviews()),
                                requests=requests, today=SAMPLE_TODAY)
            decisions = decide_all(gaps, vacancies, requests=requests,
                                   courses=load_sample_courses(), today=SAMPLE_TODAY)

        for decision in decisions:
            name = f"why {decision.gap.skill_key}"
            if any(t.cache_key in cached_keys for t in before.tasks
                   if t.name == name) and not args.force:
                skipped += 1
                continue
            seen = on_disk()
            announce(name)
            result = explain_gap_with_ai(
                decision.gap, decision.split,
                asked_by=list(decision.asked_by), today=SAMPLE_TODAY)
            rejected = [w for w in result.warnings if w.code == "ai_wording_rejected"]
            if not wrote(seen):
                failed += 1
                why = result.warnings[0].message if result.warnings else "no answer"
                print(f"NOT SAVED: {why}")
            else:
                recorded += 1
                note = f"  ({len(rejected)} field(s) rejected by the guards)" \
                    if rejected else ""
                print(f"ok{note}")

    files, size = cache_size()
    print(f"\nrecorded {recorded}, skipped {skipped}, failed {failed}")
    if capped:
        # A per-day cap is the one failure worth naming twice: nothing here can
        # fix it, and re-running straight away only spends the next window.
        print("\nThe provider's DAILY limit is spent, so nothing more can be")
        print(f"recorded until it reopens: {capped}")
        print("The app still runs: every missing answer falls back to a")
        print("deterministic result, and `cli demo --check` lists which.")
    print(f"cache now holds {files} answers ({size / 1024:.0f} KB) in {CACHE_DIR}")

    # The script's own summary must not be able to disagree with the readiness
    # screen the demo is checked against, so ask it rather than claim.
    after = demo_status()
    print(f"readiness: {after.recorded} of {len(after.tasks)} answers recorded")
    if after.missing:
        print(f"  {len(after.missing)} still missing, first few:")
        for task in after.missing[:5]:
            print(f"    - {task.name}")
        print("  re-run this script, or `cli demo` to see them all")
    else:
        print("  offline ready: commit the cache directory and demo with DEMO_MODE=1")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
