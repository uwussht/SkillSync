"""Record the AI answers the *web app* asks for, so DEMO_MODE replays them on screen.

`scripts/record_demo.py` records what the pipelines ask when they run on the
fixtures. The screens do not go through the fixtures: steps 4-6 read the seeded
database, and the facts that come out of it differ from the fixture ones - a
different employer count, a different module title, a different quote order. The
cache key is the hash of those facts, so a fixture recording never replays for a
screen. This script walks the database instead, through the very services the
API calls, so every answer it writes lands under the key the UI will look up.

Needs a working LLM_API_KEY and DEMO_MODE off. Every answer is a real response
from the model, validated against its schema and put through the same guards -
nothing here is synthesised.

    cd backend
    DEMO_MODE=false LLM_API_KEY=... ../.venv/bin/python scripts/record_demo_app.py

Then commit `app/ai/cache/` and demo with DEMO_MODE=true and no network.
It is idempotent: an answer already on disk is skipped unless --force.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["explain", "wording"], default=None)
    parser.add_argument("--force", action="store_true",
                        help="ask again even when an answer is already cached")
    parser.add_argument("--lang", default="ru",
                        help="the language the demo runs in; the key includes it")
    args = parser.parse_args()

    from app.ai.config import get_settings
    from app.ai.llm import _cache_path  # noqa: PLC2701 - the recorder owns the cache
    from app.db import SessionLocal
    from app.models import ChangeProposal, SkillGap, Syllabus

    ai = get_settings()
    if ai.demo_mode:
        print("DEMO_MODE is on, so no call would leave the machine and nothing "
              "would be recorded. Run with DEMO_MODE=false.")
        return 2
    if not ai.llm_base_url.startswith(("http://", "https://")):
        print(f"LLM_BASE_URL is {ai.llm_base_url!r}, which is a host and not a URL. "
              "Every call would fail with \"Request URL is missing an 'http://' or "
              "'https://' protocol\". Set the whole endpoint in .env, e.g. "
              "LLM_BASE_URL=https://llm.alem.ai/v1")
        return 2
    if not ai.llm_api_key:
        print("No LLM_API_KEY. Put one in .env (scripts/set-key.ps1 does it "
              "without the key reaching your history) and run this again.")
        return 2

    print(f"recording against {ai.llm_base_url} as {ai.llm_model}, language {args.lang}\n")

    def on_disk() -> set[Path]:
        return set(_cache_path("x").parent.glob("*.json"))

    db = SessionLocal()
    recorded = failed = skipped = 0
    try:
        syllabus = db.query(Syllabus).filter(Syllabus.is_sample.is_(True)).first() \
            or db.query(Syllabus).first()
        if syllabus is None:
            print("No syllabus in the database. Seed it first: "
                  "../.venv/bin/python scripts/seed_db.py")
            return 2

        if args.only in (None, "explain"):
            from app.services.explain import explain

            gaps = db.query(SkillGap).filter(SkillGap.syllabus_id == syllabus.id).all()
            print(f"explanations behind {len(gaps)} gap(s) - steps 4 and 5")
            for gap in gaps:
                before = on_disk()
                print(f"  why {gap.skill.key:30}", end=" ", flush=True)
                answer = explain(db, syllabus, gap, language=args.lang, use_llm=True)
                wrote = bool(on_disk() - before)
                if answer.get("wording_from") == "model" and not wrote:
                    skipped += 1
                    print("already recorded")
                elif wrote:
                    recorded += 1
                    print("ok")
                else:
                    failed += 1
                    why = (answer.get("warnings") or [{}])[0].get("message", "no answer")
                    print(f"NOT SAVED: {why}")

        if args.only in (None, "wording"):
            from app.services.ai_assist import ask_about_change

            proposals = db.query(ChangeProposal).filter(
                ChangeProposal.syllabus_id == syllabus.id).all()
            print(f"\nwording of {len(proposals)} proposal(s) - step 6, \"Ask AI\"")
            for proposal in proposals:
                before = on_disk()
                print(f"  change {proposal.id:<4} {proposal.title[:40]:40}",
                      end=" ", flush=True)
                answer = ask_about_change(db, syllabus, proposal, language=args.lang)
                wrote = bool(on_disk() - before)
                if wrote:
                    recorded += 1
                    print("ok")
                elif answer["meta"].get("cache_hit"):
                    skipped += 1
                    print("already recorded")
                else:
                    failed += 1
                    print(f"NOT SAVED: {answer['meta'].get('error') or 'no answer'}")
    finally:
        db.close()

    print(f"\nrecorded {recorded}, skipped {skipped}, failed {failed}")
    if recorded:
        print("commit backend/app/ai/cache/ so the offline demo replays these.")
    return 1 if failed and not recorded else 0


if __name__ == "__main__":
    raise SystemExit(main())
