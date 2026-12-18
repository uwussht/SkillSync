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
# A real typical programme (ТУП) numbers its sections "Раздел 1.", not "Модуль 1",
# and its topic rows carry the table's row number first: "7 Тема 2. ...".
# "Часть N" is deliberately NOT a section word: the explanatory note of a ТУП
# lists the same sections as "Часть 1: ...", which would double every module.
MODULE_RE = re.compile(
    r"^\s*(?P<code>(?:модуль|module|модуль№|модульі|бөлім|раздел|тарау)\s*№?\s*\d+"
    r"|M\d+|М\d+)\s*[.:—-]?\s*(?P<title>.+)$",
    re.IGNORECASE,
)
TOPIC_RE = re.compile(
    r"^\s*(?:\d{1,3}\s*[.)]?\s+)?(?:тема|topic|тақырып)\s*№?\s*\d*\s*[.:—-]?\s*"
    r"(?P<title>.+)$",
    re.IGNORECASE,
)
OUTCOME_RE = re.compile(
    r"^\s*(?:результат обучения|результаты обучения|learning outcome|outcome|оқу нәтижесі)\s*\d*\s*[.:—-]?\s*(?P<text>.+)$",
    re.IGNORECASE,
)
HOURS_RE = re.compile(r"(\d{1,4})\s*(?:ч|час|часов|часа|сағат|h|hours?)\b", re.IGNORECASE)
THEORY_RE = re.compile(r"(?:теория|theory|теориял\w*)\D{0,12}(\d{1,4})", re.IGNORECASE)
PRACTICE_RE = re.compile(r"(?:практика|practice|практикал\w*)\D{0,12}(\d{1,4})", re.IGNORECASE)

# The total the document itself declares: "Всего по дисциплине  90 60 30".
TOTAL_HOURS_RE = re.compile(
    r"^\s*(?:всего|итого|барлығы|жиыны|total)\b(?P<rest>.*)$", re.IGNORECASE
)
# A line that is nothing but a page number: a PDF footer, never syllabus data.
PAGE_NUMBER_RE = re.compile(r"^\d{1,4}$")
# A wrapped table cell continues on the next line, and that line starts lowercase.
CONTINUATION_RE = re.compile(r"^[a-zа-яёәғқңөұүһі]")
# ...or the line before it breaks off mid-phrase, on a preposition or conjunction,
# so the tail may start with a capital: "цифровизации в" + "Казахстане. Портал ...".
DANGLING_RE = re.compile(
    r"\b(?:в|во|на|с|со|и|или|а|но|по|для|из|от|к|ко|у|о|об|обо|при|до|за|под|над|"
    r"между|через|про|без|перед)\s*$",
    re.IGNORECASE,
)
# The document's own name for itself, followed by the subject on a later line.
PROGRAM_TITLE_RE = re.compile(
    r"^\s*(?:типовая|рабочая|модульная)?\s*(?:учебная\s+программа|оқу\s+бағдарламасы"
    r"|syllabus|curriculum)\b",
    re.IGNORECASE,
)
# Lines between that name and the subject which are not the subject itself.
TITLE_NOISE_RE = re.compile(
    r"^[(\[]|^(?:на базе|по дисциплине|для |специальность|мамандық)", re.IGNORECASE
)


# The "Результаты обучения" column of a ТУП's assessment table, and the numbered
# items inside one of its cells ("1)Описать ... 2)Использовать ...").
OUTCOME_COLUMN_RE = re.compile(
    r"результат\w*\s+обучения|оқу\s+нәтижелер[іи]|learning\s+outcomes", re.IGNORECASE
)
OUTCOME_ITEM_RE = re.compile(r"\s*\d{1,2}\s*[)\.]\s*")
SECTION_PREFIX_RE = re.compile(
    r"^\s*(?:модуль|module|бөлім|раздел|тарау)\s*№?\s*\d+\s*[.:—-]?\s*", re.IGNORECASE
)


def _hours(line: str) -> int:
    m = HOURS_RE.search(line)
    return int(m.group(1)) if m else 0


def _is_structural(line: str) -> bool:
    """Does this line open a section, a topic or a learning outcome?"""
    return bool(MODULE_RE.match(line) or TOPIC_RE.match(line) or OUTCOME_RE.match(line))


def _join_wrapped(lines: list[str]) -> list[str]:
    """Put a table cell that the PDF broke across lines back together.

    A PDF has no cells: "7 Тема 2. Создание однотабличной и многотабличной базы"
    and "данных" arrive as two lines. A continuation starts with a lowercase
    letter, so it is joined back onto the structural line it belongs to; prose
    is left alone. Page-number footers are dropped: they are not syllabus data,
    and left in they would be read as hours.
    """
    out: list[str] = []
    last_index: int | None = None          # the last line that carried content
    for raw in lines:
        line = (raw or "").strip()
        if not line:
            out.append("")
            continue
        if PAGE_NUMBER_RE.match(line):
            continue
        if last_index is not None and not _is_structural(line):
            previous = out[last_index]
            if _is_structural(previous) and (
                CONTINUATION_RE.match(line) or DANGLING_RE.search(previous)
            ):
                out[last_index] = f"{previous} {line}"
                continue
        out.append(line)
        last_index = len(out) - 1
    return out


def _declared_hours(lines: list[str]) -> tuple[int, int, int]:
    """The totals the document states for itself: (total, theory, practice)."""
    for line in lines:
        m = TOTAL_HOURS_RE.match(line)
        if not m:
            continue
        numbers = [int(n) for n in re.findall(r"\d{1,4}", m.group("rest"))]
        if not numbers:
            continue
        if len(numbers) >= 3:
            return numbers[0], numbers[1], numbers[2]
        return numbers[0], 0, 0
    return 0, 0, 0


def _document_title(lines: list[str]) -> str:
    """The subject the programme is for, not the ministry that issued it.

    A ТУП opens with the issuing body; the subject ("ИНФОРМАТИКА") follows the
    line that names the document. Without that marker the first line is still
    the best guess, as before.
    """
    for i, line in enumerate(lines):
        if not line or not PROGRAM_TITLE_RE.match(line):
            continue
        for candidate in lines[i + 1:i + 8]:
            if not candidate or TITLE_NOISE_RE.match(candidate):
                continue
            if _is_structural(candidate) or PROGRAM_TITLE_RE.match(candidate):
                break
            if re.search(r"[A-Za-zА-Яа-яЁёӘҒҚҢӨҰҮҺІ]", candidate):
                return candidate.strip(" .:—-")
        return line.strip(" .:—-")
    return next((l for l in lines if l), "Учебная программа")


def _normalize(value: str) -> str:
    return re.sub(r"[^0-9a-zа-яёәғқңөұүһі]+", " ", (value or "").casefold()).strip()


def _module_for_row(cells: list[str], modules: list[ExtractedModule]) -> ExtractedModule | None:
    """Which section an assessment-table row belongs to, by its section cell.

    Matching is on the wording the document itself uses in both places, so a row
    that names no section Claude recognises is skipped rather than guessed at.
    """
    titles = [(m, _normalize(SECTION_PREFIX_RE.sub("", m.title))) for m in modules]
    for cell in cells:
        candidate = _normalize(cell)
        if len(candidate) < 8:
            continue
        for module, title in titles:
            if title and (title in candidate or candidate in title):
                return module
    return None


def _split_outcome_items(cell: str) -> list[str]:
    """"1)Описать ... 2)Использовать ..." -> two outcomes."""
    parts = [p.strip(" .;,—-") for p in OUTCOME_ITEM_RE.split(cell)]
    return [p for p in parts if len(p) > 3]


def _attach_table_outcomes(lines: list[str], modules: list[ExtractedModule]) -> int:
    """Read learning outcomes out of the assessment table, where cells survive.

    A DOCX keeps its table cells, so the "Результаты обучения" column can be told
    from the "Критерии оценки" one and each row tied to its section. A PDF has no
    cells: there the columns arrive interleaved and are left alone rather than
    guessed at, and the caller warns instead.
    """
    if not modules:
        return 0
    column: int | None = None
    added = 0
    for line in lines:
        if "|" not in line:
            continue
        cells = [c.strip() for c in line.split("|")]
        if column is None:
            for index, cell in enumerate(cells):
                if OUTCOME_COLUMN_RE.search(cell):
                    column = index
                    break
            continue
        if column >= len(cells) or not cells[column]:
            continue
        module = _module_for_row(cells[:column], modules)
        if module is None:
            continue
        for item in _split_outcome_items(cells[column]):
            module.outcomes.append(ExtractedOutcome(text=item))
            added += 1
    return added


def parse_syllabus_text(text: str) -> ExtractedSyllabus:
    """Deterministic parser: modules, topics, hours, learning outcomes."""
    lines = _join_wrapped((text or "").splitlines())
    title = _document_title(lines)
    declared_total, declared_theory, declared_practice = _declared_hours(lines)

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
            # An hours column the document leaves as "* * *" is not a title.
            clean_title = re.sub(r"[*\s|]+$", "", line).strip(" —-–:|")
            current = ExtractedModule(
                code=f"M{digits[0]}" if digits else code or None,
                title=clean_title or line.strip(" —-–:|"),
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

    _attach_table_outcomes(lines, modules)

    for mod in modules:
        if not mod.theory_hours and not mod.practice_hours:
            total = sum(t.hours for t in mod.topics)
            mod.theory_hours = round(total * 0.4)
            mod.practice_hours = total - mod.theory_hours

    # Warnings are for the methodist's review step. Nothing is invented here: a
    # document that states 90 hours but spells none of them out stays at 0, and
    # the mismatch is reported rather than filled in by guesswork.
    warnings: list[str] = []
    parsed_hours = sum(m.theory_hours + m.practice_hours for m in modules)
    if not modules:
        warnings.append("no_modules_found")
    else:
        if not any(m.topics for m in modules):
            warnings.append("no_topics_found")
        if not any(m.outcomes for m in modules):
            warnings.append("no_outcomes_found")
        if parsed_hours == 0:
            warnings.append("module_hours_missing")
        elif declared_total and parsed_hours != declared_total:
            warnings.append("hours_mismatch")

    return ExtractedSyllabus(
        title=title,
        modules=modules,
        declared_total_hours=declared_total,
        declared_theory_hours=declared_theory,
        declared_practice_hours=declared_practice,
        warnings=warnings,
    )
