# -*- coding: utf-8 -*-
"""Employer tests: upload, analysis, readiness, practice test."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import EmployerTest, PracticeResult, PracticeTest, Syllabus, TestTask
from ..schemas import PracticeResultIn, TaskStatusIn, TestUploadIn
from ..serializers import skill_dict, task_dict, test_dict
from ..services.employer_tests import (
    analyze_test,
    generate_practice_test,
    propose_changes_for_test,
    readiness_report,
    record_practice_results,
    split_tasks,
)
from ..services.extract import read_upload
from ..services.quotes import verify_quote
from ..services.scoring import test_readiness

router = APIRouter(prefix="/api/employer-tests", tags=["employer tests"])

PERMISSION_ERROR = (
    "Only upload tests the company has allowed the college to use. "
    "Confirm the permission to continue."
)


def _get_test(test_id: int, db: Session) -> EmployerTest:
    t = db.get(EmployerTest, test_id)
    if t is None:
        raise HTTPException(404, "employer test not found")
    return t


def _store(db: Session, *, company: str, position: str | None, date: dt.date | None,
           passing_score: float | None, permission_note: str | None,
           raw_text: str, language: str, source_type: str,
           filename: str | None) -> EmployerTest:
    test = EmployerTest(
        company=company, position=position, date=date, passing_score=passing_score,
        permission_confirmed=True, permission_note=permission_note,
        source_type=source_type, source_filename=filename,
        raw_text=raw_text, language=language, is_sample=False,
    )
    db.add(test)
    db.flush()
    for item in split_tasks(raw_text):
        quote = item["text"]
        db.add(TestTask(
            test_id=test.id, number=item["number"], text=item["text"],
            points=item["points"], quote=quote if verify_quote(quote, raw_text) else None,
            quote_verified=verify_quote(quote, raw_text), status="not_covered",
        ))
    db.commit()
    db.refresh(test)
    return test


@router.get("")
def list_tests(lang: str = "ru", db: Session = Depends(get_db)) -> list[dict]:
    out = []
    for t in db.query(EmployerTest).order_by(EmployerTest.id.desc()).all():
        d = test_dict(t, lang)
        d["readiness"] = test_readiness(t.tasks).as_dict()
        out.append(d)
    return out


@router.get("/{test_id}")
def get_test(test_id: int, lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    t = _get_test(test_id, db)
    d = test_dict(t, lang)
    d["readiness"] = test_readiness(t.tasks).as_dict()
    d["disclaimer_key"] = "tests.readiness_disclaimer"
    return d


@router.post("/upload")
def upload_text(body: TestUploadIn, db: Session = Depends(get_db)) -> dict:
    if not body.permission_confirmed:
        raise HTTPException(400, PERMISSION_ERROR)
    test = _store(db, company=body.company, position=body.position, date=body.date,
                  passing_score=body.passing_score, permission_note=body.permission_note,
                  raw_text=body.content, language=body.language,
                  source_type="text", filename=None)
    return test_dict(test, body.language)


@router.post("/upload/file")
async def upload_file(
    file: UploadFile = File(...),
    company: str = Form(...),
    position: str | None = Form(None),
    date: str | None = Form(None),
    passing_score: float | None = Form(None),
    permission_confirmed: bool = Form(False),
    permission_note: str | None = Form(None),
    language: str = Form("ru"),
    db: Session = Depends(get_db),
) -> dict:
    """DOCX, PDF or text. The methodist confirms the company's permission here."""
    if not permission_confirmed:
        raise HTTPException(400, PERMISSION_ERROR)
    data = await file.read()
    result = read_upload(file.filename or "", data)
    if "pdf_has_no_text_layer" in result.warnings:
        raise HTTPException(422, "This PDF has no text layer. Upload DOCX or text-based PDF.")
    parsed_date = None
    if date:
        try:
            parsed_date = dt.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(400, "date must be YYYY-MM-DD") from None
    test = _store(db, company=company, position=position, date=parsed_date,
                  passing_score=passing_score, permission_note=permission_note,
                  raw_text=result.text, language=language,
                  source_type=result.kind, filename=file.filename)
    return test_dict(test, language)


@router.post("/{test_id}/analyze")
def analyze(test_id: int, syllabus_id: int | None = None, lang: str = "ru",
            db: Session = Depends(get_db)) -> dict:
    test = _get_test(test_id, db)
    syllabus = db.get(Syllabus, syllabus_id) if syllabus_id else db.query(Syllabus).first()
    return analyze_test(db, test, syllabus, language=lang)


@router.post("/{test_id}/tasks/{task_id}/status")
def set_task_status(test_id: int, task_id: int, body: TaskStatusIn,
                    lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    task = db.get(TestTask, task_id)
    if task is None or task.test_id != test_id:
        raise HTTPException(404, "task not found")
    task.status = body.status
    task.status_overridden = True
    if body.explanation:
        task.explanation = body.explanation
    db.commit()
    test = _get_test(test_id, db)
    return {"task": task_dict(task, lang),
            "readiness": test_readiness(test.tasks).as_dict()}


@router.get("/{test_id}/readiness")
def readiness(test_id: int, syllabus_id: int | None = None,
              db: Session = Depends(get_db)) -> dict:
    test = _get_test(test_id, db)
    syllabus = db.get(Syllabus, syllabus_id) if syllabus_id else db.query(Syllabus).first()
    return readiness_report(db, test, syllabus)


@router.post("/{test_id}/propose-changes")
def propose(test_id: int, syllabus_id: int | None = None, lang: str = "ru",
            db: Session = Depends(get_db)) -> dict:
    test = _get_test(test_id, db)
    syllabus = db.get(Syllabus, syllabus_id) if syllabus_id else db.query(Syllabus).first()
    if syllabus is None:
        raise HTTPException(400, "no syllabus to propose changes for")
    return propose_changes_for_test(db, test, syllabus, language=lang)


@router.post("/{test_id}/practice-test")
def make_practice_test(test_id: int, lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    test = _get_test(test_id, db)
    pt = generate_practice_test(db, test, language=lang)
    return {
        "id": pt.id, "title": pt.title, "language": pt.language,
        "source_test_id": pt.source_test_id,
        "tasks": [{"number": t.number, "text": t.text, "level": t.level,
                   "points": t.points, "rubric": t.rubric,
                   "skill": skill_dict(t.skill, lang)} for t in pt.tasks],
        "note": "Задания сгенерированы заново; задания компании не копируются.",
    }


@router.get("/practice-tests/all")
def list_practice_tests(lang: str = "ru", db: Session = Depends(get_db)) -> list[dict]:
    return [
        {"id": p.id, "title": p.title, "source_test_id": p.source_test_id,
         "tasks": len(p.tasks), "created_at": p.created_at.isoformat()}
        for p in db.query(PracticeTest).order_by(PracticeTest.id.desc()).all()
    ]


@router.post("/practice-results")
def add_practice_results(body: PracticeResultIn, db: Session = Depends(get_db)) -> dict:
    return record_practice_results(db, body.practice_test_id, body.results)


@router.get("/practice-results/all")
def get_practice_results(lang: str = "ru", db: Session = Depends(get_db)) -> dict:
    rows = db.query(PracticeResult).order_by(PracticeResult.id.desc()).all()
    return {
        "items": [{"id": r.id, "skill": skill_dict(r.skill, lang),
                   "raw_skill": r.raw_skill, "average_score": r.average_score,
                   "students_count": r.students_count,
                   "recorded_at": r.recorded_at.isoformat()} for r in rows],
        "note": "Показывается отдельно от готовности к тесту; это не прогноз "
                "результатов студентов.",
    }
