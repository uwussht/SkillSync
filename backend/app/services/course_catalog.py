# -*- coding: utf-8 -*-
"""The external course catalogue, and matching one skill against it.

Where it comes from
-------------------
`data/courses/courses_all_professions_2026_v3.xlsx` is the workbook the team
delivered: 204 online courses across twelve professional tracks, with the
platform, the skills each one covers, a level, a duration and a link.
`scripts/export_courses.py` flattens its "Все курсы" sheet into the JSON this
module reads. The workbook is data - it is never edited by hand and never sent
to the model.

What this module decides, and what it does not
----------------------------------------------
Nothing here asks the LLM anything. The AI's only say in this part of the app is
the split and the type of a skill (`services/stability.py`): stable, changing,
company-internal. Which course answers a changing skill is a text match computed
here, in code, and every match carries the words it matched on, so the methodist
can see why a course was suggested instead of being handed a ranked list to
trust.

The match
---------
A course is measured against the wordings of one skill:

* the **changing part** - the product or version the employers named
  ("TIA Portal V18"). A course that names it is the whole point, so it weighs
  most;
* the **stable part** and every alias of the skill ("программирование ПЛК",
  "ladder logic", "plc programming"), matched whole-phrase first and then by
  stemmed tokens, so Russian endings do not cost a match;
* the **level** asked for, which only ever adds a little: a beginner course for
  a middle-level gap is still worth showing, with the mismatch named.

A course under `MIN_SCORE` is not shown at all: a catalogue of 204 courses will
always produce *some* overlap, and a weak suggestion costs the methodist more
time than no suggestion.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.ai.normalize.skills import contains_tokens

from ..config import PROJECT_DIR
from .text import normalize, stem_tokens

CATALOG_PATH = PROJECT_DIR / "data" / "courses" / "courses_all_professions_2026_v3.json"

# --------------------------------------------------------------------------- #
# Weights. Everything a match can earn, in one place.
# --------------------------------------------------------------------------- #
PRODUCT_POINTS = 45          # the course names the product the employers named
PRODUCT_BASE_POINTS = 30     # it names the product but not the release asked for
CORE_PHRASE_POINTS = 30      # a skill wording stands in the course as written
CORE_EXTRA_POINTS = 10       # each further wording, capped below
CORE_MAX = 45
TOKEN_POINTS = 5             # per stemmed word shared with the skill
TOKEN_MAX = 20
LEVEL_POINTS = 10            # the course is written for the level asked for
LEVEL_NEAR_POINTS = 5        # one step away, or the level is not stated
MIN_SCORE = 30               # below this the course is not shown at all
DEFAULT_LIMIT = 5

#: Catalogue levels as the workbook spells them, in our three.
LEVEL_MAP = {
    "beginner": "beginner",
    "introductory": "beginner",
    "basic": "beginner",
    "intermediate": "middle",
    "advanced": "senior",
}
LEVEL_ORDER = ("beginner", "middle", "senior")

#: Words that match everything and therefore mean nothing here.
STOPWORDS = {
    "и", "или", "для", "the", "and", "for", "with", "of", "in", "to", "a", "an",
    "курс", "курсы", "course", "introduction", "основы", "fundamentals",
}
MIN_TOKEN_LEN = 3


@dataclass(frozen=True)
class CatalogCourse:
    """One row of the workbook. Data, never AI output."""

    id: str
    track: str
    title: str
    provider: str = ""
    skills: tuple[str, ...] = ()
    level: str | None = None          # as the workbook spells it
    duration: str | None = None
    url: str | None = None

    @property
    def level_key(self) -> str | None:
        """The workbook's level in the three this app uses, or None if unknown."""
        return LEVEL_MAP.get(normalize(self.level)) if self.level else None

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "track": self.track,
            "title": self.title,
            "provider": self.provider,
            "skills": list(self.skills),
            "level": self.level,
            "level_key": self.level_key,
            "duration": self.duration,
            "url": self.url,
        }


@dataclass
class Catalog:
    source_file: str
    source_sheet: str
    courses: list[CatalogCourse]
    tracks: dict[str, int] = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.courses)


@dataclass
class SkillTerms:
    """What a skill is called, split the way the match uses it."""

    core: list[str] = field(default_factory=list)      # the lasting wordings
    product: list[str] = field(default_factory=list)   # the part that changes
    level: str | None = None


@dataclass
class CourseMatch:
    course: CatalogCourse
    score: int
    matched: list[str] = field(default_factory=list)   # the words that matched
    missing: list[str] = field(default_factory=list)   # what it does not cover

    def as_dict(self) -> dict:
        out = self.course.as_dict()
        out.update({"score": self.score, "matched": self.matched,
                    "missing": self.missing})
        return out


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=4)
def load_catalog(path: str | None = None) -> Catalog:
    """Read the exported workbook. Cached: it is a file that does not change.

    A missing file is not an error. The catalogue is a dataset the college
    supplies, and the rest of the app - the score, the route, the syllabus
    change - works without it; the course panel then simply says there is no
    catalogue, instead of the whole screen failing.
    """
    source = Path(path) if path else CATALOG_PATH
    if not source.exists():
        return Catalog(source_file="", source_sheet="", courses=[], tracks={})
    payload = json.loads(source.read_text(encoding="utf-8"))
    courses = [
        CatalogCourse(
            id=str(row.get("id") or ""),
            track=str(row.get("track") or ""),
            title=str(row.get("title") or ""),
            provider=str(row.get("provider") or ""),
            skills=tuple(str(s) for s in (row.get("skills") or [])),
            level=row.get("level"),
            duration=row.get("duration"),
            url=row.get("url"),
        )
        for row in payload.get("courses", [])
        if (row.get("title") or "").strip()
    ]
    return Catalog(
        source_file=str(payload.get("source_file") or source.name),
        source_sheet=str(payload.get("source_sheet") or ""),
        courses=courses,
        tracks=dict(payload.get("tracks") or {}),
    )


def tracks() -> dict[str, int]:
    return dict(load_catalog().tracks)


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #
def _haystack(course: CatalogCourse) -> str:
    return normalize(" ".join([course.title, " ".join(course.skills), course.track]))


def _useful_tokens(text: str) -> set[str]:
    return {
        tok for tok in stem_tokens(text)
        if len(tok) >= MIN_TOKEN_LEN and tok not in STOPWORDS
    }


def _phrase_in(phrase: str, course: CatalogCourse, haystack: str) -> bool:
    """Is this wording in the course, as written or with endings folded?"""
    needle = normalize(phrase)
    if not needle:
        return False
    if needle in haystack:
        return True
    return contains_tokens(course.title, phrase) or any(
        contains_tokens(skill, phrase) for skill in course.skills
    )


def _product_base(phrase: str) -> str:
    """The product without the release: "TIA Portal V18" -> "TIA Portal".

    A catalogue is almost never on the release an advert names - it says
    "TIA Portal", the advert says "V18". Dropping the match there would hide the
    one course that is actually about the product, so the base name scores less
    than the full one and the release is listed as missing. That is the same
    judgement `pipelines/courses.py` makes about a course on the wrong version.
    """
    words = phrase.split()
    while len(words) > 1 and any(ch.isdigit() for ch in words[-1]):
        words = words[:-1]
    return " ".join(words)


def _level_gap(course: CatalogCourse, level: str | None) -> int | None:
    """How many steps the course sits from the level asked for, None if unknown."""
    if not level or course.level_key is None:
        return None
    if level not in LEVEL_ORDER:
        return None
    return abs(LEVEL_ORDER.index(course.level_key) - LEVEL_ORDER.index(level))


def score_course(course: CatalogCourse, terms: SkillTerms) -> CourseMatch:
    """One course against one skill. Pure arithmetic over text - no model."""
    haystack = _haystack(course)
    matched: list[str] = []
    missing: list[str] = []
    score = 0

    product_hit = next(
        (p for p in terms.product if p.strip() and _phrase_in(p, course, haystack)), None
    )
    base_hit = None
    if not product_hit:
        for p in terms.product:
            base = _product_base(p.strip())
            if base and base != p.strip() and _phrase_in(base, course, haystack):
                base_hit = (p.strip(), base)
                break
    if product_hit:
        score += PRODUCT_POINTS
        matched.append(product_hit)
    elif base_hit:
        score += PRODUCT_BASE_POINTS
        matched.append(base_hit[1])
        missing.append(base_hit[0])
    elif terms.product:
        missing.append(terms.product[0])

    core_hits = [c for c in terms.core if c.strip() and _phrase_in(c, course, haystack)]
    if core_hits:
        earned = CORE_PHRASE_POINTS + CORE_EXTRA_POINTS * (len(core_hits) - 1)
        score += min(CORE_MAX, earned)
        matched.extend(core_hits[:3])
    elif terms.core:
        missing.append(terms.core[0])

    wanted = set()
    for wording in terms.core[:6] + terms.product[:2]:
        wanted |= _useful_tokens(wording)
    shared = wanted & _useful_tokens(haystack)
    if shared:
        score += min(TOKEN_MAX, TOKEN_POINTS * len(shared))

    gap = _level_gap(course, terms.level)
    if gap == 0:
        score += LEVEL_POINTS
    elif gap is None:
        score += LEVEL_NEAR_POINTS
    elif gap == 1:
        score += LEVEL_NEAR_POINTS
        missing.append(f"level:{course.level_key}")
    else:
        missing.append(f"level:{course.level_key}")

    return CourseMatch(course=course, score=int(score), matched=matched, missing=missing)


def match_courses(terms: SkillTerms, *, limit: int = DEFAULT_LIMIT,
                  min_score: int = MIN_SCORE,
                  catalog: Catalog | None = None) -> list[CourseMatch]:
    """The courses worth showing for this skill, best first.

    Ties break on the course id, so the same skill always produces the same list:
    a demo that reorders itself between two runs is a demo nobody trusts.
    """
    cat = catalog or load_catalog()
    if not (terms.core or terms.product):
        return []
    matches = [score_course(c, terms) for c in cat.courses]
    matches = [m for m in matches if m.score >= min_score]
    matches.sort(key=lambda m: (-m.score, m.course.id))
    return matches[:limit]


def search(query: str, *, limit: int = DEFAULT_LIMIT, track: str | None = None,
           min_score: int = MIN_SCORE) -> list[CourseMatch]:
    """Free-text lookup, for the catalogue endpoint the screens browse with."""
    cat = load_catalog()
    if track:
        wanted = normalize(track)
        cat = Catalog(cat.source_file, cat.source_sheet,
                      [c for c in cat.courses if normalize(c.track) == wanted],
                      cat.tracks)
    if not query.strip():
        return [CourseMatch(course=c, score=0) for c in cat.courses[:limit]]
    return match_courses(SkillTerms(core=[query]), limit=limit,
                         min_score=min_score, catalog=cat)
