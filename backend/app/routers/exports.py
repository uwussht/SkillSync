# -*- coding: utf-8 -*-
"""DOCX / PDF downloads: updated syllabus and justification."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import ChangeProposal, Syllabus, SyllabusVersion
from ..services.xlsx_export import XLSX_MIME, export_syllabus_xlsx
from ..services.docx_export import (
    PdfConversionError,
    build_justification_docx,
    docx_to_pdf,
    export_syllabus_docx,
)

router = APIRouter(prefix="/api/syllabi/{syllabus_id}/export", tags=["export"])

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _syllabus(syllabus_id: int, db: Session) -> Syllabus:
    s = db.get(Syllabus, syllabus_id)
    if s is None:
        raise HTTPException(404, "syllabus not found")
    return s


def _latest_version(db: Session, syllabus_id: int) -> SyllabusVersion | None:
    return db.query(SyllabusVersion).filter(
        SyllabusVersion.syllabus_id == syllabus_id
    ).order_by(SyllabusVersion.number.desc()).first()


@router.get("/docx")
def syllabus_docx(syllabus_id: int, lang: str = "ru", db: Session = Depends(get_db)):
    s = _syllabus(syllabus_id, db)
    out_dir = settings.storage_path / "exports"
    path = export_syllabus_docx(s, out_dir, lang=lang,
                                version=_latest_version(db, syllabus_id))
    return FileResponse(path, media_type=DOCX_MIME, filename=path.name)


@router.get("/xlsx")
def syllabus_xlsx(syllabus_id: int, lang: str = "ru", changes: str = "open",
                  db: Session = Depends(get_db)):
    """The same table steps 5 and 6 show, as a spreadsheet.

    `changes` says which suggestions go in as rows beside the programme's own:
    "open" (pending and accepted, the default), "all", or "none" for the
    programme alone. They are never merged into it - each carries its status in
    its own column.
    """
    s = _syllabus(syllabus_id, db)
    wanted = {"open": ("pending", "accepted"),
              "all": ("pending", "accepted", "rejected"),
              "none": ()}.get(changes)
    if wanted is None:
        raise HTTPException(422, "changes must be one of: open, all, none")
    proposals = (
        db.query(ChangeProposal)
        .filter(ChangeProposal.syllabus_id == syllabus_id,
                ChangeProposal.status.in_(wanted))
        .order_by(ChangeProposal.id)
        .all()
        if wanted else []
    )
    path = export_syllabus_xlsx(s, settings.storage_path / "exports",
                                lang=lang, proposals=proposals)
    return FileResponse(path, media_type=XLSX_MIME, filename=path.name)


@router.get("/pdf")
def syllabus_pdf(syllabus_id: int, lang: str = "ru", db: Session = Depends(get_db)):
    s = _syllabus(syllabus_id, db)
    out_dir = settings.storage_path / "exports"
    docx_path = export_syllabus_docx(s, out_dir, lang=lang,
                                     version=_latest_version(db, syllabus_id))
    try:
        pdf = docx_to_pdf(docx_path, out_dir)
    except (PdfConversionError, FileNotFoundError, OSError) as exc:
        raise HTTPException(
            503, f"PDF conversion is unavailable (LibreOffice): {exc}") from exc
    return FileResponse(pdf, media_type="application/pdf", filename=pdf.name)


@router.get("/justification.docx")
def justification_docx(syllabus_id: int, lang: str = "ru",
                       status: str = "accepted", db: Session = Depends(get_db)):
    """Change, reason, employer count and quotes - one document."""
    s = _syllabus(syllabus_id, db)
    q = db.query(ChangeProposal).filter(ChangeProposal.syllabus_id == s.id)
    if status != "all":
        q = q.filter(ChangeProposal.status == status)
    proposals = q.order_by(ChangeProposal.id).all()
    if not proposals:
        raise HTTPException(404, f"no changes with status '{status}'")
    out_dir = settings.storage_path / "exports"
    path = out_dir / f"justification_{s.id}_{status}.docx"
    build_justification_docx(s, proposals, path, lang=lang)
    return FileResponse(path, media_type=DOCX_MIME, filename=path.name)


@router.get("/justification.pdf")
def justification_pdf(syllabus_id: int, lang: str = "ru",
                      status: str = "accepted", db: Session = Depends(get_db)):
    s = _syllabus(syllabus_id, db)
    q = db.query(ChangeProposal).filter(ChangeProposal.syllabus_id == s.id)
    if status != "all":
        q = q.filter(ChangeProposal.status == status)
    proposals = q.order_by(ChangeProposal.id).all()
    if not proposals:
        raise HTTPException(404, f"no changes with status '{status}'")
    out_dir = settings.storage_path / "exports"
    docx_path = out_dir / f"justification_{s.id}_{status}.docx"
    build_justification_docx(s, proposals, docx_path, lang=lang)
    try:
        pdf = docx_to_pdf(docx_path, out_dir)
    except (PdfConversionError, FileNotFoundError, OSError) as exc:
        raise HTTPException(503, f"PDF conversion is unavailable: {exc}") from exc
    return FileResponse(pdf, media_type="application/pdf", filename=pdf.name)
