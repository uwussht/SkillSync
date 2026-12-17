"""Duplicate vacancies are excluded from counts but stay visible, with a reason.

One set of rules, two callers: this module decides, `app/services/dedupe.py` applies
the same decision to database rows. Both go through `duplicate_match`, so an advert
excluded in the CLI is excluded over the API for the same stated reason.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from app.ai.normalize.skills import _skeleton, get_registry, normalize_text
from app.ai.schemas import Vacancy

BODY_SIMILARITY = 0.90
MIN_BODY_CHARS = 60
TITLE_SIMILARITY = 0.80


@dataclass(frozen=True)
class Posting:
    """The only five things duplicate detection looks at.

    A plain value, so the rules below can be applied to a database row and to a
    schema object without either data model leaking into the other.
    """

    employer: str = ""
    title: str = ""
    body: str = ""
    external_id: str | None = None
    source_url: str | None = None


@dataclass(frozen=True)
class DuplicateMatch:
    """Why one posting is a duplicate of another. The wording is the caller's."""

    code: str            # same_external_id | same_url | same_title | near_identical_body
    match_pct: int = 0   # how much of the text matched, for the methodist to read


def _title_similarity(a: str, b: str) -> float:
    """1.0 when two titles reduce to the same skeleton, else token overlap."""
    if _skeleton(a) and _skeleton(a) == _skeleton(b):
        return 1.0
    first, second = set(normalize_text(a).split()), set(normalize_text(b).split())
    if not first or not second:
        return 0.0
    return len(first & second) / len(first | second)


def duplicate_match(new: Posting, other: Posting) -> DuplicateMatch | None:
    """Is `new` the same advert as `other`? The rules, in the order they are checked.

    An identifier from the source settles it outright. Otherwise the two must come
    from the same employer - a title that repeats across employers is just a common
    job - and then either the title is the same advert's title and the body broadly
    agrees, or the bodies themselves are near-identical.
    """
    if new.external_id and new.external_id == other.external_id:
        return DuplicateMatch("same_external_id", 100)
    if new.source_url and new.source_url == other.source_url:
        return DuplicateMatch("same_url", 100)

    registry = get_registry()
    if registry.normalize_employer(new.employer) != registry.normalize_employer(other.employer):
        return None

    title = _title_similarity(new.title, other.title)
    body = _body_similarity(normalize_text(new.body), normalize_text(other.body))

    if title >= 0.99 and body >= 0.5:
        return DuplicateMatch("same_title", int(round(max(title, body) * 100)))
    if title >= TITLE_SIMILARITY and body >= BODY_SIMILARITY:
        return DuplicateMatch("near_identical_body", int(round(body * 100)))
    if _bodies_match(normalize_text(new.body), normalize_text(other.body)):
        return DuplicateMatch("near_identical_body", int(round(max(body, BODY_SIMILARITY) * 100)))
    return None


def _body_similarity(a: str, b: str) -> float:
    if len(a) < MIN_BODY_CHARS or len(b) < MIN_BODY_CHARS:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _bodies_match(a: str, b: str) -> bool:
    """One body reposted with a line added is still the same vacancy.

    Plain similarity punishes appended text, so we also accept the case where the
    shorter body appears almost whole inside the longer one.
    """
    if len(a) < MIN_BODY_CHARS or len(b) < MIN_BODY_CHARS:
        return False
    matcher = SequenceMatcher(None, a, b)
    if matcher.ratio() >= BODY_SIMILARITY:
        return True
    block = matcher.find_longest_match(0, len(a), 0, len(b))
    return block.size / min(len(a), len(b)) >= BODY_SIMILARITY


def _posting(v: Vacancy) -> Posting:
    return Posting(employer=v.employer or "", title=v.title or "",
                   body=v.raw_text or "", source_url=v.source_url)


def _fingerprint(v: Vacancy) -> str:
    reg = get_registry()
    return f"{reg.normalize_employer(v.employer)}|{_skeleton(v.title)}"


def dedupe_vacancies(vacancies: list[Vacancy]) -> list[Vacancy]:
    """Mark duplicates in place and return the same list.

    A vacancy is a duplicate when it shares employer+title with an earlier one, or when
    its body text is >=90% similar to an earlier vacancy from the same employer. The
    earliest posting wins; duplicates keep `duplicate_of` and an `excluded_reason`.
    """
    kept: list[Vacancy] = []
    seen: dict[str, Vacancy] = {}
    for vacancy in sorted(
        vacancies, key=lambda v: (v.posted_at is None, v.posted_at or "", v.id)
    ):
        vacancy.duplicate_of = None
        fp = _fingerprint(vacancy)
        original = seen.get(fp)
        if original is None:
            posting = _posting(vacancy)
            for other in kept:
                if duplicate_match(posting, _posting(other)):
                    original = other
                    break
        if original is not None and original.id != vacancy.id:
            vacancy.duplicate_of = original.id
            vacancy.excluded_reason = (
                f"Duplicate of vacancy {original.id} "
                f"({original.employer}, {original.title})"
            )
        else:
            seen[fp] = vacancy
        kept.append(vacancy)
    by_id = {v.id: v for v in kept}
    return [by_id[v.id] for v in vacancies]


def counted(vacancies: list[Vacancy]) -> list[Vacancy]:
    """The vacancies that may contribute to any score: relevant and not duplicates."""
    return [v for v in vacancies if v.relevant and not v.duplicate_of]


def unique_employers(vacancies: list[Vacancy]) -> set[str]:
    """Unique employers, not vacancies. Duplicates and irrelevant ones excluded."""
    reg = get_registry()
    keys = {
        v.employer_key or reg.normalize_employer(v.employer) for v in counted(vacancies)
    }
    return {k for k in keys if k}
