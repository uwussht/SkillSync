# -*- coding: utf-8 -*-
"""Stability score: how lasting a skill is, and where it belongs.

Division of labour, as everywhere else in this app:

* the LLM may only SPLIT a skill into a stable and a changing part and say
  which type it is, with a reason and a quote;
* the quote is checked against the source text in code, and a split whose
  quote does not hold is marked "needs review";
* every point, the total and the recommendation are computed here, in code;
* the methodist can correct the split and the type, and the score is then
  recalculated from the corrected type.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import (
    CompanyRequest,
    Skill,
    SkillClassification,
    StabilityScore,
    Vacancy,
)
from . import stability_config as cfg
from .ai_schemas import SkillSplit
from .llm import ask
from .quotes import verify_quote
from .skills import skill_mentioned_in
from .text import employer_key, normalize

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def round_half_up(value: float) -> int:
    """0.5 goes up, as the specification asks."""
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def window_start(today: dt.date | None = None) -> dt.date:
    """First day of the window: WINDOW_MONTHS back, to the first of that month."""
    today = today or dt.date.today()
    month = today.month - cfg.WINDOW_MONTHS
    year = today.year
    while month <= 0:
        month += 12
        year -= 1
    return dt.date(year, month, 1)


@dataclass
class Evidence:
    """One mention of the skill, from a vacancy or a company request."""
    kind: str                     # "vacancy" | "company_request"
    source_id: int
    employer: str
    employer_key: str
    date: dt.date | None
    future_need: str | None = None
    quote: str | None = None


@dataclass
class Signals:
    unique_employers: int = 0
    demand_points: int = 0
    distinct_months: int = 0
    history_months: int = 0
    enough_history: bool = True
    persistence_points: int = 0
    future_companies: int = 0
    future_points: int = 0
    skill_type: str = "mixed"
    generality_points: int = 0
    total: int = 0
    recommendation: str = "watch_list"
    evidence: list[Evidence] = field(default_factory=list)
    max_points: dict[str, int] = field(
        default_factory=lambda: {
            "demand": cfg.DEMAND_MAX,
            "persistence": cfg.PERSISTENCE_MAX,
            "future": cfg.FUTURE_MAX,
            "generality": cfg.GENERALITY_MAX,
            "total": cfg.TOTAL_MAX,
        }
    )

    def as_dict(self) -> dict:
        out = {k: v for k, v in self.__dict__.items() if k != "evidence"}
        out["evidence"] = [e.__dict__ for e in self.evidence]
        return out


# --------------------------------------------------------------------------- #
# Collecting the evidence
# --------------------------------------------------------------------------- #
def _vacancy_mentions(db: Session, skill: Skill, since: dt.date) -> list[Evidence]:
    out: list[Evidence] = []
    for v in db.query(Vacancy).all():
        if not v.counts_towards_demand:          # duplicates and irrelevant ads
            continue
        if v.date_posted is None or v.date_posted < since:
            continue
        linked = any(vs.skill_id == skill.id for vs in v.skills)
        if not linked and not skill_mentioned_in(v.raw_text, skill):
            continue
        quote = next((vs.quote for vs in v.skills
                      if vs.skill_id == skill.id and vs.quote_verified), None)
        out.append(Evidence("vacancy", v.id, v.employer, v.employer_key,
                            v.date_posted, None, quote))
    return out


def _request_mentions(db: Session, skill: Skill, since: dt.date) -> list[Evidence]:
    out: list[Evidence] = []
    for r in db.query(CompanyRequest).all():
        if not r.relevant:
            continue
        if r.date is None or r.date < since:
            continue
        linked = any(rs.skill_id == skill.id for rs in r.skills)
        if not linked and not skill_mentioned_in(r.text, skill):
            continue
        quote = next((rs.quote for rs in r.skills
                      if rs.skill_id == skill.id and rs.quote_verified), None)
        out.append(Evidence("company_request", r.id, r.company, r.company_key,
                            r.date, r.future_need, quote))
    return out


def _dataset_months(db: Session, since: dt.date) -> set[tuple[int, int]]:
    """Months the dataset covers at all - the basis for "not enough history"."""
    months: set[tuple[int, int]] = set()
    for v in db.query(Vacancy).all():
        if v.counts_towards_demand and v.date_posted and v.date_posted >= since:
            months.add((v.date_posted.year, v.date_posted.month))
    for r in db.query(CompanyRequest).all():
        if r.relevant and r.date and r.date >= since:
            months.add((r.date.year, r.date.month))
    return months


# --------------------------------------------------------------------------- #
# The four signals
# --------------------------------------------------------------------------- #
def compute_signals(db: Session, skill: Skill, *, skill_type: str | None = None,
                    today: dt.date | None = None) -> Signals:
    since = window_start(today)
    evidence = _vacancy_mentions(db, skill, since) + _request_mentions(db, skill, since)
    s = Signals(evidence=evidence)

    # 1. Demand - unique employers, never unique vacancies
    employers = {e.employer_key for e in evidence if e.employer_key}
    s.unique_employers = len(employers)
    counted = min(s.unique_employers, cfg.DEMAND_EMPLOYERS_FOR_FULL)
    s.demand_points = min(round_half_up(counted * cfg.DEMAND_POINTS_PER_EMPLOYER),
                          cfg.DEMAND_MAX)

    # 2. Persistence - distinct months the skill appears in
    months = {(e.date.year, e.date.month) for e in evidence if e.date}
    s.distinct_months = len(months)
    s.history_months = len(_dataset_months(db, since))
    s.enough_history = s.history_months >= cfg.MIN_HISTORY_MONTHS
    if s.enough_history:
        capped = min(s.distinct_months, cfg.PERSISTENCE_MONTHS_FOR_FULL)
        s.persistence_points = min(
            round_half_up(cfg.PERSISTENCE_MAX * capped / cfg.PERSISTENCE_MONTHS_FOR_FULL),
            cfg.PERSISTENCE_MAX,
        )
    else:
        s.persistence_points = 0

    # 3. Future need - companies that answered "yes"
    future = {e.employer_key for e in evidence
              if e.kind == "company_request" and e.future_need == cfg.FUTURE_NEED_YES}
    s.future_companies = len(future)
    s.future_points = cfg.FUTURE_POINTS_BY_COMPANIES.get(s.future_companies, cfg.FUTURE_MAX)

    # 4. Generality - straight from the (possibly corrected) type
    s.skill_type = skill_type or classification_type(db, skill)
    s.generality_points = cfg.GENERALITY_POINTS.get(s.skill_type, 0)

    s.total = min(s.demand_points + s.persistence_points
                  + s.future_points + s.generality_points, cfg.TOTAL_MAX)
    s.recommendation = recommend(s.total, s.skill_type)
    return s


def recommend(total: int, skill_type: str) -> str:
    """The four rules, in the order the specification gives them."""
    if skill_type == "company_internal":
        return "company_training"
    if total < cfg.WATCH_LIST_BELOW:
        return "watch_list"
    if skill_type == "product_specific" or total < cfg.SYLLABUS_FROM:
        return "short_course"
    return "syllabus"


def classification_type(db: Session, skill: Skill) -> str:
    row = db.query(SkillClassification).filter(
        SkillClassification.skill_id == skill.id).one_or_none()
    return row.skill_type if row else "mixed"


# --------------------------------------------------------------------------- #
# Splitting (the only AI step)
# --------------------------------------------------------------------------- #
_PRODUCT_WORDS = (
    "siemens", "tia portal", "tia", "simatic", "step 7", "wincc", "allen bradley",
    "rockwell", "rslogix", "studio 5000", "schneider", "unity pro", "codesys",
    "omron", "mitsubishi", "delta", "abb", "fanuc", "festo", "weintek",
    "ignition", "wonderware", "zenon", "1c", "sap", "oracle", "autocad", "eplan",
)
_COMPANY_WORDS = ("внутренн", "корпоратив", "ішкі", "internal", "in-house", "company-specific")
_VERSION = re.compile(r"\b(v\s?\d+(\.\d+)*|\d+\.\d+(\.\d+)*|20\d{2})\b")


def rule_based_split(name: str) -> SkillSplit:
    """Deterministic fallback, used when no LLM answer is available.

    It keeps DEMO_MODE working offline and gives the methodist something to
    correct rather than an empty row.
    """
    low = normalize(name)
    if any(w in low for w in _COMPANY_WORDS):
        return SkillSplit(stable_part=name, changing_part=None,
                          skill_type="company_internal",
                          reason="stability.reason_company", quote="")

    product_hits = [w for w in _PRODUCT_WORDS if w in low]
    # The version is read from the raw wording: normalize() drops the dot, so
    # "7.5" would otherwise be invisible.
    version = _VERSION.search(name.lower())
    if not product_hits and not version:
        return SkillSplit(stable_part=name, changing_part=None, skill_type="general",
                          reason="stability.reason_general", quote="")

    # Keep the longest hit of each overlapping group ("tia portal" swallows
    # "tia"), then read them left to right as they appear in the wording.
    spans: list[tuple[int, int, str]] = []
    for word in sorted(set(product_hits), key=len, reverse=True):
        start = low.find(word)
        if start < 0:
            continue
        end = start + len(word)
        if any(start >= a and end <= b for a, b, _ in spans):
            continue
        spans.append((start, end, word))
    spans.sort()
    changing_bits = [w for _, _, w in spans]
    if version:
        changing_bits.append(version.group(0))
    changing = " ".join(changing_bits).strip()

    stable = low
    for bit in changing_bits:
        stable = stable.replace(bit, " ")
    # What is left of a version after normalize() ("7 5"), and the short
    # preposition a product name hung off, are not part of the stable skill.
    kept = [tok for tok in stable.split() if not tok.isdigit()]
    while kept and len(kept[-1]) <= 2:
        kept.pop()
    stable = " ".join(kept)
    if len(stable) < 3:
        return SkillSplit(stable_part=name, changing_part=changing,
                          skill_type="product_specific",
                          reason="stability.reason_product_only", quote="")
    return SkillSplit(stable_part=stable, changing_part=changing, skill_type="mixed",
                      reason="stability.reason_mixed", quote="")


def _source_text(db: Session, skill: Skill, since: dt.date) -> str:
    """The texts a quote may come from - vacancies and company requests."""
    parts: list[str] = []
    for e in _vacancy_mentions(db, skill, since):
        v = db.get(Vacancy, e.source_id)
        if v is not None:
            parts.append(v.raw_text or "")
    for e in _request_mentions(db, skill, since):
        r = db.get(CompanyRequest, e.source_id)
        if r is not None:
            parts.append(r.text or "")
    return "\n\n".join(p for p in parts if p)


def propose_split(db: Session, skill: Skill, *, language: str = "ru",
                  today: dt.date | None = None) -> SkillClassification:
    """Ask for a split, verify its quote, store it. Never overwrites a correction."""
    row = db.query(SkillClassification).filter(
        SkillClassification.skill_id == skill.id).one_or_none()
    if row is not None and row.methodist_override:
        return row

    since = window_start(today)
    source = _source_text(db, skill, since)
    name = skill.localized(language) or skill.name_en
    prompt = (
        "Split one vocational skill into the part that lasts and the part that "
        "changes, and say which type it is: general, mixed, product_specific or "
        "company_internal. Quote the source word for word.\n"
        f"Skill: {name}"
    )
    # A per-skill demo answer first, exactly as the lesson plans do, so
    # DEMO_MODE shows a real split and not a placeholder.
    answer, source_kind = ask(f"skill_split__{skill.key}", SkillSplit, prompt=prompt,
                              untrusted=source or None, untrusted_label="vacancies")

    placeholder = "{{" in (answer.stable_part or "")
    if not (answer.stable_part or "").strip() or placeholder:
        answer = rule_based_split(name)
        source_kind = "rules"

    quote = (answer.quote or "").strip()
    verified = bool(quote) and bool(source) and verify_quote(quote, source)
    needs_review = bool(quote) and not verified
    if not verified:
        quote = None

    payload = answer.model_dump()
    if row is None:
        row = SkillClassification(skill_id=skill.id)
        db.add(row)
    row.stable_part = answer.stable_part or name
    row.changing_part = answer.changing_part
    row.skill_type = (answer.skill_type if answer.skill_type in cfg.SKILL_TYPES
                      else "mixed")
    row.reason = answer.reason or None
    row.quote = quote
    row.quote_verified = verified
    row.needs_review = needs_review
    row.source = source_kind
    row.original_payload = payload
    db.commit()
    db.refresh(row)
    return row


# --------------------------------------------------------------------------- #
# Storing the score
# --------------------------------------------------------------------------- #
def score_skill(db: Session, skill: Skill, *, today: dt.date | None = None) -> StabilityScore:
    signals = compute_signals(db, skill, today=today)
    row = db.query(StabilityScore).filter(
        StabilityScore.skill_id == skill.id).one_or_none()
    if row is None:
        row = StabilityScore(skill_id=skill.id)
        db.add(row)
    row.demand_points = signals.demand_points
    row.persistence_points = signals.persistence_points
    row.future_points = signals.future_points
    row.generality_points = signals.generality_points
    row.total = signals.total
    row.unique_employers = signals.unique_employers
    row.distinct_months = signals.distinct_months
    row.history_months = signals.history_months
    row.enough_history = signals.enough_history
    row.future_companies = signals.future_companies
    row.skill_type = signals.skill_type
    row.recommendation = signals.recommendation
    row.calculated_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def recalculate(db: Session, *, classify: bool = True, language: str = "ru",
                today: dt.date | None = None) -> list[StabilityScore]:
    """Classify (if asked) and score every skill that has any evidence."""
    out: list[StabilityScore] = []
    for skill in db.query(Skill).order_by(Skill.id).all():
        if classify:
            propose_split(db, skill, language=language, today=today)
        out.append(score_skill(db, skill, today=today))
    return out
