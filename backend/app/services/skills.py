"""Skill vocabulary: merge different wordings of one skill across kk / ru / en.

Matching is deterministic (no LLM): exact alias hit, then token-set similarity
above a threshold. Unknown wordings become new Skill rows so nothing is lost.

The string handling - normalizing, homoglyph folding, stemming and whole-token
containment - comes from `app/ai/normalize/skills.py`, so both sides fold the
same letters and the same endings.

What stays here, deliberately, is the *scoring*. This module matches a wording
against Skill rows, which the methodist and the importer can add at runtime; the
AI layer matches against a fixed dictionary and can afford a stricter fuzzy
threshold (0.88 on a plain ratio) because its candidate set is known. Here the
candidates are whatever the database holds, so the blend below is deliberately
more forgiving, at 0.72. Sharing a threshold between the two would make one of
them wrong.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.normalize.skills import contains_tokens, stem_phrase

from ..models import Skill
from .text import normalize, stem_tokens, tokens

MATCH_THRESHOLD = 0.72


@dataclass
class SkillMatch:
    skill: Skill
    score: float
    how: str          # "alias" | "similar" | "created"


def _alias_forms(skill: Skill) -> list[str]:
    forms = [skill.key.replace("_", " "), skill.name_en, skill.name_ru, skill.name_kk]
    forms += list(skill.aliases or [])
    return [normalize(f, fold_homoglyphs=True) for f in forms if f]


def _similarity(a: str, b: str) -> float:
    """Blend of three cheap measures - job ads reword skills constantly.

    * token Jaccard          - "SCADA systems" vs "SCADA"
    * token containment      - "чтение схем" inside "чтение электрических схем"
      (only when the shorter phrase has 2+ tokens, so single words such as
      "датчики" do not swallow unrelated phrases)
    * character ratio        - "поиск неисправностей ПЛК" vs
      "поиск неисправностей контроллеров"
    """
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    jaccard = inter / len(ta | tb) if inter else 0.0
    containment = 0.0
    if inter and min(len(ta), len(tb)) >= 2:
        containment = inter / min(len(ta), len(tb))
    ratio = SequenceMatcher(None, a, b).ratio()
    return max(jaccard, containment, ratio)


def slugify(raw: str) -> str:
    base = normalize(raw, fold_homoglyphs=True).replace(" ", "_")
    base = re.sub(r"_+", "_", base).strip("_")
    return base[:120] or "skill"


def all_skills(db: Session) -> list[Skill]:
    return list(db.scalars(select(Skill)))


def match_skill(db: Session, raw_name: str, *, create: bool = True) -> SkillMatch | None:
    """Resolve a raw wording to a canonical Skill."""
    needle = normalize(raw_name, fold_homoglyphs=True)
    if not needle:
        return None

    skills = all_skills(db)
    for sk in skills:
        if needle in _alias_forms(sk):
            return SkillMatch(sk, 1.0, "alias")

    best: tuple[float, Skill | None] = (0.0, None)
    for sk in skills:
        for form in _alias_forms(sk):
            s = _similarity(needle, form)
            if s > best[0]:
                best = (s, sk)
    if best[1] is not None and best[0] >= MATCH_THRESHOLD:
        sk = best[1]
        aliases = list(sk.aliases or [])
        if raw_name not in aliases:
            aliases.append(raw_name)
            sk.aliases = aliases
        return SkillMatch(sk, best[0], "similar")

    if not create:
        return None

    key = slugify(raw_name)
    existing = db.scalar(select(Skill).where(Skill.key == key))
    if existing:
        return SkillMatch(existing, 1.0, "alias")
    sk = Skill(
        key=key,
        name_en=raw_name,
        name_ru=raw_name,
        name_kk=raw_name,
        aliases=[raw_name],
        category=None,
        is_sample=False,
    )
    db.add(sk)
    db.flush()
    return SkillMatch(sk, 1.0, "created")


def skill_mentioned_in(text: str, skill: Skill) -> bool:
    """True if the skill is named directly in `text` (any of its wordings).

    Matching runs on stems as well as on the literal text, because a vacancy
    inflects every noun: an alias stored as "диагностика ПЛК" has to be found
    in "опыт диагностики ПЛК", and "датчики" in "работа с датчиками".
    """
    hay = normalize(text, fold_homoglyphs=True)
    if not hay:
        return False
    hay_tokens = tokens(hay)
    hay_stems = stem_tokens(hay)
    hay_phrase = stem_phrase(text)
    for form in _alias_forms(skill):
        if form and form in hay:
            return True
        ft = tokens(form)
        # multi-word skills: every token present counts as 'named directly'
        if len(ft) >= 2 and ft <= hay_tokens:
            return True
        fs = stem_tokens(form)
        if fs and fs <= hay_stems:
            return True
        # Whole-token containment on stems, the AI layer's own rule: an alias has
        # to sit on token boundaries, so "плк" never matches inside another word.
        stemmed_form = stem_phrase(form)
        if len(stemmed_form) >= 7 and contains_tokens(hay_phrase, stemmed_form):
            return True
    return False
