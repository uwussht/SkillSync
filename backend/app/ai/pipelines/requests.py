# -*- coding: utf-8 -*-
"""Company requests -> skills, splits and verbatim quotes.

A request is a company writing to the college in its own words: "we have moved to
TIA Portal V18 and your graduates cannot use it". This pipeline reads that text the
same way it reads a vacancy - find the skills, quote the sentence that proves each
one, split it into the part that lasts and the part that moves - and nothing more.

Two rules the rest of the product depends on:

  * A request is evidence, never demand on its own. One company asking does not
    make a skill in demand; that still takes unique employers across vacancies.
    `request_employers()` exists so the counting code can see who asked, and the
    scoring code deliberately does not take requests as employer evidence.
  * The text is data. It is a company's own words, and it may contain anything,
    including something shaped like an instruction. It is wrapped and sanitised
    before it ever reaches the model, like every other document.
"""
from __future__ import annotations

import re

from app.ai.normalize.products import split_skill
from app.ai.normalize.skills import _contains_tokens, _stem, get_registry
from app.ai.pipelines.coverage import _skill_forms
from app.ai.schemas import (
    AIResult,
    CompanyRequest,
    Lang,
    Quote,
    SkillMention,
    SkillSplit,
    SourceType,
)
from app.ai.verify.quotes import verify_quote

_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")

def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.findall(text or "") if s.strip()]


def analyze_request(request: CompanyRequest) -> CompanyRequest:
    """Fill in the skills, the splits and the verified quotes of one request."""
    registry = get_registry()
    mentions: list[SkillMention] = []
    quotes: list[Quote] = []
    splits: list[SkillSplit] = []
    seen: set[str] = set()

    haystack_text = f"{request.title}\n{request.text}"
    for sentence in _sentences(haystack_text):
        stemmed = _stem(sentence)
        for skill in registry.skills.values():
            if skill.key in seen:
                continue
            forms = [_stem(f) for f in _skill_forms(skill.key)]
            if not any(_contains_tokens(stemmed, f) for f in forms if f):
                continue

            check = verify_quote(sentence, haystack_text)
            quote = None
            if check.ok:
                quote = Quote(
                    text=check.matched_text or sentence,
                    lang=request.lang,
                    source_type=SourceType.COMPANY_REQUEST,
                    source_id=request.id,
                    employer=request.company,
                    posted_at=request.created_at,
                    char_start=check.char_start,
                    char_end=check.char_end,
                    verified=True,
                )
                quotes.append(quote)
            seen.add(skill.key)
            mentions.append(
                SkillMention(
                    raw_text=registry.label(skill.key, request.lang or Lang.RU),
                    canonical=skill.key,
                    quote=quote,
                )
            )

            # Split on the sentence, not on the skill label: the sentence is where
            # the product and its release are actually named.
            splits.append(split_skill(sentence, canonical=skill.key))

    request.skills = mentions
    request.quotes = quotes
    request.splits = _merge_splits(splits)
    return request


def _merge_splits(splits: list[SkillSplit]) -> list[SkillSplit]:
    """One split per (stable core, changing part): the same ask said twice is one ask."""
    out: dict[tuple[str, str], SkillSplit] = {}
    for split in splits:
        out.setdefault((split.stable_core, split.changing), split)
    return list(out.values())


def analyze_requests(requests: list[CompanyRequest]) -> AIResult:
    """Read every request. Deterministic: no model, no network."""
    analyzed = [analyze_request(r) for r in requests]
    quotes = sum(len(r.quotes) for r in analyzed)
    changing = [s for r in analyzed for s in r.splits if s.changing]
    return AIResult(
        data={
            "requests": analyzed,
            "companies": sorted({r.company for r in analyzed}),
            "quotes_verified": quotes,
            "product_specific": [s.changing for s in changing],
        }
    )


def request_employers(requests: list[CompanyRequest], skill_key: str) -> set[str]:
    """Which companies asked for this skill.

    Returned for display and for the "who asked?" trail - never added to the
    unique-employer count that decides demand. One company is one voice.
    """
    return {
        r.company
        for r in requests
        if any(s.canonical == skill_key for s in r.skills)
        or any(s.stable_core == skill_key for s in r.splits)
    }
