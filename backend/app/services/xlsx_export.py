# -*- coding: utf-8 -*-
"""The programme as a spreadsheet - the same table steps 5 and 6 show.

Steps 5 and 6 lay the parsed document out in the columns the typical programme
uses, with the suggested additions as rows inside their section. This writes
that same table to a file, so the methodist can hand it to a colleague who works
in Excel, or paste it into the college's own form, without retyping it.

The file is the screen, not a second opinion: the same columns, the same rows,
the same order, and the same two footer lines - what the sections add up to, and
what the document declares about itself, which the parser keeps apart on
purpose.

A suggestion is written with its status in its own column and never silently
merged into the programme: a spreadsheet that mixed "what the programme says"
with "what the AI proposes" would be exactly the document nobody could trust.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..models import ChangeProposal, Syllabus
from .docx_export import HEADINGS, _t

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

COLUMNS = ("№", "name", "total", "theory", "practice", "outcomes", "status")
WIDTHS = (8, 52, 9, 9, 10, 60, 18)

NAMES = {
    "ru": {"name": "Раздел / тема", "total": "Всего", "status": "Статус",
           "totals": "Сумма по разделам", "declared": "Заявлено в документе",
           "mismatch": "не совпадает", "sheet": "Учебный план",
           "pending": "На рассмотрении", "accepted": "Принято",
           "rejected": "Отклонено", "suggested": "Предложение ИИ",
           "outside": "Предложено вне разделов"},
    "kk": {"name": "Бөлім / тақырып", "total": "Барлығы", "status": "Мәртебе",
           "totals": "Бөлімдер бойынша қосынды", "declared": "Құжатта көрсетілген",
           "mismatch": "сәйкес келмейді", "sheet": "Оқу жоспары",
           "pending": "Қаралуда", "accepted": "Қабылданды",
           "rejected": "Қабылданбады", "suggested": "ЖИ ұсынысы",
           "outside": "Бөлімнен тыс ұсынылған"},
    "en": {"name": "Section / topic", "total": "Total", "status": "Status",
           "totals": "Sum of the sections", "declared": "Declared by the document",
           "mismatch": "does not match", "sheet": "Syllabus",
           "pending": "Pending", "accepted": "Accepted",
           "rejected": "Rejected", "suggested": "AI suggestion",
           "outside": "Suggested outside any section"},
}

THIN = Side(style="thin", color="D5DCD2")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor="E3E8E1")
MODULE_FILL = PatternFill("solid", fgColor="DFE9DC")
OUTCOME_FILL = PatternFill("solid", fgColor="F5F7F2")
STATUS_FILL = {
    "pending": PatternFill("solid", fgColor="FAEFD5"),
    "accepted": PatternFill("solid", fgColor="DFE9DC"),
    "rejected": PatternFill("solid", fgColor="F7E5E3"),
}
SIGN = {"pending": "~", "accepted": "+", "rejected": "−"}


def _words(lang: str) -> dict:
    return NAMES.get(lang, NAMES["ru"])


def _write(ws, row: int, values: list, *, bold=False, fill=None, wrap=True) -> int:
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col, value=value)
        cell.border = BORDER
        cell.font = Font(bold=bold)
        cell.alignment = Alignment(
            wrap_text=wrap, vertical="top",
            horizontal="right" if col in (1, 3, 4, 5) else "left",
        )
        if fill is not None:
            cell.fill = fill
    return row + 1


def build_syllabus_xlsx(
    syllabus: Syllabus,
    path: Path,
    *,
    lang: str = "ru",
    proposals: list[ChangeProposal] | None = None,
) -> Path:
    """Write the table. `proposals` are written as rows inside their section."""
    tr = _t(lang)
    w = _words(lang)
    proposals = list(proposals or [])
    by_module: dict[int | None, list[ChangeProposal]] = {}
    for p in proposals:
        by_module.setdefault(p.module_id, []).append(p)

    wb = Workbook()
    ws = wb.active
    ws.title = w["sheet"][:31]

    ws.cell(row=1, column=1, value=syllabus.title).font = Font(bold=True, size=14)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(COLUMNS))
    bits = []
    if syllabus.specialty:
        bits.append(getattr(syllabus.specialty, f"name_{lang}", syllabus.specialty.name_en))
    if syllabus.region:
        bits.append(getattr(syllabus.region, f"name_{lang}", syllabus.region.name_en))
    if syllabus.source_filename:
        bits.append(syllabus.source_filename)
    bits.append(f'{tr["date"]}: {dt.date.today():%Y-%m-%d}')
    ws.cell(row=2, column=1, value=" · ".join(bits)).font = Font(italic=True)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(COLUMNS))

    row = _write(ws, 4, ["№", w["name"], w["total"], tr["theory"].capitalize(),
                         tr["practice"].capitalize(), tr["outcomes"], w["status"]],
                 bold=True, fill=HEADER_FILL)
    header_row = 4

    for mi, module in enumerate(syllabus.modules, start=1):
        row = _write(ws, row, [
            module.code or mi,
            module.title,
            module.total_hours,
            module.theory_hours,
            module.practice_hours,
            "\n".join(f"• {o.text}" + (f" ({o.level})" if o.level else "")
                      for o in module.outcomes),
            "",
        ], bold=True, fill=MODULE_FILL)

        for ti, topic in enumerate(module.topics, start=1):
            row = _write(ws, row, [f"{mi}.{ti}", topic.title, topic.hours or 0,
                                   "", "", "", ""])

        for p in by_module.get(module.id, []):
            row = _write(ws, row, _proposal_values(p, w), fill=STATUS_FILL.get(p.status))

    orphans = [p for p in proposals
               if p.module_id is None
               or not any(m.id == p.module_id for m in syllabus.modules)]
    if orphans:
        row = _write(ws, row, ["+", w["outside"], "", "", "", "", ""],
                     bold=True, fill=OUTCOME_FILL)
        for p in orphans:
            row = _write(ws, row, _proposal_values(p, w), fill=STATUS_FILL.get(p.status))

    theory = sum(m.theory_hours or 0 for m in syllabus.modules)
    practice = sum(m.practice_hours or 0 for m in syllabus.modules)
    row = _write(ws, row, ["", w["totals"], theory + practice, theory, practice, "", ""],
                 bold=True, fill=HEADER_FILL)
    if (syllabus.declared_total_hours or 0) > 0:
        note = w["declared"]
        if syllabus.hours_match_declared is False:
            note = f'{note} — ⚠ {w["mismatch"]}'
        row = _write(ws, row, ["", note, syllabus.declared_total_hours,
                               syllabus.declared_theory_hours,
                               syllabus.declared_practice_hours, "", ""])

    for col, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _proposal_values(p: ChangeProposal, w: dict) -> list:
    payload = p.payload or {}
    return [
        SIGN.get(p.status, "+"),
        f'{w["suggested"]}: {payload.get("topic_title") or p.title}',
        payload.get("hours") or 0,
        payload.get("theory_hours") or 0,
        payload.get("practice_hours") or 0,
        payload.get("learning_outcome") or "",
        w.get(p.status, p.status),
    ]


def export_syllabus_xlsx(syllabus: Syllabus, out_dir: Path, *, lang: str = "ru",
                         proposals: list[ChangeProposal] | None = None) -> Path:
    name = f"syllabus_{syllabus.id}_{lang}.xlsx"
    return build_syllabus_xlsx(syllabus, out_dir / name, lang=lang, proposals=proposals)
