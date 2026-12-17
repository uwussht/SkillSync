"""Build the sample syllabus DOCX from the JSON fixture.

Gives the demo a real file to upload, and the export side (P5) a real DOCX whose
formatting must survive a round trip.

    .venv/bin/python scripts/make_sample_docx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "data" / "demo" / "syllabus.sample.json"
OUTPUT = ROOT / "data" / "demo" / "syllabus.sample.docx"


def build() -> Path:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))["syllabus"]
    document = docx.Document()
    # A font that carries Kazakh letters; the export side must keep this.
    style = document.styles["Normal"]
    style.font.name = "DejaVu Sans"
    style.font.size = Pt(11)

    heading = document.add_paragraph("РАБОЧАЯ УЧЕБНАЯ ПРОГРАММА")
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.runs[0].bold = True

    document.add_paragraph(f"Специальность: {payload['specialty']}")
    document.add_paragraph(f"Регион: {payload['region']}")
    document.add_paragraph(f"Учебный год: {payload['year']}")
    total = sum(m["hours_total"] for m in payload["modules"])
    document.add_paragraph(f"Всего часов по программе: {total:g}")
    document.add_paragraph("")

    for module in payload["modules"]:
        title = f"{module['code']} {module['title']}"
        document.add_heading(title, level=1)
        document.add_paragraph(
            f"Всего: {module['hours_total']:g} ч. "
            f"(теория — {module['hours_theory']:g} ч., "
            f"практика — {module['hours_practice']:g} ч.)"
        )

        table = document.add_table(rows=1, cols=2)
        table.style = "Table Grid"
        header = table.rows[0].cells
        header[0].text = "Тема"
        header[1].text = "Часы"
        for topic in module["topics"]:
            row = table.add_row().cells
            row[0].text = topic["title"]
            row[1].text = f"{topic['hours']:g}"

        document.add_paragraph("")
        document.add_paragraph("Результаты обучения:")
        for outcome in module["outcomes"]:
            document.add_paragraph(outcome["text"], style="List Bullet")
        document.add_paragraph("")

    document.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print(f"wrote {path} ({path.stat().st_size} bytes)")
    sys.exit(0)
