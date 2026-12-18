# -*- coding: utf-8 -*-
"""Regions, specialties, skills, i18n and system status."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Region, Skill, Specialty, Syllabus
from ..seed.loader import reset_samples, seed_all
from ..serializers import skill_dict
from ..services import course_catalog, llm

router = APIRouter(prefix="/api", tags=["catalog"])
I18N_DIR = Path(__file__).resolve().parent.parent / "i18n"


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "demo_mode": settings.demo_mode}


@router.get("/status")
def status(db: Session = Depends(get_db)) -> dict:
    return {
        "ai": llm.status(),
        "defaults": {
            "region": settings.default_region,
            "specialty": settings.default_specialty,
            "language": settings.default_language,
        },
        "data": {
            "syllabi": db.query(Syllabus).count(),
            "has_sample_data": db.query(Syllabus).filter(Syllabus.is_sample.is_(True)).count() > 0,
        },
    }


@router.get("/i18n/{lang}")
def i18n(lang: str) -> dict:
    path = I18N_DIR / f"{lang}.json"
    if not path.exists():
        raise HTTPException(404, f"language '{lang}' not available")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/regions")
def regions(db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": r.id, "code": r.code, "name_en": r.name_en,
             "name_ru": r.name_ru, "name_kk": r.name_kk, "is_sample": r.is_sample}
            for r in db.query(Region).order_by(Region.name_en).all()]


@router.get("/specialties")
def specialties(db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": s.id, "code": s.code, "name_en": s.name_en,
             "name_ru": s.name_ru, "name_kk": s.name_kk, "is_sample": s.is_sample}
            for s in db.query(Specialty).order_by(Specialty.name_en).all()]


@router.get("/skills")
def skills(lang: str = "ru", db: Session = Depends(get_db)) -> list[dict]:
    return [skill_dict(s, lang) for s in db.query(Skill).order_by(Skill.key).all()]


@router.post("/demo/seed")
def seed(db: Session = Depends(get_db)) -> dict:
    return seed_all(db)


@router.post("/demo/reset")
def reset(kinds: list[str] | None = None, db: Session = Depends(get_db)) -> dict:
    """Remove sample rows so real data can replace them."""
    return reset_samples(db, kinds=kinds)


@router.get("/courses")
def courses(q: str = "", track: str | None = None, limit: int = 20) -> dict:
    """The external course catalogue the college supplied.

    Data, not AI output: `data/courses/*.xlsx`, exported by
    `scripts/export_courses.py`. `q` is matched in code, and every row carries
    the words it matched on.
    """
    catalog = course_catalog.load_catalog()
    matches = course_catalog.search(q, track=track, limit=max(1, min(limit, 100)))
    return {
        "source_file": catalog.source_file,
        "source_sheet": catalog.source_sheet,
        "count": catalog.count,
        "tracks": catalog.tracks,
        "query": q,
        "track": track,
        "items": [m.as_dict() for m in matches],
    }
