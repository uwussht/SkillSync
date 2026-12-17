# -*- coding: utf-8 -*-
"""Flag vacancy requirements that may exclude people unnecessarily.

Output is advisory only: every flag goes to a human for review. Nothing here
is ever used to rank or filter a person - only to question an employer's
wording. Teacher recommendations never see these fields.

The patterns and the wording live in `app/ai/pipelines/inclusivity.py`, so the
importer, the API and the AI pipelines flag the same requirements. They were two
lists until they were merged, and each held categories the other missed: this
side knew about disability, marital status, nationality and "must own a car",
the other about health declarations, appearance and citizenship. The merged list
is the union, which is why a re-import can surface flags the first one missed.

This module keeps the dict shape the importer stores and the Vacancies screen
renders - category, code, fragment, needs_human_review - and adds `explanation`,
the sentence the other side already wrote for each category, so the screen can
show the methodist what to look at rather than a bare code.
"""
from __future__ import annotations

from app.ai.pipelines.inclusivity import FLAG_CODES, _PATTERNS, scan_requirements
from app.ai.schemas import Lang

# (category, pattern, code) - kept for callers that introspect the list.
PATTERNS: list[tuple[str, str, str]] = [
    (category, pattern, FLAG_CODES[category]) for category, pattern, _key in _PATTERNS
]

__all__ = ["PATTERNS", "scan_text"]


def scan_text(text: str, *, lang: Lang | str = Lang.RU) -> list[dict]:
    """Return flags with the exact matched fragment from the source."""
    if not text:
        return []
    from app.ai.pipelines.inclusivity import _EXPLANATIONS

    language = lang if isinstance(lang, Lang) else Lang(lang)
    keys = {category: key for category, _pattern, key in _PATTERNS}
    return [
        {
            "category": category,
            "code": code,
            "fragment": fragment,
            "needs_human_review": True,
            "explanation": _EXPLANATIONS[keys[category]][language],
        }
        for category, code, fragment in scan_requirements(text)
    ]
