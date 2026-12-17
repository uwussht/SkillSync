"""Vacancy analysis: raw text in, verified structured demand out.

Order matters and is deliberate:
  1. LLM extracts mentions and quotes (or the dictionary fallback does, offline)
  2. code verifies every quote against the vacancy's own text, dropping the rest
  3. code resolves each mention to a canonical skill key (kk/ru/en merged)
  4. code marks duplicates and counts unique employers

Steps 2-4 never trust the model, so a hallucinating model can lose evidence but can
never invent demand.
"""
from __future__ import annotations

import re
from typing import Iterable

from pydantic import BaseModel, Field

from app.ai.llm import get_client
from app.ai.normalize.dedupe import dedupe_vacancies, unique_employers
from app.ai.normalize.skills import _stem, get_registry, normalize_text
from app.ai.pipelines.inclusivity import find_exclusionary_requirements
from app.ai.schemas import (
    AIMeta,
    AIResult,
    InclusivityFlag,
    Lang,
    Level,
    Quote,
    SkillMention,
    SourceType,
    Vacancy,
    Warning_,
)
from app.ai.verify.quotes import verify_quote, verify_quotes

RELEVANT_CATEGORIES = {
    "plc", "scada", "networks", "field", "process", "drives", "safety",
    "maintenance", "documentation",
}
IRRELEVANT_MARKERS = [
    "повар", "бариста", "водитель", "продавец", "менеджер по продажам", "кассир",
    "официант", "охранник", "курьер", "бухгалтер", "driver", "sales manager",
]


class _SkillOut(BaseModel):
    raw_text: str
    level: str | None = None
    quote: str = ""


class _FlagOut(BaseModel):
    quote: str = ""
    category: str = "other"
    explanation: str = ""


class VacancyExtraction(BaseModel):
    """What the model is allowed to return. Note: no counts, no scores."""

    skills: list[_SkillOut] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    certificates: list[str] = Field(default_factory=list)
    required_level: str | None = None
    experience_years: float | None = None
    region: str | None = None
    relevant: bool = True
    relevance_reason: str = ""
    inclusivity_flags: list[_FlagOut] = Field(default_factory=list)


def _level(value: str | None) -> Level | None:
    if not value:
        return None
    value = value.strip().lower()
    for level in Level:
        if level.value == value:
            return level
    aliases = {
        "junior": Level.BEGINNER, "начальный": Level.BEGINNER, "стажер": Level.BEGINNER,
        "middle": Level.MIDDLE, "средний": Level.MIDDLE, "опытный": Level.MIDDLE,
        "senior": Level.SENIOR, "ведущий": Level.SENIOR, "старший": Level.SENIOR,
    }
    return aliases.get(value)


def _guess_lang(text: str) -> Lang:
    if re.search(r"[әғқңөұүһі]", text, re.IGNORECASE):
        return Lang.KK
    if re.search(r"[а-яё]", text, re.IGNORECASE):
        return Lang.RU
    return Lang.EN


# ------------------------------------------------------------------ fallback


def heuristic_extract(text: str) -> VacancyExtraction:
    """Dictionary-driven extraction used when no LLM and no cache are available.

    It finds a skill only where one of its known aliases appears, and takes the whole
    line containing it as the quote — so every quote is verbatim by construction. Weaker
    than the model, but it keeps the demo alive offline and never fabricates.
    """
    registry = get_registry()
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    found: dict[str, str] = {}
    for line in lines:
        stemmed = _stem(line)
        for skill in registry.skills.values():
            if skill.key in found:
                continue
            for form in [*skill.label.values(), *skill.aliases]:
                probe = _stem(form)
                if len(probe) >= 4 and probe in stemmed:
                    found[skill.key] = line
                    break
    skills = [
        _SkillOut(raw_text=registry.label(key, Lang.RU), quote=line)
        for key, line in found.items()
    ]
    lowered = (text or "").lower()
    irrelevant = any(marker in lowered for marker in IRRELEVANT_MARKERS)
    relevant = bool(found) and not irrelevant
    reason = (
        "Найдены требования по автоматизации и КИПиА."
        if relevant
        else "В тексте нет требований, относящихся к промышленной автоматизации."
    )
    return VacancyExtraction(
        skills=skills, relevant=relevant, relevance_reason=reason
    )


# ------------------------------------------------------------------ pipeline


def extract_vacancy(vacancy: Vacancy) -> AIResult:
    """Fill one vacancy's skills, quotes and relevance. Returns an AIResult envelope."""
    from app.ai.prompts.vacancy import VACANCY_INSTRUCTIONS, vacancy_schema_hint

    source = vacancy.raw_text or ""
    parsed, meta_dict = get_client().complete_json(
        task="vacancy",
        instructions=VACANCY_INSTRUCTIONS,
        document=source,
        schema=VacancyExtraction,
        schema_hint=vacancy_schema_hint(),
        label="job advertisement",
    )
    warnings: list[Warning_] = []
    if parsed is None:
        parsed = heuristic_extract(source)
        warnings.append(
            Warning_(
                code="llm_unavailable",
                severity="info",
                message=(
                    "AI extraction unavailable "
                    f"({meta_dict.get('error') or 'unknown reason'}); "
                    "used the skill dictionary instead. Please review."
                ),
            )
        )
        meta_dict = {**meta_dict, "model": "dictionary-fallback"}

    registry = get_registry()
    lang = _guess_lang(source)
    dropped = 0

    mentions: list[SkillMention] = []
    quotes: list[Quote] = []
    for item in parsed.skills:
        canonical = registry.resolve_or_new(item.raw_text)
        quote_obj: Quote | None = None
        if item.quote:
            check = verify_quote(item.quote, source)
            if check.ok:
                quote_obj = Quote(
                    text=check.matched_text or item.quote,
                    lang=lang,
                    source_type=SourceType.VACANCY,
                    source_id=vacancy.id,
                    source_url=vacancy.source_url,
                    employer=vacancy.employer,
                    posted_at=vacancy.posted_at,
                    char_start=check.char_start,
                    char_end=check.char_end,
                    verified=True,
                )
                quotes.append(quote_obj)
            else:
                dropped += 1
        mentions.append(
            SkillMention(
                raw_text=item.raw_text,
                canonical=canonical,
                lang=lang,
                level=_level(item.level),
                quote=quote_obj,
            )
        )

    flags: list[InclusivityFlag] = []
    for flag in parsed.inclusivity_flags:
        verified, rejected = verify_quotes(
            [Quote(text=flag.quote, source_type=SourceType.VACANCY, source_id=vacancy.id)],
            source,
        )
        dropped += len(rejected)
        if verified:
            category = flag.category if flag.category in {
                "age", "gender", "physical", "citizenship", "appearance", "other"
            } else "other"
            flags.append(
                InclusivityFlag(
                    quote=verified[0], category=category, explanation=flag.explanation
                )
            )

    # The model may miss an exclusionary requirement, and offline there is no model at
    # all, so the pattern detector always runs as well. Categories already flagged by
    # the model are not duplicated.
    flagged = {f.category for f in flags}
    for found in find_exclusionary_requirements(
        source, vacancy.id, employer=vacancy.employer
    ):
        if found.category not in flagged:
            flags.append(found)
            flagged.add(found.category)

    vacancy.skills = mentions
    vacancy.quotes = quotes
    vacancy.tools = parsed.tools
    vacancy.certificates = parsed.certificates
    vacancy.required_level = _level(parsed.required_level)
    vacancy.experience_years = parsed.experience_years
    vacancy.region = vacancy.region or parsed.region
    vacancy.relevant = parsed.relevant
    vacancy.relevance_reason = parsed.relevance_reason
    vacancy.employer_key = registry.normalize_employer(vacancy.employer)
    vacancy.inclusivity_flags = flags
    if not vacancy.relevant and not vacancy.excluded_reason:
        vacancy.excluded_reason = vacancy.relevance_reason or "Not relevant"

    return AIResult(
        ok=True,
        meta=AIMeta(**meta_dict),
        data=vacancy,
        dropped_quotes=dropped,
        warnings=warnings,
    )


OUT_OF_REGION_REASON = {
    Lang.RU: "Вакансия из другого региона ({region}), анализ ведётся по «{target}».",
    Lang.KK: "Вакансия басқа өңірден ({region}), талдау «{target}» бойынша жүргізіледі.",
    Lang.EN: "Advert from another region ({region}); the analysis covers \u00ab{target}\u00bb.",
}


def analyze_vacancies(
    vacancies: Iterable[Vacancy],
    *,
    region: str | None = None,
    lang: Lang = Lang.RU,
) -> AIResult:
    """Extract every vacancy, then dedupe and count employers in code.

    `region` is the region being analysed. An advert from elsewhere is excluded with
    a reason naming both regions, rather than counted as demand for this college's
    graduates. It is a parameter and not a constant because the spec requires region
    and specialty to be data; left out, every advert is judged on its text alone.
    """
    rows = list(vacancies)
    dropped = 0
    warnings: list[Warning_] = []
    metas: list[AIMeta] = []
    target = normalize_text(region or "")
    for vacancy in rows:
        result = extract_vacancy(vacancy)
        dropped += result.dropped_quotes
        metas.append(result.meta)
        for warning in result.warnings:
            if warning.code not in {w.code for w in warnings}:
                warnings.append(warning)
        if target and vacancy.region and normalize_text(vacancy.region) != target:
            vacancy.relevant = False
            vacancy.relevance_reason = OUT_OF_REGION_REASON[lang].format(
                region=vacancy.region, target=region
            )
            vacancy.excluded_reason = vacancy.relevance_reason

    rows = dedupe_vacancies(rows)
    employers = unique_employers(rows)
    duplicates = [v for v in rows if v.duplicate_of]
    irrelevant = [v for v in rows if not v.relevant]

    summary = {
        "vacancies": rows,
        "counted": len(rows) - len(duplicates) - len(
            [v for v in irrelevant if not v.duplicate_of]
        ),
        "duplicates": [v.id for v in duplicates],
        "irrelevant": [v.id for v in irrelevant],
        "unique_employers": len(employers),
        "employer_keys": sorted(employers),
    }
    return AIResult(
        ok=True,
        meta=metas[0] if metas else AIMeta(),
        data=summary,
        dropped_quotes=dropped,
        warnings=warnings,
    )
