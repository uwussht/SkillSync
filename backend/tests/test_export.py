# -*- coding: utf-8 -*-
"""DOCX and PDF export, including Kazakh letters and original formatting."""
import shutil

import pytest
from docx import Document

from app.config import settings
from app.models import ChangeProposal
from app.services.docx_export import (
    build_justification_docx,
    build_syllabus_docx,
    docx_to_pdf,
    export_syllabus_docx,
    update_original_docx,
)

KAZAKH = "ӘҒҚҢӨҰҮҺІ әғқңөұүhі"


def _docx_text(path) -> str:
    doc = Document(str(path))
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            parts += [c.text for c in row.cells]
    return "\n".join(parts)


def test_syllabus_docx_contains_modules_topics_and_hours(seeded, tmp_path):
    path = build_syllabus_docx(seeded, tmp_path / "syllabus.docx", lang="ru")
    assert path.exists() and path.stat().st_size > 5000
    text = _docx_text(path)
    for module in seeded.modules:
        assert module.title in text
        for topic in module.topics:
            assert topic.title in text
        for outcome in module.outcomes:
            assert outcome.text in text
    assert str(seeded.modules[0].theory_hours) in text


def test_kazakh_letters_survive_the_export(seeded, tmp_path, db):
    module = seeded.modules[0]
    original = module.title
    module.title = f"Модуль: {KAZAKH}"
    db.flush()
    path = build_syllabus_docx(seeded, tmp_path / "kk.docx", lang="kk")
    text = _docx_text(path)
    assert KAZAKH in text
    doc = Document(str(path))
    assert doc.styles["Normal"].font.name == settings.docx_font
    module.title = original
    db.flush()


def test_docx_input_keeps_its_original_formatting(seeded, tmp_path, db):
    """A topic added to an uploaded DOCX inherits the paragraph's style."""
    source = tmp_path / "original.docx"
    doc = Document()
    styled = doc.add_paragraph()
    run = styled.add_run("Модуль 3. Программируемые логические контроллеры")
    run.bold = True
    run.font.size = None
    doc.add_paragraph("Тема: Программирование на языке LAD — 28 ч")
    doc.save(source)

    target = tmp_path / "updated.docx"
    update_original_docx(
        source, target, seeded,
        [{"anchor": "Модуль 3", "text": "Тема: Диагностика ПЛК — 24 ч"}],
        lang="ru",
    )
    out = Document(str(target))
    texts = [p.text for p in out.paragraphs]
    assert "Тема: Диагностика ПЛК — 24 ч" in texts
    inserted = next(p for p in out.paragraphs if p.text == "Тема: Диагностика ПЛК — 24 ч")
    assert inserted.runs[0].bold is True          # formatting inherited from the anchor


def test_pdf_input_is_rebuilt_from_template(seeded, tmp_path, db):
    seeded.source_type = "pdf"
    seeded.stored_path = None
    db.flush()
    path = export_syllabus_docx(seeded, tmp_path, lang="ru")
    assert path.exists()
    assert seeded.modules[0].title in _docx_text(path)
    seeded.source_type = "text"
    db.flush()


def test_justification_lists_change_reason_employers_and_quotes(analyzed, tmp_path, db):
    proposals = db.query(ChangeProposal).filter(
        ChangeProposal.syllabus_id == analyzed.id).all()
    assert proposals
    path = build_justification_docx(analyzed, proposals, tmp_path / "just.docx", lang="ru")
    text = _docx_text(path)
    for p in proposals:
        assert p.title in text
        assert p.payload["topic_title"] in text
    ev = proposals[0].evidence
    assert str(ev["unique_employers"]) in text
    assert ev["quotes"][0]["quote"] in text          # exact source quote
    assert str(ev["confidence"]["total"]) in text    # confidence breakdown


@pytest.mark.skipif(shutil.which(settings.soffice_bin) is None,
                    reason="LibreOffice is not installed")
def test_pdf_conversion(seeded, tmp_path):
    docx_path = build_syllabus_docx(seeded, tmp_path / "forpdf.docx", lang="ru")
    pdf = docx_to_pdf(docx_path, tmp_path)
    assert pdf.exists() and pdf.stat().st_size > 1000
    assert pdf.read_bytes()[:5] == b"%PDF-"


@pytest.mark.skipif(shutil.which(settings.soffice_bin) is None,
                    reason="LibreOffice is not installed")
def test_kazakh_letters_survive_pdf_conversion(seeded, tmp_path, db):
    from pypdf import PdfReader

    module = seeded.modules[0]
    original = module.title
    module.title = f"Модуль 1. {KAZAKH} электротехника"
    db.flush()
    docx_path = build_syllabus_docx(seeded, tmp_path / "kk_pdf.docx", lang="kk")
    pdf = docx_to_pdf(docx_path, tmp_path)
    text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf)).pages)
    assert "ӘҒҚҢӨҰҮҺІ" in text
    assert "әғқңөұүhі" in text
    module.title = original
    db.flush()
