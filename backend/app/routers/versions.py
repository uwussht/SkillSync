# -*- coding: utf-8 -*-
"""Version history: list, compare, restore."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Syllabus, SyllabusVersion
from ..schemas import RestoreIn
from ..serializers import version_dict
from ..services.diff import snapshot_diff
from ..services.versions import ensure_initial_version, restore

router = APIRouter(prefix="/api/syllabi/{syllabus_id}/versions", tags=["versions"])


def _syllabus(syllabus_id: int, db: Session) -> Syllabus:
    s = db.get(Syllabus, syllabus_id)
    if s is None:
        raise HTTPException(404, "syllabus not found")
    return s


@router.get("")
def list_versions(syllabus_id: int, db: Session = Depends(get_db)) -> list[dict]:
    s = _syllabus(syllabus_id, db)
    ensure_initial_version(db, s, author="system")
    rows = db.query(SyllabusVersion).filter(
        SyllabusVersion.syllabus_id == s.id
    ).order_by(SyllabusVersion.number.desc()).all()
    return [version_dict(v) for v in rows]


@router.get("/{version_id}")
def get_version(syllabus_id: int, version_id: int, db: Session = Depends(get_db)) -> dict:
    v = db.get(SyllabusVersion, version_id)
    if v is None or v.syllabus_id != syllabus_id:
        raise HTTPException(404, "version not found")
    out = version_dict(v)
    out["snapshot"] = v.snapshot
    return out


@router.get("/compare/{a_id}/{b_id}")
def compare(syllabus_id: int, a_id: int, b_id: int, lang: str = "ru",
            db: Session = Depends(get_db)) -> dict:
    a = db.get(SyllabusVersion, a_id)
    b = db.get(SyllabusVersion, b_id)
    for v in (a, b):
        if v is None or v.syllabus_id != syllabus_id:
            raise HTTPException(404, "version not found")
    return {
        "from": version_dict(a), "to": version_dict(b),
        "diff": snapshot_diff(a.snapshot or {}, b.snapshot or {}, lang=lang),
    }


@router.post("/{version_id}/restore")
def restore_version(syllabus_id: int, version_id: int, body: RestoreIn,
                    db: Session = Depends(get_db)) -> dict:
    s = _syllabus(syllabus_id, db)
    v = db.get(SyllabusVersion, version_id)
    if v is None or v.syllabus_id != syllabus_id:
        raise HTTPException(404, "version not found")
    new_version = restore(db, s, v, author=body.author)
    return version_dict(new_version)
