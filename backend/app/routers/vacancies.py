# -*- coding: utf-8 -*-
"""Vacancy import, relevance marking, mentor reviews."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MentorReview, MentorReviewSkill, Skill, Vacancy
from ..schemas import MentorReviewIn, VacancyImportIn, VacancyRelevanceIn
from ..seed.loader import reset_samples
from ..serializers import mentor_dict, vacancy_dict
from ..services.importers import parse_vacancies
from ..services.quotes import verify_quote
from ..services.scoring import unique_employers_per_skill
from ..services.skills import match_skill
from ..services.text import employer_key
from ..services.vacancy_ai import analyze_stored
from ..services.vacancy_ai import filter_occupation
from ..services.vacancy_ingest import ingest
from .forecast import occupation_name_for

router = APIRouter(prefix="/api/vacancies", tags=["vacancies"])


@router.get("")
def list_vacancies(
    lang: str = "ru",
    include_excluded: bool = True,
    occupation_code: str | None = None,
    region: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    all_rows = db.query(Vacancy).order_by(Vacancy.id).all()
    occupations = {
        (
            v.occupation_code or "",
            v.occupation_name or occupation_name_for(v.occupation_code or "") or v.occupation_code or "",
        )
        for v in all_rows
        if v.occupation_code or v.occupation_name
    }
    query = db.query(Vacancy)
    if occupation_code:
        query = filter_occupation(query, occupation_code)
    if region:
        query = query.filter(Vacancy.region == region)
    rows = query.order_by(Vacancy.id).all()
    counted = [v for v in rows if v.counts_towards_demand]
    employers = {employer_key(v.employer) for v in counted}
    items = rows if include_excluded else counted
    return {
        "items": [vacancy_dict(v, lang) for v in items],
        "occupations": [
            {"code": code or f"name:{name}", "name": name}
            for code, name in sorted(occupations, key=lambda item: item[1].casefold())
        ],
        "summary": {
            "total": len(rows),
            "counted": len(counted),
            "duplicates": sum(1 for v in rows if v.duplicate_of_id),
            "irrelevant": sum(1 for v in rows if not v.relevant),
            "unique_employers": len(employers),
            "samples": sum(1 for v in rows if v.is_sample),
        },
    }


@router.post("/analyze")
def analyze_vacancies(region: str | None = None, occupation_code: str | None = None,
                      only_missing: bool = False,
                      lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    """Read the vacancies already in the project: skills, with the line they came from.

    `region` narrows the reading to the region chosen in step 1. Nothing about the
    syllabus changes here; a quote that is not word for word in its advert is
    dropped before it is stored.
    """
    summary = analyze_stored(db, region=region, occupation_code=occupation_code,
                             only_missing=only_missing)
    query = db.query(Vacancy)
    if occupation_code:
        query = filter_occupation(query, occupation_code)
    rows = query.order_by(Vacancy.id).all()
    return {"summary": summary, "items": [vacancy_dict(v, lang) for v in rows]}


@router.get("/export.csv")
def export_vacancies(occupation_code: str | None = None,
                     region: str | None = None,
                     db: Session = Depends(get_db)) -> StreamingResponse:
    """Export vacancies and verified evidence, optionally scoped to one occupation."""
    query = db.query(Vacancy).order_by(Vacancy.id)
    if occupation_code:
        query = filter_occupation(query, occupation_code)
    if region:
        query = query.filter(Vacancy.region == region)

    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow([
        "external_id", "occupation_code", "occupation", "title", "employer", "region",
        "date_posted", "required_level", "relevant", "excluded_from_counts",
        "skills", "verified_quotes", "source_url", "description",
    ])
    for vacancy in query.all():
        writer.writerow([
            vacancy.external_id or "", vacancy.occupation_code or "", vacancy.occupation_name or "",
            vacancy.title, vacancy.employer, vacancy.region or "",
            vacancy.date_posted.isoformat() if vacancy.date_posted else "",
            vacancy.required_level or "", vacancy.relevant,
            not vacancy.counts_towards_demand,
            "; ".join(skill.raw_name for skill in vacancy.skills),
            "\n".join(
                skill.quote for skill in vacancy.skills
                if skill.quote and skill.quote_verified
            ),
            vacancy.source_url or "", vacancy.raw_text,
        ])
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=vacancies-evidence.csv"},
    )


@router.post("/import")
def import_vacancies(body: VacancyImportIn, db: Session = Depends(get_db)) -> dict:
    """Import from JSON, CSV or pasted text. No live scraping."""
    try:
        rows = parse_vacancies(content=body.content, fmt=body.format)
    except Exception as exc:                       # noqa: BLE001 - user input
        raise HTTPException(400, f"could not parse {body.format}: {exc}") from exc
    if not rows:
        raise HTTPException(400, "no vacancies found in the input")
    if body.replace_samples:
        reset_samples(db, kinds=["vacancies"])
    return ingest(db, rows, source=body.format, region_name=body.region_name)


@router.post("/import/file")
async def import_file(
    file: UploadFile = File(...),
    replace_samples: bool = Form(False),
    region_name: str | None = Form(None),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    name = (file.filename or "").lower()
    fmt = "json" if name.endswith(".json") else "csv" if name.endswith(".csv") else "text"
    try:
        rows = parse_vacancies(content=data, fmt=fmt)
    except Exception as exc:                        # noqa: BLE001
        raise HTTPException(400, f"could not parse {fmt}: {exc}") from exc
    if replace_samples:
        reset_samples(db, kinds=["vacancies"])
    return ingest(db, rows, source=fmt, filename=file.filename, region_name=region_name)


@router.post("/{vacancy_id}/relevance")
def set_relevance(vacancy_id: int, body: VacancyRelevanceIn,
                  db: Session = Depends(get_db)) -> dict:
    v = db.get(Vacancy, vacancy_id)
    if v is None:
        raise HTTPException(404, "vacancy not found")
    v.relevant = body.relevant
    v.relevance_reason = body.reason or v.relevance_reason
    v.relevance_override = True
    db.commit()
    return vacancy_dict(v)


@router.get("/employers")
def employers(lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    """Unique employers per skill - vacancies are never counted twice."""
    per_skill = unique_employers_per_skill(db)
    out = []
    for skill_id, emps in per_skill.items():
        s = db.get(Skill, skill_id)
        if s is None:
            continue
        out.append({"skill": s.localized(lang), "skill_key": s.key,
                    "unique_employers": len(emps)})
    out.sort(key=lambda x: -x["unique_employers"])
    return {"items": out, "in_demand_threshold": 3}


# --------------------------------------------------------------------------- #
# Mentor reviews
# --------------------------------------------------------------------------- #
mentors = APIRouter(prefix="/api/mentor-reviews", tags=["mentor reviews"])


@mentors.get("")
def list_reviews(lang: str = "ru", db: Session = Depends(get_db)) -> list[dict]:
    return [mentor_dict(r, lang) for r in db.query(MentorReview).order_by(MentorReview.id).all()]


@mentors.post("")
def add_review(body: MentorReviewIn, db: Session = Depends(get_db)) -> dict:
    r = MentorReview(
        mentor_name=body.mentor_name, employer=body.employer, region=body.region,
        date=body.date, text=body.text, language=body.language, is_sample=False,
    )
    db.add(r)
    db.flush()
    for raw in body.skills:
        m = match_skill(db, raw, create=True)
        quote = next(
            (line.strip() for line in body.text.splitlines()
             if raw.lower() in line.lower() and verify_quote(line.strip(), body.text)),
            None,
        )
        db.add(MentorReviewSkill(
            review_id=r.id, skill_id=m.skill.id if m else None, raw_name=raw,
            quote=quote, quote_verified=quote is not None,
        ))
    db.commit()
    db.refresh(r)
    return mentor_dict(r, body.language)


@mentors.delete("/{review_id}")
def delete_review(review_id: int, db: Session = Depends(get_db)) -> dict:
    r = db.get(MentorReview, review_id)
    if r is None:
        raise HTTPException(404, "review not found")
    db.delete(r)
    db.commit()
    return {"ok": True}
