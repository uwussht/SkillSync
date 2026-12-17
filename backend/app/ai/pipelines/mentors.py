"""Mentor reviews -> confirmed skills with verbatim quotes.

Mentor texts are short and specific, so this runs on the alias dictionary rather than the
model: the quote is the sentence that actually contains the skill, which makes it
verbatim by construction and keeps mentor confirmation trustworthy offline.
"""
from __future__ import annotations

import re

from app.ai.normalize.skills import _contains_tokens, _stem, get_registry
from app.ai.pipelines.coverage import _skill_forms
from app.ai.schemas import Lang, MentorReview, Quote, SkillMention, SourceType
from app.ai.verify.quotes import verify_quote

_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.findall(text or "") if s.strip()]


def analyze_mentor_review(review: MentorReview) -> MentorReview:
    registry = get_registry()
    mentions: list[SkillMention] = []
    quotes: list[Quote] = []
    seen: set[str] = set()
    for sentence in _sentences(review.text):
        haystack = _stem(sentence)
        for skill in registry.skills.values():
            if skill.key in seen:
                continue
            forms = [_stem(f) for f in _skill_forms(skill.key)]
            if not any(_contains_tokens(haystack, f) for f in forms if f):
                continue
            check = verify_quote(sentence, review.text)
            quote = None
            if check.ok:
                quote = Quote(
                    text=check.matched_text or sentence,
                    source_type=SourceType.MENTOR_REVIEW,
                    source_id=review.id,
                    employer=review.employer,
                    posted_at=review.created_at,
                    char_start=check.char_start,
                    char_end=check.char_end,
                    verified=True,
                )
                quotes.append(quote)
            seen.add(skill.key)
            mentions.append(
                SkillMention(
                    raw_text=registry.label(skill.key, Lang.RU),
                    canonical=skill.key,
                    quote=quote,
                )
            )
    review.skills = mentions
    review.quotes = quotes
    return review


def analyze_mentor_reviews(reviews) -> list[MentorReview]:
    return [analyze_mentor_review(r) for r in reviews]
