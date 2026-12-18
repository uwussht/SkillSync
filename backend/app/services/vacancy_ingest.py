# -*- coding: utf-8 -*-
"""Turn imported rows into Vacancy records: skill merging, quote extraction,
relevance marking, inclusivity flags and duplicate detection."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import ImportBatch, Region, Skill, Vacancy, VacancySkill
from .dedupe import mark_duplicates
from .inclusivity import scan_text
from .quotes import verify_quote
from app.ai.normalize.skills import is_core_category

from .skills import match_skill, skill_mentioned_in
from .text import employer_key, normalize

LEVEL_WORDS = {
    "Beginner": ["без опыта", "начальный", "junior", "beginner", "стажер", "тәжірибесіз"],
    "Middle": ["middle", "от 2 лет", "от 3 лет", "опытный", "средний"],
    "Senior": ["senior", "ведущий", "от 5 лет", "главный", "жетекші"],
}


def guess_level(text: str, declared: str | None) -> str | None:
    if declared in ("Beginner", "Middle", "Senior"):
        return declared
    low = normalize(text)
    for level, words in LEVEL_WORDS.items():
        if any(normalize(w) in low for w in words):
            return level
    return None


def find_quote(raw_text: str, skill: Skill, declared: str | None = None) -> str | None:
    """Pick a line from the source that names the skill. Verified before use."""
    if declared and verify_quote(declared, raw_text):
        return declared
    for line in (raw_text or "").splitlines():
        line = line.strip()
        if len(line) < 8:
            continue
        if skill_mentioned_in(line, skill) and verify_quote(line, raw_text):
            return line
    return None


def _same_region(db: Session, value: str, target: str) -> bool:
    """Compare a region from a vacancy with the syllabus region in any language."""
    v, t = normalize(value), normalize(target)
    if v == t:
        return True
    for r in db.query(Region).all():
        names = {normalize(r.name_en), normalize(r.name_ru), normalize(r.name_kk),
                 normalize(r.code)}
        if t in names and v in names:
            return True
    return False


def relevance(db: Session, row: dict, matched_skills: list[Skill],
              *, region_name: str | None) -> tuple[bool, str]:
    """Code-based relevance: specialty skills present and region matches."""
    region = (row.get("region") or "").strip()
    if region_name and region and not _same_region(db, region, region_name):
        return False, f"Другой регион ({region}): вне зоны трудоустройства выпускников."
    if not matched_skills:
        return False, (
            "В тексте вакансии не найдено навыков из профиля специальности."
        )
    # Which categories count as the specialty's own work is decided next to the
    # dictionary that defines them, in app/ai/normalize/skills.py. This rule listed
    # three category names of its own, and when the two vocabularies were merged
    # none of them existed any more, so every real import became "irrelevant".
    core = [s for s in matched_skills if is_core_category(s.category)]
    if not core:
        return False, (
            "Найдены только общие навыки, профильные требования отсутствуют."
        )
    return True, "Профиль вакансии соответствует специальности и региону."


def ingest(
    db: Session,
    rows: list[dict],
    *,
    source: str,
    filename: str | None = None,
    region_name: str | None = None,
    is_sample: bool = False,
) -> dict:
    batch = ImportBatch(kind="vacancies", source=source, filename=filename)
    db.add(batch)
    db.flush()

    created: list[Vacancy] = []
    skipped: list[dict] = []
    discarded_quotes = 0

    for row in rows:
        if not row.get("title") and not row.get("raw_text"):
            skipped.append({"reason": "empty_row", "row": row})
            continue
        raw_text = row.get("raw_text") or ""
        v = Vacancy(
            batch_id=batch.id,
            external_id=row.get("external_id"),
            title=row.get("title") or "(без названия)",
            employer=row.get("employer") or "(работодатель не указан)",
            employer_key=employer_key(row.get("employer")),
            region=row.get("region"),
            occupation_code=row.get("occupation_code"),
            occupation_name=row.get("occupation_name"),
            date_posted=row.get("date_posted"),
            experience=row.get("experience"),
            tools=row.get("tools", []),
            certificates=row.get("certificates", []),
            source_url=row.get("source_url"),
            raw_text=raw_text,
            inclusivity_flags=scan_text(raw_text),
            is_sample=is_sample,
        )
        v.required_level = guess_level(raw_text, row.get("required_level"))
        db.add(v)
        db.flush()

        matched: list[Skill] = []
        seen: set[int] = set()
        candidates = list(row.get("skills") or [])
        # also scan the free text against the whole vocabulary
        for sk in db.query(Skill).all():
            if skill_mentioned_in(raw_text, sk):
                candidates.append(sk.key)

        for raw_name in candidates:
            m = match_skill(db, raw_name, create=bool(row.get("skills")))
            if m is None or m.skill.id in seen:
                continue
            seen.add(m.skill.id)
            matched.append(m.skill)
            quote = find_quote(raw_text, m.skill)
            if quote is None and raw_name in (row.get("skills") or []):
                discarded_quotes += 1
            db.add(VacancySkill(
                vacancy_id=v.id, skill_id=m.skill.id, raw_name=str(raw_name),
                level=guess_level(quote or raw_text, row.get("required_level")),
                quote=quote, quote_verified=quote is not None,
                quote_language=None,
            ))

        ok, reason = relevance(db, row, matched, region_name=region_name)
        v.relevant = ok
        v.relevance_reason = reason
        created.append(v)

    db.flush()
    duplicates = mark_duplicates(db, created)
    db.commit()

    return {
        "batch_id": batch.id,
        "imported": len(created),
        "duplicates_excluded": duplicates,
        "irrelevant": sum(1 for v in created if not v.relevant),
        "counted": sum(1 for v in created if v.counts_towards_demand),
        "skipped": skipped,
        "quotes_discarded": discarded_quotes,
    }
