# -*- coding: utf-8 -*-
"""Teacher database and recommendations."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Assignment, Module, Teacher
from ..schemas import AssignIn, TeacherIn
from ..serializers import teacher_dict
from ..services.teacher_match import assign, recommend

router = APIRouter(prefix="/api/teachers", tags=["teachers"])


@router.get("")
def list_teachers(db: Session = Depends(get_db)) -> list[dict]:
    return [teacher_dict(t) for t in db.query(Teacher).order_by(Teacher.name).all()]


@router.post("")
def create_teacher(body: TeacherIn, db: Session = Depends(get_db)) -> dict:
    t = Teacher(**body.model_dump(), is_sample=False)
    db.add(t)
    db.commit()
    db.refresh(t)
    return teacher_dict(t)


@router.put("/{teacher_id}")
def update_teacher(teacher_id: int, body: TeacherIn, db: Session = Depends(get_db)) -> dict:
    t = db.get(Teacher, teacher_id)
    if t is None:
        raise HTTPException(404, "teacher not found")
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    return teacher_dict(t)


@router.delete("/{teacher_id}")
def delete_teacher(teacher_id: int, db: Session = Depends(get_db)) -> dict:
    t = db.get(Teacher, teacher_id)
    if t is None:
        raise HTTPException(404, "teacher not found")
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.get("/recommend/{module_id}")
def recommend_for_module(module_id: int, language: str | None = None,
                         limit: int = 3, db: Session = Depends(get_db)) -> dict:
    m = db.get(Module, module_id)
    if m is None:
        raise HTTPException(404, "module not found")
    return recommend(db, m, language=language, limit=limit)


@router.post("/assign/{module_id}")
def assign_teacher(module_id: int, body: AssignIn, db: Session = Depends(get_db)) -> dict:
    m = db.get(Module, module_id)
    if m is None:
        raise HTTPException(404, "module not found")
    t = db.get(Teacher, body.teacher_id)
    if t is None:
        raise HTTPException(404, "teacher not found")
    return assign(db, m, t, body.hours)


@router.delete("/assign/{module_id}/{teacher_id}")
def unassign(module_id: int, teacher_id: int, db: Session = Depends(get_db)) -> dict:
    a = db.query(Assignment).filter(
        Assignment.module_id == module_id, Assignment.teacher_id == teacher_id
    ).one_or_none()
    if a is None:
        raise HTTPException(404, "assignment not found")
    t = db.get(Teacher, teacher_id)
    if t is not None:
        t.assigned_hours = max(0, (t.assigned_hours or 0) - (a.hours or 0))
    db.delete(a)
    db.commit()
    return {"ok": True}
