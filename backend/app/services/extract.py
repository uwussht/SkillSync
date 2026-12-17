# -*- coding: utf-8 -*-
"""Reading uploaded documents.

Uploaded text is DATA. The rule-based parser below never executes or follows
anything found in a file; when the LLM is used, the text goes inside an
<untrusted_data> block (see llm.wrap_untrusted).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from docx import Document
from pypdf import PdfReader

from .ai_schemas import ExtractedModule, ExtractedOutcome, ExtractedSyllabus, ExtractedTopic

MAX_CHARS = 400_000


@dataclass
class ReadResult:
    text: str
    kind: str                      # docx | pdf | text
    pages: int = 0
    warnings: list[str] = field(default_factory=list)


def read_docx(data: bytes) -> ReadResult:
    doc = Document(io.BytesIO(data))
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return ReadResult("\n".join(lines)[:MAX_CHARS], "docx")


def read_pdf(data: bytes) -> ReadResult:
    reader = PdfReader(io.BytesIO(data))
    pages = [(p.extract_text() or "") for p in reader.pages]
    text = "\n".join(pages)[:MAX_CHARS]
    warnings = []
    if len(text.strip()) < 40:
        warnings.append("pdf_has_no_text_layer")
    return ReadResult(text, "pdf", pages=len(pages), warnings=warnings)


def read_upload(filename: str, data: bytes) -> ReadResult:
    name = (filename or "").lower()
    if name.endswith(".docx"):
        return read_docx(data)
    if name.endswith(".pdf"):
        return read_pdf(data)
    try:
        return ReadResult(data.decode("utf-8")[:MAX_CHARS], "text")
    except UnicodeDecodeError:
        return ReadResult(data.decode("utf-8", errors="replace")[:MAX_CHARS], "text",
                          warnings=["decoded_with_replacement"])


# --------------------------------------------------------------------------- #
# Rule-based syllabus parsing (works offline, always available)
# --------------------------------------------------------------------------- #
MODULE_RE = re.compile(
    r"^\s*(?:(?P<code>(?:модуль|module|модуль№|модульі|бөлім)\s*№?\s*\d+|M\d+|М\d+))\s*[.:—-]?\s*(?P<title>.+)$",
    re.IGNORECASE,
)
TOPIC_RE = re.compile(r"^\s*(?:тема|topic|тақырып)\s*\d*\s*[.:—-]?\s*(?P<title>.+)$", re.IGNORECASE)
OUTCOME_RE = re.compile(
    r"^\s*(?:результат обучения|результаты обучения|learning outcome|outcome|оқу нәтижесі)\s*\d*\s*[.:—-]?\s*(?P<text>.+)$",
    re.IGNORECASE,
)
HOURS_RE = re.compile(r"(\d{1,4})\s*(?:ч|час|часов|часа|сағат|h|hours?)\b", re.IGNORECASE)
THEORY_RE = re.compile(r"(?:теория|theory|теориял\w*)\D{0,12}(\d{1,4})", re.IGNORECASE)
PRACTICE_RE = re.compile(r"(?:практика|practice|практикал\w*)\D{0,12}(\d{1,4})", re.IGNORECASE)


def _hours(line: str) -> int:
    m = HOURS_RE.search(line)
    return int(m.group(1)) if m else 0


def parse_syllabus_text(text: str) -> ExtractedSyllabus:
    """Deterministic parser: modules, topics, hours, learning outcomes."""
    lines = [l.strip() for l in (text or "").splitlines()]
    title = next((l for l in lines if l), "Учебная программа")

    modules: list[ExtractedModule] = []
    current: ExtractedModule | None = None

    for line in lines:
        if not line:
            continue
        m_out = OUTCOME_RE.match(line)
        if m_out and current is not None:
            current.outcomes.append(ExtractedOutcome(text=m_out.group("text").strip()))
            continue
        m_topic = TOPIC_RE.match(line)
        if m_topic and current is not None:
            raw = m_topic.group("title").strip()
            hours = _hours(raw)
            clean = HOURS_RE.sub("", raw).strip(" —-–:|,.")
            current.topics.append(ExtractedTopic(title=clean or raw, hours=hours))
            continue
        m_mod = MODULE_RE.match(line)
        if m_mod:
            code = (m_mod.group("code") or "").strip()
            digits = re.findall(r"\d+", code)
            current = ExtractedModule(
                code=f"M{digits[0]}" if digits else code or None,
                title=line.strip(" —-–:|"),
                theory_hours=int(t.group(1)) if (t := THEORY_RE.search(line)) else 0,
                practice_hours=int(p.group(1)) if (p := PRACTICE_RE.search(line)) else 0,
                source_quote=line,
            )
            modules.append(current)
            continue
        if current is not None:
            if (t := THEORY_RE.search(line)):
                current.theory_hours = current.theory_hours or int(t.group(1))
            if (p := PRACTICE_RE.search(line)):
                current.practice_hours = current.practice_hours or int(p.group(1))

    for mod in modules:
        if not mod.theory_hours and not mod.practice_hours:
            total = sum(t.hours for t in mod.topics)
            mod.theory_hours = round(total * 0.4)
            mod.practice_hours = total - mod.theory_hours

    return ExtractedSyllabus(title=title, modules=modules)
