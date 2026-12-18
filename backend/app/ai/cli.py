"""Inspect the AI layer without the API or the UI.

    python -m app.ai.cli doctor
    python -m app.ai.cli vacancies
    python -m app.ai.cli skill plc_diagnostics
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from app.ai.llm import _http_message
from app.ai.config import get_settings
from app.ai.fixtures import (
    load_sample_courses,
    load_sample_employer_test,
    load_sample_requests,
    sample_region,
    load_sample_mentor_reviews,
    load_sample_syllabus,
    load_sample_teachers,
    load_sample_vacancies,
)
from app.ai.normalize.skills import get_registry
from app.ai.pipelines import (
    analyze_employer_test,
    build_level_options,
    level_summary,
    apply_suggestions,
    compare_versions,
    create_version,
    diff_syllabi,
    parse_syllabus,
    restore_version,
    total_hours,
    recommend_teachers,
    analyze_gaps,
    generate_practice_test,
    readiness_with_suggestions,
    suggest_from_test,
    analyze_mentor_reviews,
    analyze_vacancies,
    suggest_changes,
)
from app.ai.schemas import Coverage, GapStatus, Lang, SuggestionStatus
from app.ai.scoring import confidence_for_skill, projected_match_score

SAMPLE_TODAY = date(2026, 6, 1)
FIXTURES_DIR = Path(__file__).resolve().parents[3] / "data" / "demo"


def _key_state(key: str | None) -> str:
    """Say whether a key is there and whether it is usable, never what it is.

    A key pasted from a browser can arrive with a newline or a zero-width
    character attached. The provider then answers 401, or the HTTP library
    refuses to build the header at all, and neither failure mentions the real
    cause. Length and shape are enough to spot it without printing a secret.
    """
    if not key:
        return "NOT SET"
    bad = [c for c in key if ord(c) < 0x20 or ord(c) == 0x7F
           or c in "\u00a0\u200b\u200c\u200d\ufeff"]
    if bad:
        return (f"set, {len(key)} characters - but it carries "
                f"{len(bad)} invisible character(s); re-run scripts/set-key.ps1")
    if key != key.strip():
        return f"set, {len(key)} characters - but padded with spaces; re-run set-key"
    return f"set, {len(key)} characters"


def cmd_models(_args) -> int:
    """Ask the provider which models this key may use.

    A 404 from chat/completions says the endpoint is there and the model name is
    not. The only way to settle that is to ask the provider for its list, and the
    answer doubles as proof the key works at all. The key is never printed.
    """
    import httpx

    s = get_settings()
    if not s.llm_api_key:
        print("No LLM_API_KEY configured - nothing to ask with.")
        return 1
    url = s.llm_base_url.rstrip("/") + "/models"
    print(f"asking {url}")
    try:
        with httpx.Client(timeout=s.llm_timeout_s) as client:
            resp = client.get(url, headers={
                "Authorization": f"Bearer {s.llm_api_key}"})
    except Exception as exc:  # noqa: BLE001 - a network message is the answer here
        print(f"  could not reach the provider: {exc}")
        return 1
    if resp.status_code >= 400:
        print(f"  {_http_message(resp, s.llm_model, url)}")
        return 1

    names = []
    try:
        for row in resp.json().get("data", []):
            name = row.get("id") or ""
            names.append(name.split("/")[-1] if name.startswith("models/") else name)
    except Exception:  # noqa: BLE001 - an unexpected shape is still an answer
        print(f"  the provider answered, but not with a model list: {resp.text[:200]}")
        return 1

    if not names:
        print("  the key works, but the provider listed no models.")
        return 1
    print(f"  the key works. {len(names)} model(s):")
    for name in sorted(names):
        mark = "  <- configured" if name == s.llm_model else ""
        print(f"    {name}{mark}")
    if s.llm_model not in names:
        print(f"\n  LLM_MODEL is {s.llm_model!r}, which is NOT in that list.")
        print("  That is what a 404 from chat/completions means. Set LLM_MODEL in")
        print("  .env to one of the names above.")
        return 1
    return 0


def cmd_doctor(_args) -> int:
    s = get_settings()
    registry = get_registry()
    print("SkillSync AI layer")
    print(f"  provider     : {s.llm_provider}")
    print(f"  base url     : {s.llm_base_url}")
    print(f"  model        : {s.llm_model}")
    print(f"  api key      : {_key_state(s.llm_api_key)}")
    print(f"  DEMO_MODE    : {'on' if s.demo_mode else 'off'}")
    print(f"  AI_RECORD    : {'on' if s.ai_record else 'off'}")
    print(f"  live calls   : {'yes' if s.enabled else 'no (cache / dictionary fallback)'}")
    print(f"  skills known : {len(registry.skills)}")
    print(f"  sample ads   : {len(load_sample_vacancies())}")

    # There are two LLM clients: this layer's, and the API's own in
    # app/services/llm.py, which serves lesson plans, practice tests and skill
    # splits from app/seed/demo_ai/. They read the same LLM_* variables but keep
    # separate caches, so one key configured and one not is a state worth seeing
    # in one place rather than discovering on demo day.
    try:
        from app.services.llm import status as api_status
    except Exception as exc:                      # pragma: no cover - import guard
        print(f"\n  API layer    : could not be read ({exc})")
        return 0
    api = api_status()
    print("\nSkillSync API layer (app/services/llm.py)")
    print(f"  provider     : {api['provider']}")
    print(f"  model        : {api['model'] or '(DEMO_MODE: no model)'}")
    print(f"  api key      : {'set' if api['api_key_configured'] else 'NOT SET'}")
    print(f"  DEMO_MODE    : {'on' if api['demo_mode'] else 'off'}")
    print(f"  demo answers : {len(api['cached_tasks'])} "
          f"({', '.join(api['cached_tasks'])})")
    return 0


def cmd_vacancies(_args) -> int:
    result = analyze_vacancies(load_sample_vacancies(), region=sample_region())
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
    rows = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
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


def cmd_gaps(args) -> int:
    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
    suggestions = suggest_changes(syllabus, gaps, lang=lang)

    wording_warnings = []
    if args.ai:
        from app.ai.pipelines.enrich import enrich_suggestions

        suggestions, wording_warnings = enrich_suggestions(
            suggestions, gaps, lang=lang,
            modules={m.id: m.title for m in syllabus.modules},
        )

    print(f"{syllabus.specialty} — {syllabus.region}")
    print(f"{len(syllabus.modules)} modules, "
          f"{sum(m.hours_total for m in syllabus.modules):g} hours\n")
    print("  status      emp  conf  skill")
    for gap in gaps:
        mark = "GAP " if gap.status is GapStatus.TO_ADD and gap.in_demand else "    "
        print(f"  {mark}{gap.status.value:<12}{gap.unique_employers:>3}  "
              f"{gap.confidence.total:>5}  {gap.label.get(lang.value, gap.skill_key)}")

    score = projected_match_score(gaps, suggestions)
    print(f"\n  match score: {score.score}%  "
          f"({score.covered}/{score.in_demand_total} in-demand skills covered)")
    accepted = [s for s in suggestions if s.status is SuggestionStatus.ACCEPTED]
    print(f"  if all {len(suggestions)} suggestions were accepted: "
          f"{projected_match_score(gaps, [s.model_copy(update={'status': SuggestionStatus.ACCEPTED}) for s in suggestions]).projected_score}%")
    print(f"  (accepted so far: {len(accepted)})")

    print(f"\n  {len(suggestions)} suggestions, all PENDING until the methodist acts:")
    for suggestion in suggestions[:args.show]:
        print(f"\n  [{suggestion.kind.value}] {suggestion.title}")
        print(f"    module      : {suggestion.module_id}  "
              f"({'+%g h' % suggestion.hours_delta if suggestion.hours_delta else 'no hours'})")
        print(f"    why         : {suggestion.rationale}")
        for comp in suggestion.compensations:
            print(f"    compensate  : {comp.topic_title}: "
                  f"{comp.hours_from:g} -> {comp.hours_to:g} h")
        for warning in suggestion.warnings:
            print(f"    ! {warning.code}: {warning.message}")
        for item in suggestion.evidence[:3]:
            who = item.quote.employer or item.quote.source_id
            print(f"    evidence    : {who}: «{item.quote.text.strip()}»")

    if args.ai:
        print("\n  AI wording:")
        if not wording_warnings:
            print("    every generated text passed the guards")
        for warning in wording_warnings:
            print(f"    ! {warning.code}: {warning.message}")
    return 0


def cmd_test(args) -> int:
    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    employer_test = load_sample_employer_test()

    blocked = analyze_employer_test(employer_test, syllabus, lang=lang)
    print(f"upload check: ok={blocked.ok}  -> {blocked.warnings[0].message}")

    employer_test.permission_confirmed = True
    result = analyze_employer_test(employer_test, syllabus, lang=lang)
    readiness = result.data["readiness"]
    print(f"\n{employer_test.company} — {employer_test.position}")
    print(f"  {len(employer_test.tasks)} tasks, "
          f"{sum(t.points or 0 for t in employer_test.tasks):g} points, "
          f"passing score {employer_test.passing_score:g}")
    print(f"  covered {result.data['counts']['covered']}, "
          f"partly {result.data['counts']['partly_covered']}, "
          f"not covered {result.data['counts']['not_covered']}")

    for task in employer_test.tasks:
        if task.coverage is Coverage.COVERED:
            continue
        print(f"   {task.number:>2}. [{task.coverage.value:<14}] "
              f"{(task.skill or '—'):<34} {task.explanation[:70]}")

    suggestions = suggest_from_test(employer_test, syllabus, lang=lang)
    accepted = [s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
                for s in suggestions]
    after = readiness_with_suggestions(employer_test, accepted)
    print(f"\n  readiness now {readiness.score}%  ->  "
          f"if all {len(suggestions)} suggestions accepted {after.projected_score}%")
    print(f"  {readiness.note}")

    print("\n  top suggestions from this test:")
    for suggestion in suggestions[:2]:
        print(f"    {suggestion.title}")
        print(f"      {suggestion.rationale[:150]}")

    practice = generate_practice_test(employer_test, lang=lang)
    print(f"\n  practice test: {len(practice.data.tasks)} new tasks, "
          f"none copied from the company")
    for task in practice.data.tasks[:2]:
        print(f"    {task.number}. [{task.level.value}] {task.text[:80]}")
    return 0


def cmd_levels(args) -> int:
    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    plans = build_level_options(args.key, syllabus, vacancies, lang=lang)
    if not plans:
        print(f"no module found for {args.key}")
        return 1
    summary = level_summary(plans)
    print(f"{get_registry().label(args.key, lang)}  [{args.key}]")
    print(f"  AI recommends: {summary['recommended']}  "
          f"(hours per level: {summary['hours']})")
    print("  The methodist chooses; nothing is applied automatically.\n")

    for plan in plans:
        mark = "RECOMMENDED" if plan.recommended else "           "
        elective = "  (elective / advanced)" if plan.is_elective else ""
        print(f"  {mark}  {plan.level.value.upper()}{elective}")
        print(f"    outcome    : {plan.outcome}")
        print(f"    hours      : {plan.hours_theory:g} theory + "
              f"{plan.hours_practice:g} practice")
        for step in plan.steps:
            print(f"      {step.order}. [{step.kind:<10}] {step.hours:>4g} h  {step.title}")
        print(f"    assessment : {plan.assessment_task}")
        print(f"    rubric     : {', '.join(r.criterion for r in plan.rubric)}")
        if plan.prerequisites:
            print(f"    needs first: {', '.join(plan.prerequisites)}")
        for warning in plan.warnings:
            print(f"    ! {warning.severity}/{warning.code}: {warning.message}")
        if args.adaptations:
            for adaptation in plan.adaptations:
                print(f"    adapt [{adaptation.need:<8}] {adaptation.description}")
        print()
    return 0


def cmd_flags(_args) -> int:
    rows = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    flagged = [(v, f) for v in rows for f in v.inclusivity_flags]
    print(f"{len(flagged)} requirement(s) flagged for human review "
          f"in {len({v.id for v, _ in flagged})} vacancies")
    print("  Flagged for a person to look at. No vacancy is rejected automatically.\n")
    for vacancy, flag in flagged:
        print(f"  {vacancy.id} {vacancy.employer} [{flag.category}]")
        print(f"    «{flag.quote.text}»")
        print(f"    {flag.explanation}")
    return 0


def cmd_teachers(args) -> int:
    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    teachers = load_sample_teachers()
    modules = [m for m in syllabus.modules if not args.module or m.id == args.module]
    registry = get_registry()

    print(f"{len(teachers)} teachers in the database "
          f"(free hours: {sum(t.free_hours for t in teachers):g})\n")
    for module in modules:
        extra = ["plc_diagnostics"] if module.id == "m3" else None
        result = recommend_teachers(module, teachers, lang=lang, extra_skills=extra)
        print(f"{module.id}  {module.title}  ({module.hours_total:g} h)")
        print(f"  needs: "
              f"{', '.join(registry.label(k, lang) for k in result.required_skills)}")
        for rank, rec in enumerate(result.recommendations, start=1):
            print(f"   {rank}. {rec.score:>5}  {rec.full_name}")
            print(f"        skills {rec.skill_fit}/40  level {rec.level_fit}/25  "
                  f"language {rec.language_fit}/15  hours {rec.hours_fit}/20")
            for reason in rec.reasons:
                print(f"        - {reason}")
            for warning in rec.warnings:
                print(f"        ! {warning.severity}/{warning.code}: {warning.message}")
        if result.training_needed:
            print(f"   !! {result.training_note}")
        print("   The methodist makes the assignment.\n")
    return 0


def cmd_syllabus(args) -> int:
    from app.ai.documents import ScannedPdfError, read_path

    path = args.path or str(FIXTURES_DIR / "syllabus.sample.docx")
    try:
        document = read_path(path)
    except ScannedPdfError as exc:
        print(f"cannot read it: {exc}")
        return 1

    result = parse_syllabus(document, use_llm=not args.no_llm)
    syllabus = result.data
    print(f"{path}")
    print(f"  format     : {document.source_format}, {len(document.blocks)} blocks")
    print(f"  read by    : {result.meta.model}")
    print(f"  specialty  : {syllabus.specialty}")
    print(f"  region     : {syllabus.region}   year: {syllabus.year}")
    print(f"  confidence : {syllabus.extraction_confidence}")
    print(f"  needs review: {syllabus.needs_review}  "
          "(the methodist corrects the extraction before any analysis)\n")
    for module in syllabus.modules:
        print(f"  {module.id} [{module.code}] {module.title}")
        print(f"      {module.hours_total:g} h "
              f"(theory {module.hours_theory:g} / practice {module.hours_practice:g})")
        for topic in module.topics:
            lock = " [locked]" if topic.locked else ""
            print(f"       - {topic.title}  — {topic.hours:g} ч.{lock}")
        for outcome in module.outcomes:
            level = f" [{outcome.level.value}]" if outcome.level else ""
            print(f"       * {outcome.text}{level}")
    for warning in result.warnings:
        print(f"  ! {warning.severity}/{warning.code}: {warning.message}")
    return 0


def cmd_history(args) -> int:
    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
    suggestions = suggest_changes(syllabus, gaps, lang=lang)

    accepted = [
        s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
        for s in suggestions
        if s.skill_key == args.skill
    ]
    updated, warnings = apply_suggestions(syllabus, accepted, lang=lang)

    v1 = create_version(syllabus, syllabus, [], author=args.author, number=1, lang=lang,
                        summary="Исходная версия (загружена методистом).")
    v2 = create_version(syllabus, updated, accepted, author=args.author, number=2,
                        lang=lang, match_score=projected_match_score(gaps, accepted))

    print(f"accepted {len(accepted)} suggestion(s) for {args.skill}")
    for warning in warnings:
        print(f"  ! {warning.code}: {warning.message}")

    diff = compare_versions(v1, v2, lang=lang)
    print(f"\n  {diff.from_label} -> {diff.to_label}   "
          f"hours {diff.hours_before:g} -> {diff.hours_after:g}   {diff.counts}")
    for entry in diff.entries:
        delta = f"  ({entry.hours_delta:+g} ч.)" if entry.hours_delta else ""
        print(f"   [{entry.label}] {entry.target}: "
              f"{(entry.before or '—')[:40]} -> {(entry.after or '—')[:46]}{delta}")

    print(f"\n  version {v2.number} by {v2.author} at "
          f"{v2.created_at.strftime('%Y-%m-%d %H:%M')} UTC")
    print(f"    what : {v2.summary}")
    print(f"    ids  : {', '.join(v2.applied_suggestion_ids)}")
    for reason in v2.reasons[:1]:
        print(f"    why  : {reason}")

    restored, v3 = restore_version(v1, [v1, v2], author=args.author, lang=lang)
    print(f"\n  {v3.summary}")
    print(f"    hours back to {total_hours(restored):g}; "
          f"history keeps {len([v1, v2, v3])} versions (nothing is erased)")
    return 0


def cmd_demo(args) -> int:
    from app.ai.demo import DETERMINISTIC, cache_size, demo_status

    status = demo_status()
    files, size = cache_size()
    print("DEMO_MODE readiness")
    print(f"  model        : {status.model}")
    print(f"  DEMO_MODE    : {'on' if status.demo_mode else 'off'}")
    print(f"  API key      : {'set' if status.api_key_set else 'NOT SET'}")
    print(f"  recorded     : {status.recorded} of {len(status.required)} needed "
          f"({files} files, {size / 1024:.0f} KB)")
    print(f"  offline ready: {'yes' if status.ready else 'no'}\n")
    # The model name is part of every cache key, so a recorded answer replays
    # only while LLM_MODEL names the model that recorded it. Changing it on the
    # demo machine silently empties the cache - the one failure that would not
    # show up until the demo itself.
    print(f"  These answers replay only while LLM_MODEL is {status.model!r}.")
    print("  The key may be removed; the model name may not.\n")

    optional_missing = [t for t in status.missing if t.optional]
    if optional_missing:
        print(f"  {len(optional_missing)} answer(s) are optional and not recorded — "
              "the deterministic path already does this work:")
        for task in optional_missing:
            print(f"    - {task.name}  ({task.detail})")
        print()

    if status.missing_required:
        print(f"  {len(status.missing_required)} answer(s) not recorded — each falls "
              "back to a deterministic result, which the UI labels:")
        for task in status.missing_required[: args.limit]:
            suffix = f"  ({task.detail})" if task.detail else ""
            print(f"    - {task.name}{suffix}")
        if len(status.missing_required) > args.limit:
            print(f"    … and {len(status.missing_required) - args.limit} more")
        print("\n  record them with:")
        print("    LLM_API_KEY=... .venv/bin/python scripts/record_demo.py\n")

    print("  these work offline with no model at all:")
    for item in DETERMINISTIC:
        print(f"    - {item}")

    if args.check:
        return 0 if status.ready else 1
    return 0


def cmd_why(args) -> int:
    """The review screen's "Why?" button, in words."""
    from app.ai.pipelines.explain import explain_decision, explain_gap_with_ai
    from app.ai.pipelines.requests import analyze_requests
    from app.ai.pipelines.routing import decide_all

    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies(),
                                  region=sample_region()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews,
                        requests=requests, today=SAMPLE_TODAY)
    decisions = decide_all(gaps, vacancies, requests=requests,
                           courses=load_sample_courses(), lang=lang,
                           today=SAMPLE_TODAY)

    wanted = [d for d in decisions if not args.skill or d.gap.skill_key == args.skill]
    if not wanted:
        print(f"no skill '{args.skill}'. Known: "
              f"{', '.join(sorted(d.gap.skill_key for d in decisions))}")
        return 1

    for decision in wanted[: args.limit]:
        if args.ai:
            result = explain_gap_with_ai(
                decision.gap, decision.split, asked_by=list(decision.asked_by),
                lang=lang, today=SAMPLE_TODAY)
        else:
            result = explain_decision(decision, lang=lang, today=SAMPLE_TODAY)
        explanation = result.data["explanation"]

        print(f"\n[{decision.route.value}] {decision.gap.skill_key}")
        print(f"  {explanation.headline}")
        if explanation.paragraph:
            print(f"  {explanation.paragraph}")
        print("  why:")
        for point in explanation.why:
            print(f"    - {point.text}")
        print("  what changes:")
        for line in explanation.what_changes:
            print(f"    - {line}")
        print("  what does not:")
        for line in explanation.what_does_not_change:
            print(f"    - {line}")
        print(f"  sources      : {len(explanation.sources)} verified quote(s)")
        print(f"  look again by: {explanation.recheck_after} "
              f"(stability: {explanation.stability_label})")
        print(f"  wording from : {explanation.wording_from}")
        for warning in result.warnings:
            print(f"    ! {warning.code}: {warning.message}")
    return 0


def cmd_requests(args) -> int:
    """What companies have written in, and what each ask splits into."""
    from app.ai.pipelines.requests import analyze_requests

    lang = Lang(args.lang)
    result = analyze_requests(load_sample_requests())
    requests = result.data["requests"]

    print(f"{len(requests)} company request(s), {result.data['quotes_verified']} "
          "verified quote(s)\n")
    for request in requests:
        print(f"  [{request.id}] {request.company} — {request.title}")
        print(f"    status   : {request.status.value}   ({request.created_at})")
        for split in request.splits:
            core = split.stable_label.get(lang.value, split.stable_core)
            changing = split.changing or "—"
            print(f"    asks for : {core}")
            print(f"      lasts  : {core}")
            print(f"      moves  : {changing}   [{split.kind.value}]")
        for quote in request.quotes:
            print(f"    quote    : «{quote.text.strip()[:90]}»")
        print()
    print("  a request is evidence, not demand: one company never makes a skill in-demand")
    return 0


def cmd_decide(args) -> int:
    """The decision screen: syllabus, course or watch list, for every skill."""
    from app.ai.pipelines.requests import analyze_requests
    from app.ai.pipelines.routing import decide_all, summary

    lang = Lang(args.lang)
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
    gaps = analyze_gaps(syllabus, vacancies, reviews,
                        requests=requests, today=SAMPLE_TODAY)
    decisions = decide_all(gaps, vacancies, requests=requests,
                           courses=load_sample_courses(), lang=lang, today=SAMPLE_TODAY)

    counts = summary(decisions)
    print(f"{syllabus.specialty} — {syllabus.region}")
    print(f"  into the syllabus : {counts['syllabus']}")
    print(f"  short course      : {counts['course']}")
    print(f"  company training  : {counts['company_training']}")
    print(f"  watch list        : {counts['watch_list']}\n")

    for decision in decisions:
        if decision.route.value == "watch_list" and not args.all:
            continue
        gap = decision.gap
        label = gap.label.get(lang.value, gap.skill_key)
        print(f"  [{decision.route.value}] {label}")
        print(f"    lasts    : {decision.split.stable_label.get(lang.value, decision.split.stable_core)}")
        print(f"    moves    : {decision.split.changing or '—'}  [{decision.split.kind.value}]")
        st = gap.stability
        print(f"    stability: {st.total} / 100 ({st.label.value})"
              f"   demand {st.demand_points} + months {st.persistence_points}"
              f" + future {st.future_points} + general {st.generality_points}"
              f"   ({st.unique_employers} employers, {st.distinct_months} mo)")
        print(f"    why      : {decision.reason}")
        if decision.asked_by:
            print(f"    asked by : {', '.join(decision.asked_by)}")
        if decision.course:
            print(f"    course   : {decision.course.recommendation}")
            if decision.course.build_new:
                outline = decision.course.build_new
                print(f"               {outline.title} — {outline.hours_total:g} h, "
                      f"{len(outline.sessions)} sessions, "
                      f"{len(outline.practical_test.tasks)} new practical tasks")
        for item in decision.evidence[:2]:
            who = item.quote.employer or item.quote.source_id
            print(f"    evidence : {who}: «{item.quote.text.strip()[:80]}»")
        print()
    return 0


def cmd_course(args) -> int:
    """The short course for one skill, in full."""
    from app.ai.normalize.products import split_skill
    from app.ai.pipelines.courses import recommend_course
    from app.ai.pipelines.requests import analyze_requests
    from app.ai.scoring import confidence_for_skill, stability_for_skill

    lang = Lang(args.lang)
    vacancies = analyze_vacancies(load_sample_vacancies(), region=sample_region()).data["vacancies"]
    split = split_skill(args.wording)
    requests = analyze_requests(load_sample_requests()).data["requests"]
    stability = stability_for_skill(split, vacancies, requests=requests,
                                    today=SAMPLE_TODAY, lang=lang)
    confidence = confidence_for_skill(split.stable_core, vacancies, today=SAMPLE_TODAY)

    print(f"asked for : {args.wording}")
    print(f"  lasts   : {split.stable_label.get(lang.value, split.stable_core)}")
    print(f"  moves   : {split.changing or '—'}  [{split.kind.value}]")
    print(f"  stability {stability.total} / 100 ({stability.label.value})")
    for reason in stability.reasons:
        print(f"    - {reason}")
    print()

    recommendation = recommend_course(
        split, load_sample_courses(), lang=lang,
        employers=stability.unique_employers, stability=stability.total,
        today=SAMPLE_TODAY,
    )
    print(f"  {recommendation.recommendation}\n")
    print("  existing courses, closest first:")
    for match in recommendation.matches[:3]:
        print(f"    {match.score:>5}  {match.course.title}")
        if match.covers:
            print(f"           covers : {', '.join(match.covers)}")
        if match.missing:
            print(f"           missing: {', '.join(match.missing)}")

    outline = recommendation.build_new
    if outline:
        print(f"\n  proposed: {outline.title}  ({outline.hours_total:g} h, "
              f"{outline.level.value})")
        print(f"    {outline.subtitle}")
        for session in outline.sessions:
            print(f"    {session.number}. {session.title} — {session.hours:g} h "
                  f"(theory {session.theory_hours:g} / practice {session.practice_hours:g})")
            print(f"       outcome: {session.outcome}")
        print(f"    assessment  : {outline.assessment}")
        print(f"    prerequisite: {', '.join(outline.prerequisites)}")
        print(f"    re-check by : {outline.review_after}")
        print(f"    why         : {outline.rationale}")
        print(f"\n    practical test ({len(outline.practical_test.tasks)} new tasks):")
        for task in outline.practical_test.tasks:
            print(f"      {task.number}. {task.text}")
        print(f"      {outline.practical_test.disclaimer}")
        for warning in outline.warnings:
            print(f"    ! {warning.code}: {warning.message}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ai.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="show AI configuration and data status").set_defaults(
        func=cmd_doctor
    )
    sub.add_parser("models", help="ask the provider which models the key can use"
                   ).set_defaults(func=cmd_models)
    sub.add_parser("vacancies", help="analyze the sample vacancies").set_defaults(
        func=cmd_vacancies
    )
    skill = sub.add_parser("skill", help="confidence breakdown for one skill")
    skill.add_argument("key")
    skill.set_defaults(func=cmd_skill)
    gaps = sub.add_parser("gaps", help="skill gaps and proposed changes")
    gaps.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    gaps.add_argument("--show", type=int, default=2, help="how many suggestions to print")
    gaps.add_argument("--ai", action="store_true",
                      help="let the model reword the proposals (guards still apply)")
    gaps.set_defaults(func=cmd_gaps)
    requests = sub.add_parser("requests", help="company requests and what they split into")
    requests.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    requests.set_defaults(func=cmd_requests)
    decide = sub.add_parser("decide", help="syllabus / course / watch list per skill")
    decide.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    decide.add_argument("--all", action="store_true", help="include the watch list")
    decide.set_defaults(func=cmd_decide)

    why = sub.add_parser("why", help='the "Why?" answer for one skill, in words')
    why.add_argument("skill", nargs="?", default=None,
                     help="skill key; omit for every decided skill")
    why.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    why.add_argument("--limit", type=int, default=3)
    why.add_argument("--ai", action="store_true",
                     help="let the model word it (guards still apply)")
    why.set_defaults(func=cmd_why)
    course = sub.add_parser("course", help="the short course for one demanded wording")
    course.add_argument("wording", help='e.g. "Siemens TIA Portal V18"')
    course.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    course.set_defaults(func=cmd_course)
    employer = sub.add_parser("test", help="employer test coverage and readiness")
    employer.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    employer.set_defaults(func=cmd_test)
    levels = sub.add_parser("levels", help="three level options for one skill")
    levels.add_argument("key")
    levels.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    levels.add_argument("--adaptations", action="store_true",
                        help="also print the accessibility adaptations")
    levels.set_defaults(func=cmd_levels)
    flags = sub.add_parser("flags", help="vacancy requirements flagged for review")
    flags.set_defaults(func=cmd_flags)
    teachers = sub.add_parser("teachers", help="teacher recommendations per module")
    teachers.add_argument("--module", default=None, help="only this module id")
    teachers.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    teachers.set_defaults(func=cmd_teachers)
    syllabus = sub.add_parser("syllabus", help="extract a syllabus from a file")
    syllabus.add_argument("path", nargs="?", default=None,
                          help="DOCX or text PDF; defaults to the sample")
    syllabus.add_argument("--no-llm", action="store_true",
                          help="parser only, no AI assist")
    syllabus.set_defaults(func=cmd_syllabus)
    history = sub.add_parser("history", help="approve changes, version and compare them")
    history.add_argument("--skill", default="plc_diagnostics")
    history.add_argument("--author", default="Методист")
    history.add_argument("--lang", default="ru", choices=["kk", "ru", "en"])
    history.set_defaults(func=cmd_history)
    demo = sub.add_parser("demo", help="DEMO_MODE readiness: what is recorded")
    demo.add_argument("--check", action="store_true",
                      help="exit non-zero if any answer is missing")
    demo.add_argument("--limit", type=int, default=8)
    demo.set_defaults(func=cmd_demo)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
