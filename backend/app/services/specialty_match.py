# -*- coding: utf-8 -*-
"""Which specialty an uploaded syllabus belongs to.

A methodist who uploads a programme without naming its specialty used to get
the one configured as the default, silently. An Informatics programme was then
compared against automation vacancies and scored 0 %, which reads as "the
programme teaches nothing employers want" when it actually means "this was
measured against the wrong trade".

So the specialty is now chosen from the document's own words. Every number here
is computed in code, as everywhere else in this project: the LLM is not asked
which specialty a syllabus is, because that is a decision the methodist has to
be able to check and overrule.

Two signals, 0-100 together:

| Signal | Max | How |
| --- | --- | --- |
| Name | 40 | the specialty's own name (kk/ru/en), by how many of its distinctive words the document uses |
| Skills | 60 | the specialty's dictionary, by how much of it the document's sections and topics mention |

Below `MIN_SCORE` nothing is claimed: the caller is told no specialty resembles
the document, and the configured default stands, flagged for review.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.ai.normalize.skills import get_specialty_registries

from ..models import Specialty
from .text import normalize, stem_tokens

# Weights and thresholds, in one place so a deployment can reason about them.
NAME_POINTS = 40
SKILL_POINTS = 60
# Full marks for the name once this share of its distinctive words is present.
NAME_FULL_AT = 1.0
# Full marks for the skills at this share of the specialty's dictionary: a
# syllabus covers its trade, never the whole vocabulary of job adverts.
SKILL_FULL_AT = 0.25
# Below this the match is not worth asserting.
MIN_SCORE = 25

# Words that name no trade: they sit in most specialty names and would make
# every specialty look alike.
NAME_STOPWORDS = frozenset({
    "и", "в", "на", "по", "для", "the", "of", "and", "men", "zhane",
    "техническое", "обслуживание", "технических", "основы", "дело",
    "maintenance", "technical", "service", "studies",
})
MIN_WORD_LENGTH = 3


@dataclass
class SpecialtyCandidate:
    """One specialty, scored against the document, with its evidence."""

    specialty: Specialty
    score: int
    name_score: int
    skill_score: int
    name_hits: list[str] = field(default_factory=list)
    skill_hits: list[str] = field(default_factory=list)

    def as_dict(self, lang: str = "ru") -> dict:
        return {
            "specialty_id": self.specialty.id,
            "code": self.specialty.code,
            "name": self.specialty.localized(lang),
            "score": self.score,
            "name_score": self.name_score,
            "skill_score": self.skill_score,
            # The evidence, so "why this specialty?" has an answer the methodist
            # can check against the document in front of them.
            "name_hits": self.name_hits,
            "skill_hits": self.skill_hits,
        }


def _distinctive_words(*names: str) -> dict[str, str]:
    """Stem -> the word as the specialty's name actually spells it.

    Matching is done on stems with look-alike letters folded; the evidence shown
    to the methodist is the original word, because "иhфopmatиk" is the folded
    form of "информатика" and means nothing to a reader.
    """
    words: dict[str, str] = {}
    for name in names:
        for original in normalize(name).split():
            if len(original) < MIN_WORD_LENGTH or original in NAME_STOPWORDS:
                continue
            for stem in stem_tokens(original):
                words.setdefault(stem, original)
    return words


def _round_half_up(value: float) -> int:
    return int(value + 0.5)


def score_specialty(specialty: Specialty, text: str, haystack: set[str]) -> SpecialtyCandidate:
    """Score one specialty against a document, and say what matched."""
    registry = get_specialty_registries().get(specialty.code)

    words = _distinctive_words(specialty.name_ru, specialty.name_kk, specialty.name_en,
                               specialty.code.replace("_", " "))
    name_hits = sorted(word for stem, word in words.items() if stem in haystack)
    name_share = len(name_hits) / len(words) if words else 0.0
    name_score = _round_half_up(NAME_POINTS * min(1.0, name_share / NAME_FULL_AT))

    keys = sorted(registry.skills) if registry else []
    skill_hits: list[str] = []
    for key in keys:
        skill = registry.skills[key]
        forms = [*skill.label.values(), *skill.aliases, key.replace("_", " ")]
        if any(normalize(form) and normalize(form) in text for form in forms):
            skill_hits.append(key)
    skill_share = len(skill_hits) / len(keys) if keys else 0.0
    skill_score = _round_half_up(SKILL_POINTS * min(1.0, skill_share / SKILL_FULL_AT))

    return SpecialtyCandidate(
        specialty=specialty,
        score=min(100, name_score + skill_score),
        name_score=name_score,
        skill_score=skill_score,
        name_hits=name_hits,
        skill_hits=skill_hits,
    )


def rank_specialties(db: Session, text: str) -> list[SpecialtyCandidate]:
    """Every specialty in the catalog, best match first."""
    probe = normalize(text or "")
    haystack = set(stem_tokens(probe))
    ranked = [score_specialty(s, probe, haystack) for s in db.query(Specialty).all()]
    # A tie is broken by the specialty's own name, so the order never depends on
    # the order rows came back in.
    ranked.sort(key=lambda c: (-c.score, c.specialty.code))
    return ranked


@dataclass
class SpecialtyChoice:
    """What was chosen, how sure, and what else was close."""

    chosen: SpecialtyCandidate | None
    alternatives: list[SpecialtyCandidate]
    confident: bool

    def as_dict(self, lang: str = "ru") -> dict:
        return {
            "chosen": self.chosen.as_dict(lang) if self.chosen else None,
            "confident": self.confident,
            "min_score": MIN_SCORE,
            "alternatives": [c.as_dict(lang) for c in self.alternatives],
        }


def choose_specialty(db: Session, text: str, *, limit: int = 3) -> SpecialtyChoice:
    """Pick the specialty a document most resembles, or admit that none does.

    `confident` is False when the best score is below MIN_SCORE. The caller
    keeps its own fallback then; what it must not do is present the fallback as
    if the document had been recognised.
    """
    ranked = rank_specialties(db, text)
    if not ranked:
        return SpecialtyChoice(chosen=None, alternatives=[], confident=False)
    best = ranked[0]
    return SpecialtyChoice(
        chosen=best if best.score >= MIN_SCORE else None,
        alternatives=[c for c in ranked[1:limit] if c.score > 0],
        confident=best.score >= MIN_SCORE,
    )


def demand_belongs_to_specialty(db: Session, syllabus, skill_keys: list[str]) -> dict:
    """Is the demand this syllabus is measured against from its own trade?

    A 0 % match means one of two very different things: the programme teaches
    none of what employers ask for, or the vacancies on file are for another
    trade entirely. Telling them apart is a count, not a judgement: how many of
    the in-demand skills come from this specialty's own dictionary.
    """
    specialty = syllabus.specialty
    code = specialty.code if specialty else ""
    registry = get_specialty_registries().get(code) if code else None
    own = set(registry.skills) if registry else set()
    shared = [k for k in skill_keys if k in own]
    return {
        "specialty": code,
        "in_demand": len(skill_keys),
        "from_this_specialty": len(shared),
        # No overlap at all, with demand data present, means the vacancies are
        # for a different trade and the score says nothing about this programme.
        "demand_is_other_specialty": bool(skill_keys) and not shared and bool(own),
    }
