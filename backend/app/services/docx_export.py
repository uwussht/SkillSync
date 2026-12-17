# -*- coding: utf-8 -*-
"""DOCX and PDF export.

* DOCX input  -> the original file is edited, so formatting is preserved.
* PDF / text  -> the document is rebuilt from a clean template.
* PDF output  -> produced by LibreOffice from the DOCX.
A font containing Kazakh letters (ә ғ қ ң ө ұ ү һ і) is applied to every run.
"""
from __future__ import annotations

import copy
import datetime as dt
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

from ..config import settings
from ..models import ChangeProposal, Syllabus, SyllabusVersion

HEADINGS = {
    "ru": {
        "modules": "Модули", "topics": "Темы", "outcomes": "Результаты обучения",
        "hours": "часов", "theory": "теория", "practice": "практика",
        "justification": "Обоснование изменений учебной программы",
        "change": "Изменение", "reason": "Обоснование",
        "employers": "Работодателей, требующих навык",
        "quotes": "Цитаты из источников", "confidence": "Оценка достоверности",
        "approved": "Утверждено", "version": "Версия", "author": "Автор",
        "date": "Дата", "new": "НОВОЕ",
    },
    "kk": {
        "modules": "Модульдер", "topics": "Тақырыптар", "outcomes": "Оқу нәтижелері",
        "hours": "сағат", "theory": "теория", "practice": "практика",
        "justification": "Оқу бағдарламасына өзгерістердің негіздемесі",
        "change": "Өзгеріс", "reason": "Негіздеме",
        "employers": "Дағдыны талап ететін жұмыс берушілер",
        "quotes": "Дереккөздерден дәйексөздер", "confidence": "Сенімділік бағасы",
        "approved": "Бекітілді", "version": "Нұсқа", "author": "Автор",
        "date": "Күні", "new": "ЖАҢА",
    },
    "en": {
        "modules": "Modules", "topics": "Topics", "outcomes": "Learning outcomes",
        "hours": "hours", "theory": "theory", "practice": "practice",
        "justification": "Justification of syllabus changes",
        "change": "Change", "reason": "Reason",
        "employers": "Employers requiring the skill",
        "quotes": "Source quotes", "confidence": "Confidence score",
        "approved": "Approved", "version": "Version", "author": "Author",
        "date": "Date", "new": "NEW",
    },
}


def _t(lang: str) -> dict:
    return HEADINGS.get(lang, HEADINGS["ru"])


def apply_font(doc: Document, font_name: str | None = None) -> None:
    """Force a Unicode font with Kazakh glyphs on styles and existing runs."""
    name = font_name or settings.docx_font
    for style_name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
        try:
            style = doc.styles[style_name]
        except KeyError:
            continue
        style.font.name = name
        rpr = style.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = rpr.makeelement(qn("w:rFonts"), {})
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), name)
    for p in doc.paragraphs:
        for r in p.runs:
            r.font.name = name
            r._element.rPr.rFonts.set(qn("w:eastAsia"), name) if r._element.rPr is not None else None


# --------------------------------------------------------------------------- #
# Build from template (PDF / text input)
# --------------------------------------------------------------------------- #
def build_syllabus_docx(
    syllabus: Syllabus,
    path: Path,
    *,
    lang: str = "ru",
    version: SyllabusVersion | None = None,
    highlight_new: set[int] | None = None,
) -> Path:
    tr = _t(lang)
    doc = Document()
    apply_font(doc)

    title = doc.add_heading(syllabus.title, level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    meta = doc.add_paragraph()
    bits = []
    if syllabus.specialty:
        bits.append(getattr(syllabus.specialty, f"name_{lang}", syllabus.specialty.name_en))
    if syllabus.region:
        bits.append(getattr(syllabus.region, f"name_{lang}", syllabus.region.name_en))
    if version:
        bits.append(f'{tr["version"]} {version.number}')
    bits.append(f'{tr["date"]}: {dt.date.today():%Y-%m-%d}')
    meta.add_run(" · ".join(bits)).italic = True

    total_theory = sum(m.theory_hours or 0 for m in syllabus.modules)
    total_practice = sum(m.practice_hours or 0 for m in syllabus.modules)
    doc.add_paragraph(
        f'{tr["hours"].capitalize()}: {total_theory + total_practice} '
        f'({tr["theory"]} {total_theory}, {tr["practice"]} {total_practice})'
    )

    for module in syllabus.modules:
        doc.add_heading(f'{module.code or ""} {module.title}'.strip(), level=1)
        doc.add_paragraph(
            f'{tr["theory"]}: {module.theory_hours} {tr["hours"]} · '
            f'{tr["practice"]}: {module.practice_hours} {tr["hours"]}'
        )
        if module.topics:
            doc.add_heading(tr["topics"], level=2)
            table = doc.add_table(rows=1, cols=2)
            table.style = "Table Grid"
            hdr = table.rows[0].cells
            hdr[0].text = tr["topics"]
            hdr[1].text = tr["hours"]
            for t in module.topics:
                cells = table.add_row().cells
                mark = f' [{tr["new"]}]' if highlight_new and t.id in highlight_new else ""
                cells[0].text = f"{t.title}{mark}"
                cells[1].text = str(t.hours or 0)
        if module.outcomes:
            doc.add_heading(tr["outcomes"], level=2)
            for o in module.outcomes:
                p = doc.add_paragraph(style="List Bullet")
                p.add_run(o.text)
                if o.level:
                    p.add_run(f" ({o.level})").italic = True

    apply_font(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# --------------------------------------------------------------------------- #
# Edit the original DOCX (DOCX input - formatting preserved)
# --------------------------------------------------------------------------- #
def _clone_paragraph_after(paragraph, text: str):
    """Copy a paragraph's formatting and insert new text right after it."""
    new_p = copy.deepcopy(paragraph._p)
    paragraph._p.addnext(new_p)
    from docx.text.paragraph import Paragraph

    para = Paragraph(new_p, paragraph._parent)
    for run in list(para.runs)[1:]:
        run._element.getparent().remove(run._element)
    if para.runs:
        para.runs[0].text = text
    else:
        para.add_run(text)
    return para


def update_original_docx(
    source: Path,
    target: Path,
    syllabus: Syllabus,
    additions: list[dict],
    *,
    lang: str = "ru",
) -> Path:
    """Insert approved additions into the uploaded DOCX, keeping its formatting."""
    tr = _t(lang)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    doc = Document(str(target))

    from .text import normalize

    for add in additions:
        anchor_text = normalize(add.get("anchor") or "")
        anchor = None
        if anchor_text:
            for p in doc.paragraphs:
                if anchor_text and anchor_text in normalize(p.text):
                    anchor = p
        if anchor is None:
            anchor = doc.paragraphs[-1] if doc.paragraphs else doc.add_paragraph()
        line = add.get("text", "")
        _clone_paragraph_after(anchor, line)

    apply_font(doc)
    doc.save(target)
    return target


def export_syllabus_docx(
    db_syllabus: Syllabus,
    out_dir: Path,
    *,
    lang: str = "ru",
    version: SyllabusVersion | None = None,
) -> Path:
    """DOCX input keeps its formatting; anything else is rebuilt from template."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = out_dir / f"syllabus_{db_syllabus.id}_v{version.number if version else 0}_{stamp}.docx"

    if (db_syllabus.source_type == "docx" and db_syllabus.stored_path
            and Path(db_syllabus.stored_path).exists()):
        additions = []
        for m in db_syllabus.modules:
            for t in m.topics:
                if t.skill_key and t.position >= len(m.topics) - 3:
                    additions.append({
                        "anchor": m.title,
                        "text": f'{t.title} — {t.hours} {_t(lang)["hours"]}',
                    })
        return update_original_docx(Path(db_syllabus.stored_path), target,
                                    db_syllabus, additions, lang=lang)
    return build_syllabus_docx(db_syllabus, target, lang=lang, version=version)


# --------------------------------------------------------------------------- #
# Justification document
# --------------------------------------------------------------------------- #
def build_justification_docx(
    syllabus: Syllabus,
    proposals: list[ChangeProposal],
    path: Path,
    *,
    lang: str = "ru",
    author: str = "methodist",
) -> Path:
    tr = _t(lang)
    doc = Document()
    apply_font(doc)
    doc.add_heading(tr["justification"], level=0)
    doc.add_paragraph(f'{syllabus.title}')
    doc.add_paragraph(f'{tr["author"]}: {author} · {tr["date"]}: {dt.date.today():%Y-%m-%d}')

    for i, p in enumerate(proposals, start=1):
        doc.add_heading(f'{i}. {p.title}', level=1)
        ev = p.evidence or {}
        conf = ev.get("confidence", {})
        doc.add_paragraph(f'{tr["change"]}: {p.payload.get("topic_title", "")} '
                          f'({p.payload.get("hours", 0)} {tr["hours"]}, {p.level})')
        doc.add_paragraph(f'{tr["reason"]}: {p.rationale}')
        doc.add_paragraph(f'{tr["employers"]}: {ev.get("unique_employers", 0)}')
        if ev.get("employer_names"):
            doc.add_paragraph(", ".join(ev["employer_names"]))
        doc.add_paragraph(
            f'{tr["confidence"]}: {conf.get("total", 0)} / 100 ({conf.get("label", "")}) — '
            f'работодатели {conf.get("employers_points", 0)}, '
            f'актуальность {conf.get("recency_points", 0)}, '
            f'наставники {conf.get("mentor_points", 0)}, '
            f'прямые упоминания {conf.get("evidence_points", 0)}'
        )
        quotes = (ev.get("quotes", []) + ev.get("mentor_quotes", [])
                  + ev.get("test_quotes", []))
        if quotes:
            doc.add_heading(tr["quotes"], level=2)
            for q in quotes[:12]:
                para = doc.add_paragraph(style="List Bullet")
                para.add_run(f'«{q["quote"]}»').italic = True
                src = q.get("employer") or q.get("mentor") or q.get("company") or ""
                extra = q.get("source_url") or q.get("date") or q.get("date_posted") or ""
                para.add_run(f' — {src} {extra}'.rstrip())
        if p.payload.get("learning_outcome"):
            doc.add_paragraph(f'{tr["outcomes"]}: {p.payload["learning_outcome"]}')

    apply_font(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
class PdfConversionError(RuntimeError):
    pass


def docx_to_pdf(docx_path: Path, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or docx_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        cmd = [
            settings.soffice_bin, "--headless", "--norestore",
            f"-env:UserInstallation=file://{profile}",
            "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    pdf_path = out_dir / (docx_path.stem + ".pdf")
    if not pdf_path.exists():
        raise PdfConversionError(
            f"LibreOffice did not produce a PDF: {proc.stdout} {proc.stderr}"
        )
    return pdf_path
