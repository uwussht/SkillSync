"""Inspect the AI layer without the API or the UI.

    python -m app.ai.cli doctor
    python -m app.ai.cli vacancies
    python -m app.ai.cli skill plc_diagnostics
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from app.ai.config import get_settings
from app.ai.fixtures import load_sample_vacancies
from app.ai.normalize.skills import get_registry
from app.ai.pipelines import analyze_vacancies
from app.ai.scoring import confidence_for_skill

SAMPLE_TODAY = date(2026, 6, 1)


def cmd_doctor(_args) -> int:
    s = get_settings()
    registry = get_registry()
    print("SkillSync AI layer")
    print(f"  provider     : {s.llm_provider}")
    print(f"  base url     : {s.llm_base_url}")
    print(f"  model        : {s.llm_model}")
    print(f"  api key      : {'set' if s.llm_api_key else 'NOT SET'}")
    print(f"  DEMO_MODE    : {'on' if s.demo_mode else 'off'}")
    print(f"  AI_RECORD    : {'on' if s.ai_record else 'off'}")
    print(f"  live calls   : {'yes' if s.enabled else 'no (cache / dictionary fallback)'}")
    print(f"  skills known : {len(registry.skills)}")
    print(f"  sample ads   : {len(load_sample_vacancies())}")
    return 0


def cmd_vacancies(_args) -> int:
    result = analyze_vacancies(load_sample_vacancies())
    data = result.data
    rows = data["vacancies"]
    print(f"analyzed {len(rows)} vacancies "
          f"(model: {result.meta.model}, demo_mode: {result.meta.demo_mode})")
    print(f"  counted      : {data['counted']}")
    print(f"  duplicates   : {len(data['duplicates'])} -> {', '.join(data['duplicates'])}")
    print(f"  irrelevant   : {len(data['irrelevant'])} -> {', '.join(data['irrelevant'])}")
    print(f"  employers    : {data['unique_employers']} unique")
    print(f"  quotes dropped (not verbatim): {result.dropped_quotes}")
    for warning in result.warnings:
        print(f"  ! {warning.code}: {warning.message}")

    demand: dict[str, set[str]] = {}
    for vacancy in rows:
        if not vacancy.relevant or vacancy.duplicate_of:
            continue
        for mention in vacancy.skills:
            demand.setdefault(mention.canonical, set()).add(vacancy.employer_key or "")
    registry = get_registry()
    print("\n  demand by unique employers (>=3 = in demand):")
    for key, employers in sorted(demand.items(), key=lambda kv: -len(kv[1])):
        mark = "IN DEMAND" if len(employers) >= 3 else "         "
        print(f"    {mark}  {len(employers):>2}  {registry.label(key, 'ru')}  [{key}]")
    return 0


def cmd_skill(args) -> int:
    rows = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    breakdown = confidence_for_skill(args.key, rows, today=SAMPLE_TODAY)
    registry = get_registry()
    print(f"{registry.label(args.key, 'ru')}  [{args.key}]")
    print(f"  unique employers   {breakdown.unique_employers:>3}  "
          f"-> {breakdown.unique_employers_points:>5} / 40")
    print(f"  newest posting     {breakdown.newest_posting_age_days} days  "
          f"-> {breakdown.recency_points:>5} / 20")
    print(f"  mentor confirms    {breakdown.mentor_confirmations:>3}  "
          f"-> {breakdown.mentor_points:>5} / 20")
    print(f"  direct evidence          -> {breakdown.direct_evidence_points:>5} / 20")
    print(f"  TOTAL {breakdown.total} ({breakdown.label.value})")
    print("\n  evidence (verbatim quotes only):")
    shown = 0
    for vacancy in rows:
        if vacancy.duplicate_of or not vacancy.relevant:
            continue
        if not any(s.canonical == args.key for s in vacancy.skills):
            continue
        for mention in vacancy.skills:
            if mention.canonical == args.key and mention.quote:
                print(f"    {vacancy.employer} ({vacancy.posted_at}): "
                      f"«{mention.quote.text.strip()}»")
                shown += 1
    if not shown:
        print("    (none)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ai.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="show AI configuration and data status").set_defaults(
        func=cmd_doctor
    )
    sub.add_parser("vacancies", help="analyze the sample vacancies").set_defaults(
        func=cmd_vacancies
    )
    skill = sub.add_parser("skill", help="confidence breakdown for one skill")
    skill.add_argument("key")
    skill.set_defaults(func=cmd_skill)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
