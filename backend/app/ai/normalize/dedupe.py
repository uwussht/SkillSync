"""Duplicate vacancies are excluded from counts but stay visible, with a reason."""
from __future__ import annotations

from difflib import SequenceMatcher

from app.ai.normalize.skills import _skeleton, get_registry, normalize_text
from app.ai.schemas import Vacancy

BODY_SIMILARITY = 0.90
MIN_BODY_CHARS = 60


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
            body = normalize_text(vacancy.raw_text)
            if body:
                reg = get_registry()
                emp = reg.normalize_employer(vacancy.employer)
                for other in kept:
                    if reg.normalize_employer(other.employer) != emp:
                        continue
                    other_body = normalize_text(other.raw_text)
                    if not other_body:
                        continue
                    if _bodies_match(body, other_body):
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
