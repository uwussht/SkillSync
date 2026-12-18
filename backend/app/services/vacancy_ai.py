# -*- coding: utf-8 -*-
"""Read the vacancies already in the project with the AI pipeline.

Step 3 of the workflow does not ask the methodist to paste anything: the
vacancies are in the database, and this is what reads them. For each one the
pipeline names the skills it finds and quotes the line it found them in; a quote
that does not occur word for word in that advert is dropped before it is stored,
so a skill can appear with no quote but never with an invented one.

Nothing about the syllabus changes here. This only records what the adverts say,
which is the evidence the later steps reason over.

With DEMO_MODE the answers come from the recorded files in app/ai/cache and no
connection is opened; with no recording the pipeline falls back to its skill
dictionary, says so in a warning, and the screen labels it.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.pipelines.vacancies import extract_vacancy
from app.models import Skill, Vacancy, VacancySkill
from app.services._bridge import as_vacancy
from app.services.skills import match_skill


def filter_occupation(query, selector: str):
    """Filter by an NKZ code or an explicit name-only occupation selector."""
    if selector.startswith("name:"):
        return query.filter(Vacancy.occupation_name == selector[5:].strip())
    code = selector.removeprefix("nkz_").strip()
    return query.filter(Vacancy.occupation_code == code)


def _level(value) -> str | None:
    return getattr(value, "value", None) or (value if isinstance(value, str) else None)


def analyze_stored(db: Session, *, region: str | None = None,
                   occupation_code: str | None = None,
                   only_missing: bool = False) -> dict:
    """Run the AI extraction over the vacancies in the database.

    `region` narrows it to the region the methodist chose in step 1, so the
    reading matches the scope the rest of the workflow runs in. Returns what was
    read, how many skills and verified quotes came out, and how many adverts the
    model could not be reached for - the screen shows all three rather than
    implying every line was read by a model.
    """
    query = db.query(Vacancy)
    if region:
        query = query.filter(Vacancy.region == region)
    if occupation_code:
        query = filter_occupation(query, occupation_code)
    rows = query.all()

    read = skills_found = quotes_verified = quotes_dropped = by_dictionary = 0
    for row in rows:
        if only_missing and row.skills:
            continue
        result = extract_vacancy(as_vacancy(row))
        read += 1
        quotes_dropped += result.dropped_quotes
        if result.meta.model == "dictionary-fallback":
            by_dictionary += 1

        extraction = result.data
        mentions = getattr(extraction, "skills", []) or []

        # Replace this advert's mentions rather than adding to them: a second run
        # of the same reading must not double every skill.
        db.query(VacancySkill).filter(VacancySkill.vacancy_id == row.id).delete()
        seen: set[int] = set()
        for mention in mentions:
            raw = (mention.raw_text or "").strip()
            if not raw:
                continue
            match = match_skill(db, raw, create=False)
            skill: Skill | None = match.skill if match else None
            if skill is not None and skill.id in seen:
                continue
            if skill is not None:
                seen.add(skill.id)
            quote = mention.quote.text if mention.quote else None
            if quote:
                quotes_verified += 1
            skills_found += 1
            db.add(VacancySkill(
                vacancy_id=row.id,
                skill_id=skill.id if skill else None,
                raw_name=raw[:256],
                level=_level(mention.level),
                quote=quote,
                quote_verified=bool(quote),
                quote_language=getattr(getattr(mention, "lang", None), "value", None),
            ))

        # The methodist's own call on relevance stands; the model may not undo it.
        if not row.relevance_override and hasattr(extraction, "relevant"):
            row.relevant = bool(extraction.relevant)
            row.relevance_reason = getattr(extraction, "relevance_reason", "") or None

    db.commit()
    return {
        "read": read,
        "skills_found": skills_found,
        "quotes_verified": quotes_verified,
        "quotes_dropped": quotes_dropped,
        "by_dictionary": by_dictionary,
        "by_model": read - by_dictionary,
        "region": region,
        "occupation_code": occupation_code,
    }
