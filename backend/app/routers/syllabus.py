# -*- coding: utf-8 -*-
"""Syllabus upload, extraction review, locking and preview."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import LearningOutcome, Module, Region, Specialty, Syllabus, Topic
from ..schemas import LockIn, SyllabusConfirm
from ..serializers import syllabus_dict
from ..services.extract import parse_syllabus_text, read_upload
from ..services.specialty_match import choose_specialty, rank_specialties
from ..services.versions import record_confirmed_version

router = APIRouter(prefix="/api/syllabi", tags=["syllabus"])


def get_syllabus(syllabus_id: int, db: Session) -> Syllabus:
    s = db.get(Syllabus, syllabus_id)
    if s is None:
        raise HTTPException(404, "syllabus not found")
    return s


def _by_name(db: Session, model, name: str):
    """Find a catalog row by any of its names or its code.

    The region and the specialty are rows, not constants: the configured
    default is only a name we look up here, so a deployment can change it
    in .env without touching the code.
    """
    wanted = (name or "").strip().casefold()
    if not wanted:
        return None
    for row in db.query(model).all():
        candidates = (row.code, row.name_en, row.name_ru, row.name_kk)
        if any((c or "").strip().casefold() == wanted for c in candidates):
            return row
    return None


@router.get("")
def list_syllabi(db: Session = Depends(get_db)) -> list[dict]:
    return [syllabus_dict(s, with_modules=False)
            for s in db.query(Syllabus).order_by(Syllabus.id.desc()).all()]


@router.get("/{syllabus_id}")
def get_one(syllabus_id: int, db: Session = Depends(get_db)) -> dict:
    return syllabus_dict(get_syllabus(syllabus_id, db))


@router.get("/{syllabus_id}/preview")
def preview(syllabus_id: int, db: Session = Depends(get_db)) -> dict:
    """Plain-text preview of the uploaded document, shown in the app."""
    s = get_syllabus(syllabus_id, db)
    return {"id": s.id, "source_type": s.source_type,
            "filename": s.source_filename, "text": s.raw_text,
            "lines": s.raw_text.splitlines()}


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    region_id: int | None = Form(None),
    specialty_id: int | None = Form(None),
    language: str = Form("ru"),
    db: Session = Depends(get_db),
) -> dict:
    """Upload DOCX or text-based PDF. Returns the extraction for review.

    Nothing is analyzed until the methodist confirms the extraction.
    """
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    result = read_upload(file.filename or "", data)
    if "pdf_has_no_text_layer" in result.warnings:
        raise HTTPException(
            422,
            "This PDF has no text layer (scanned image). Upload a DOCX or a "
            "text-based PDF.",
        )

    stored = settings.storage_path / "uploads"
    stored.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    stored_path = stored / f"{stamp}_{(file.filename or 'syllabus')[:80]}"
    stored_path.write_bytes(data)

    # An upload that names no region falls back to the configured default, so
    # the syllabus is never left without the context the analysis needs.
    # Anything the methodist picks wins, and so does the confirm step.
    if region_id is not None and db.get(Region, region_id) is None:
        raise HTTPException(400, "unknown region")
    if specialty_id is not None and db.get(Specialty, specialty_id) is None:
        raise HTTPException(400, "unknown specialty")
    if region_id is None:
        default_region = _by_name(db, Region, settings.default_region)
        region_id = default_region.id if default_region else None

    extracted = parse_syllabus_text(result.text)

    # The specialty is read from the document rather than defaulted to whichever
    # one the deployment was configured with: analysing an Informatics programme
    # against automation vacancies scores it 0 %, which reads as "teaches nothing
    # employers want" when it means "measured against the wrong trade". Where no
    # specialty in the catalog resembles the document, that is said outright and
    # the default stands, flagged — a guess is never dressed up as a reading.
    specialty_match: dict | None = None
    if specialty_id is None:
        choice = choose_specialty(db, result.text)
        specialty_match = choice.as_dict(language)
        if choice.chosen is not None:
            specialty_id = choice.chosen.specialty.id
            extracted.warnings.append("specialty_guessed")
        else:
            default_specialty = _by_name(db, Specialty, settings.default_specialty)
            specialty_id = default_specialty.id if default_specialty else None
            extracted.warnings.append("no_similar_specialty")

    syl = Syllabus(
        title=extracted.title or (file.filename or "Учебная программа"),
        region_id=region_id, specialty_id=specialty_id,
        source_type=result.kind, source_filename=file.filename,
        stored_path=str(stored_path), raw_text=result.text,
        language=language, extraction_confirmed=False, is_sample=False,
        declared_total_hours=extracted.declared_total_hours,
        declared_theory_hours=extracted.declared_theory_hours,
        declared_practice_hours=extracted.declared_practice_hours,
    )
    db.add(syl)
    db.flush()
    for mi, m in enumerate(extracted.modules):
        module = Module(syllabus_id=syl.id, code=m.code, title=m.title, position=mi,
                        theory_hours=m.theory_hours, practice_hours=m.practice_hours,
                        source_quote=m.source_quote)
        db.add(module)
        db.flush()
        for ti, t in enumerate(m.topics):
            db.add(Topic(module_id=module.id, title=t.title, hours=t.hours, position=ti))
        for oi, o in enumerate(m.outcomes):
            db.add(LearningOutcome(module_id=module.id, text=o.text,
                                   level=o.level, position=oi))
    db.commit()
    db.refresh(syl)
    # What the parser could not find is said plainly here. An extraction that
    # found nothing used to look like a normal review screen, and confirming it
    # replaced the methodist's programme with an empty one.
    warnings = list(result.warnings) + list(extracted.warnings)
    note = ("Проверьте и при необходимости исправьте распознанные данные "
            "перед анализом.")
    if "no_modules_found" in warnings:
        note = ("Не удалось распознать ни одного раздела. Проверьте документ и "
                "внесите разделы и темы вручную — анализ пустой программы "
                "невозможен.")
    elif "module_hours_missing" in warnings and extracted.declared_total_hours:
        note = (f"Документ заявляет {extracted.declared_total_hours} часов, но "
                "часы по разделам в нём не указаны. Проставьте их перед анализом.")
    elif "hours_mismatch" in warnings:
        note = (f"Сумма часов по разделам не совпадает с заявленной в документе "
                f"({extracted.declared_total_hours}). Проверьте часы.")
    return {
        "syllabus": syllabus_dict(syl),
        "warnings": warnings,
        "needs_confirmation": True,
        "note": note,
        # How the specialty was arrived at, with the words it was read from, so
        # the methodist can check the choice instead of taking it on trust.
        "specialty_match": specialty_match,
    }


@router.get("/{syllabus_id}/specialty-suggestions")
def specialty_suggestions(syllabus_id: int, lang: str = "ru",
                          db: Session = Depends(get_db)) -> dict:
    """Every specialty in the catalog, scored against this document.

    The upload picks the best one; this is the same ranking, so the methodist
    can see what came second and change the choice at the review step.
    """
    syl = get_syllabus(syllabus_id, db)
    ranked = rank_specialties(db, syl.raw_text)
    return {
        "syllabus_id": syl.id,
        "current_specialty_id": syl.specialty_id,
        "candidates": [c.as_dict(lang) for c in ranked],
    }


@router.post("/{syllabus_id}/confirm")
def confirm(syllabus_id: int, body: SyllabusConfirm, db: Session = Depends(get_db)) -> dict:
    """Save the methodist's corrections to the extraction, then lock it in."""
    syl = get_syllabus(syllabus_id, db)
    if body.title:
        syl.title = body.title
    if body.language:
        syl.language = body.language
    if body.region_id is not None:
        if db.get(Region, body.region_id) is None:
            raise HTTPException(400, "unknown region")
        syl.region_id = body.region_id
    if body.specialty_id is not None:
        if db.get(Specialty, body.specialty_id) is None:
            raise HTTPException(400, "unknown specialty")
        syl.specialty_id = body.specialty_id

    # Confirming is what locks the extraction in and lets the analysis run, so an
    # empty programme is refused here rather than scored at 0 % later.
    if not [m for m in body.modules if (m.title or "").strip()]:
        raise HTTPException(
            422,
            "Программа не может быть подтверждена без разделов: добавьте хотя бы "
            "один раздел с темами.",
        )

    for m in list(syl.modules):
        db.delete(m)
    db.flush()
    for mi, m in enumerate(body.modules):
        module = Module(syllabus_id=syl.id, code=m.code, title=m.title, position=mi,
                        theory_hours=m.theory_hours, practice_hours=m.practice_hours,
                        locked=m.locked)
        db.add(module)
        db.flush()
        # A row the methodist cleared or added and left blank is dropped here,
        # so an empty topic or outcome never reaches the analysis.
        for ti, t in enumerate(x for x in m.topics if (x.title or "").strip()):
            db.add(Topic(module_id=module.id, title=t.title.strip(), hours=t.hours,
                         position=ti, locked=t.locked, skill_key=t.skill_key))
        for oi, o in enumerate(x for x in m.outcomes if (x.text or "").strip()):
            db.add(LearningOutcome(module_id=module.id, text=o.text.strip(), level=o.level,
                                   position=oi, locked=o.locked))
    syl.extraction_confirmed = True
    db.commit()
    db.refresh(syl)
    record_confirmed_version(db, syl, author="methodist")
    return syllabus_dict(syl)


@router.post("/{syllabus_id}/modules/{module_id}/lock")
def lock_module(syllabus_id: int, module_id: int, body: LockIn,
                db: Session = Depends(get_db)) -> dict:
    m = db.get(Module, module_id)
    if m is None or m.syllabus_id != syllabus_id:
        raise HTTPException(404, "module not found")
    m.locked = body.locked
    db.commit()
    return {"module_id": m.id, "locked": m.locked}


@router.post("/{syllabus_id}/topics/{topic_id}/lock")
def lock_topic(syllabus_id: int, topic_id: int, body: LockIn,
               db: Session = Depends(get_db)) -> dict:
    t = db.get(Topic, topic_id)
    if t is None:
        raise HTTPException(404, "topic not found")
    t.locked = body.locked
    db.commit()
    return {"topic_id": t.id, "locked": t.locked,
            "note": "Закреплённые темы не предлагаются к сокращению."}
