"""Reading uploaded files. Everything in them is data, never instructions.

Two formats, per the spec: DOCX and text-based PDF. A scanned PDF has no text layer and
is reported as such rather than silently producing an empty syllabus.

For DOCX we keep block anchors (paragraph and table indices) so the export side can put
accepted changes back into the original document without rebuilding it.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from app.ai.llm import sanitize

MAX_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED = 120 * 1024 * 1024    # guards against a zip bomb in a .docx
MIN_TEXT_CHARS = 200                     # below this a PDF is treated as scanned

Format = Literal["docx", "pdf", "text"]


class DocumentError(RuntimeError):
    pass


class ScannedPdfError(DocumentError):
    """A PDF with no usable text layer. OCR is out of scope; tell the user."""


@dataclass
class Block:
    """One addressable piece of the source document."""

    index: int
    kind: Literal["paragraph", "table_row", "heading"]
    text: str
    style: str | None = None
    table_index: int | None = None
    row_index: int | None = None
    cells: list[str] = field(default_factory=list)


@dataclass
class Document:
    text: str
    blocks: list[Block]
    source_format: Format
    filename: str | None = None
    page_count: int | None = None

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


def _check_size(data: bytes) -> None:
    if len(data) > MAX_BYTES:
        raise DocumentError(
            f"file is larger than {MAX_BYTES // (1024 * 1024)} MB"
        )


def _iter_body(document):
    """Yield paragraphs and tables in true document order.

    python-docx exposes `.paragraphs` and `.tables` as separate lists, which loses the
    order they appear in. A syllabus is "module heading, then its table of topics", so
    the order is the only thing that says which table belongs to which module.
    """
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in document.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            yield Paragraph(child, document)
        elif tag == "tbl":
            yield Table(child, document)


def read_docx(data: bytes, filename: str | None = None) -> Document:
    """Paragraphs and table cells, in document order, with anchors kept."""
    import docx
    from docx.table import Table

    _check_size(data)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_UNCOMPRESSED:
                raise DocumentError("archive expands to an unreasonable size")
    except zipfile.BadZipFile as exc:
        raise DocumentError("not a valid .docx file") from exc

    document = docx.Document(io.BytesIO(data))
    blocks: list[Block] = []
    lines: list[str] = []
    index = 0
    table_index = 0

    for item in _iter_body(document):
        if isinstance(item, Table):
            for row_index, row in enumerate(item.rows):
                cells = [sanitize(cell.text).strip() for cell in row.cells]
                text = " | ".join(c for c in cells if c)
                if not text:
                    continue
                blocks.append(
                    Block(index=index, kind="table_row", text=text, cells=cells,
                          table_index=table_index, row_index=row_index)
                )
                lines.append(text)
                index += 1
            table_index += 1
            continue

        text = sanitize(item.text).strip()
        if not text:
            continue
        style = (item.style.name if item.style else "") or ""
        kind = "heading" if style.lower().startswith("heading") else "paragraph"
        blocks.append(Block(index=index, kind=kind, text=text, style=style))
        lines.append(text)
        index += 1

    return Document(text="\n".join(lines), blocks=blocks, source_format="docx",
                    filename=filename)


def read_pdf(data: bytes, filename: str | None = None) -> Document:
    """Text-based PDFs only. A scanned one raises ScannedPdfError."""
    from pypdf import PdfReader

    _check_size(data)
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - pypdf raises several types
        raise DocumentError(f"could not read the PDF: {exc}") from exc

    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - one bad page must not lose the rest
            pages.append("")

    text = sanitize("\n".join(pages))
    # Word's bullet glyphs land in the private use area when a PDF is produced from a
    # DOCX; they are decoration, not content.
    text = re.sub(r"[\uf000-\uf8ff]+", "\u2022 ", text)
    if len(text.strip()) < MIN_TEXT_CHARS:
        raise ScannedPdfError(
            "this PDF has no text layer — it looks scanned. "
            "Upload a DOCX or a text-based PDF."
        )

    blocks = [
        Block(index=i, kind="paragraph", text=line.strip())
        for i, line in enumerate(l for l in text.splitlines() if l.strip())
    ]
    return Document(text=text, blocks=blocks, source_format="pdf", filename=filename,
                    page_count=len(reader.pages))


def read_text(data: bytes | str, filename: str | None = None) -> Document:
    raw = data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data
    text = sanitize(raw)
    blocks = [
        Block(index=i, kind="paragraph", text=line.strip())
        for i, line in enumerate(l for l in text.splitlines() if l.strip())
    ]
    return Document(text=text, blocks=blocks, source_format="text", filename=filename)


def read_document(data: bytes, filename: str | None = None) -> Document:
    """Dispatch on the file's own bytes, not on its extension."""
    if data[:4] == b"PK\x03\x04":
        return read_docx(data, filename)
    if data[:5] == b"%PDF-":
        return read_pdf(data, filename)
    return read_text(data, filename)


def read_path(path: str | Path) -> Document:
    path = Path(path)
    return read_document(path.read_bytes(), path.name)
