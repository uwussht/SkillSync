"""Syllabus extraction: an uploaded DOCX or text PDF becomes a structured syllabus.

The methodist corrects the result before any analysis runs — `needs_review` starts True
and only their confirmation clears it. Extraction is never treated as fact: the
confidence number is computed from signals in the document itself (do the topic hours
add up to the module hours? does every module declare hours? are there outcomes?), not
asserted by the model.

Structure here is mostly code. A syllabus is a formatted document — headings, a table of
topics and hours, a list of outcomes — and regular structure is better read by a parser
that can be tested than by a model that cannot be.
"""
from __future__ import annotations

import re
import uuid

from pydantic import BaseModel, Field

from app.ai.documents import Block, Document
from app.ai.llm import get_client
from app.ai.schemas import (
    AIMeta,
    AIResult,
    Lang,
    Level,
    Module,
    Outcome,
    Syllabus,
    Topic,
    Warning_,
)

# ------------------------------------------------------------------ patterns

# A typical programme (ТУП) numbers its sections "Раздел 1.", not "Модуль 1".
# "Часть N" is left out on purpose: the explanatory note lists the same sections
# that way, which would make every module appear twice.
SECTION_WORD = r"Модуль|Module|Модуль№|Модульі|Раздел|Бөлім|Тарау"
MODULE_CODE = re.compile(
    rf"^(?:(?P<code>(?:[А-ЯA-Z]{{2,4}}\.\d{{1,2}})|(?:{SECTION_WORD})\s*№?\s*\d+)"
    r"[.\s:-]*)?(?P<title>.+?)$",
    re.IGNORECASE,
)
HAS_CODE = re.compile(
    rf"^(?:[А-ЯA-Z]{{2,4}}\.\d{{1,2}}|(?:{SECTION_WORD})\s*№?\s*\d+)\b", re.IGNORECASE
)

HOURS_TOTAL = re.compile(
    r"(?:всего|барлығы|total)\s*[:\-–]?\s*(?P<total>\d+(?:[.,]\d+)?)", re.IGNORECASE
)
HOURS_THEORY = re.compile(
    r"(?:теор\w*|теория|theory)\s*[—\-–:]?\s*(?P<h>\d+(?:[.,]\d+)?)", re.IGNORECASE
)
HOURS_PRACTICE = re.compile(
    r"(?:практ\w*|practice|практика)\s*[—\-–:]?\s*(?P<h>\d+(?:[.,]\d+)?)", re.IGNORECASE
)
TRAILING_HOURS = re.compile(r"[—\-–(]\s*(\d+(?:[.,]\d+)?)\s*(?:ч|сағ|h|hours?)\b\.?\)?",
                            re.IGNORECASE)
BULLET = re.compile(r"^(?:[-•–—*]|\d+[.)]|\d+\.\d+[.)]?)\s+")

OUTCOMES_HEADER = re.compile(
    r"(результаты\s+обучения|оқу\s+нәтижелері|learning\s+outcomes)", re.IGNORECASE
)
TOPICS_HEADER = re.compile(r"^(тема|тақырып|topic)s?$", re.IGNORECASE)
# A topic row of a ТУП carries the table's own row number first: "7 Тема 2. ...".
NUMBERED_TOPIC = re.compile(
    r"^\s*(?:\d{1,3}\s*[.)]?\s+)?(?:тема|тақырып|topic)\s*№?\s*\d*\s*[.:—-]?\s*"
    r"(?P<title>.+)$",
    re.IGNORECASE,
)
TOPICS_TABLE_HEADER = re.compile(
    r"^(?:тема|тақырып|topics?)\s+(?:часы|час|сағат|hours?)$", re.IGNORECASE
)
BARE_NUMBER = re.compile(r"^\d{1,4}(?:[.,]\d+)?$")
TRAILING_NUMBER = re.compile(r"^(?P<title>.+?)\s+(?P<hours>\d{1,3}(?:[.,]\d+)?)$")
HOURS_HEADER = re.compile(r"^(часы|час|сағат|hours?)$", re.IGNORECASE)

META = {
    "specialty": re.compile(r"(?:специальность|мамандық|specialty)\s*[:\-]\s*(.+)",
                            re.IGNORECASE),
    "region": re.compile(r"(?:регион|облыс|аймақ|region)\s*[:\-]\s*(.+)", re.IGNORECASE),
    "year": re.compile(r"(?:учебный\s+год|оқу\s+жылы|academic\s+year)\s*[:\-]\s*(\d{4})",
                       re.IGNORECASE),
}

LEVEL_HINT = {
    Level.BEGINNER: re.compile(r"(под руководством|базов|бастапқы|basic|supervis)",
                               re.IGNORECASE),
    Level.SENIOR: re.compile(r"(разрабатывает методику|оценивает результативн|"
                             r"designs|evaluates)", re.IGNORECASE),
    Level.MIDDLE: re.compile(r"(самостоятельно|өз бетінше|independently|настраивает)",
                             re.IGNORECASE),
}


def _join(buffer: str, text: str) -> str:
    """Append a wrapped fragment, keeping a hyphen that belongs to the word."""
    if not buffer:
        return text
    if buffer.endswith("-"):
        return f"{buffer}{text}"
    return f"{buffer} {text}"


def _number(value: str) -> float:
    return float(value.replace(",", "."))


def _guess_level(text: str) -> Level | None:
    for level in (Level.SENIOR, Level.MIDDLE, Level.BEGINNER):
        if LEVEL_HINT[level].search(text):
            return level
    return None


def reflow(blocks: list[Block]) -> list[Block]:
    """Undo the line wrapping a PDF extractor introduces.

    A PDF has no table cells: a two-line cell arrives as two lines, and its hours
    arrive as a line holding nothing but a number. Joining them back is what makes a
    PDF syllabus readable at all, and it is pure string work, so it is tested rather
    than trusted to a model.
    """
    out: list[Block] = []
    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if out:
            previous = out[-1]
            if BARE_NUMBER.fullmatch(text) and not BARE_NUMBER.fullmatch(previous.text):
                previous.text = f"{previous.text} {text}"
                continue
            if previous.kind != "heading" and _continues(previous.text, text):
                # "наряд-" + "допуск" is one word: the hyphen belongs to it, so it is
                # kept rather than treated as a soft hyphen.
                joiner = "" if previous.text.endswith("-") else " "
                previous.text = f"{previous.text}{joiner}{text}"
                continue
        out.append(Block(index=len(out), kind=block.kind, text=text,
                         style=block.style, table_index=block.table_index,
                         row_index=block.row_index, cells=list(block.cells)))
    return out


def _continues(previous: str, nxt: str) -> bool:
    """Is `nxt` the tail of a line broken by the PDF layout?"""
    if not previous or not nxt:
        return False
    if previous[-1] in ".:!?•":
        return False
    if OUTCOMES_HEADER.search(nxt) or HAS_CODE.match(nxt) or BULLET.match(nxt):
        return False
    if previous.endswith("-"):
        return True
    if previous.count("(") > previous.count(")") and ")" in nxt:
        return True
    first = nxt[0]
    return first.islower()


def _is_module_heading(block: Block) -> bool:
    if block.kind == "table_row":
        return False
    if block.kind == "heading":
        return True
    return bool(HAS_CODE.match(block.text.strip()))


# ----------------------------------------------------------------- parsing


def parse_blocks(blocks: list[Block]) -> tuple[dict, list[Module]]:
    """Walk the document once, in order, collecting metadata and modules."""
    meta: dict = {}
    modules: list[Module] = []
    current: Module | None = None
    in_outcomes = False
    in_topics = False
    topic_buffer = ""


    def _flush(module: Module | None, buffer: str) -> str:
        if module and buffer.strip():
            module.topics.append(
                Topic(id=f"{module.id}t{len(module.topics) + 1}",
                      title=buffer.strip(" .,:;—-"))
            )
        return ""

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue

        if current is None:
            for key, pattern in META.items():
                found = pattern.search(text)
                if found and key not in meta:
                    meta[key] = found.group(1).strip()

        if _is_module_heading(block):
            match = MODULE_CODE.match(text)
            code = (match.group("code") or "").strip() or None
            title = (match.group("title") or text).strip()
            in_topics = False
            topic_buffer = _flush(current, topic_buffer)
            current = Module(
                id=f"m{len(modules) + 1}",
                code=code,
                title=title,
                order=len(modules) + 1,
            )
            modules.append(current)
            in_outcomes = False
            continue

        if current is None:
            continue

        if OUTCOMES_HEADER.search(text):
            in_outcomes = True
            in_topics = False
            topic_buffer = _flush(current, topic_buffer)
            continue

        if TOPICS_TABLE_HEADER.match(text):
            in_topics = True
            continue

        if block.kind == "table_row":
            in_outcomes = False
            in_topics = False
            topic_buffer = _flush(current, topic_buffer)
            cells = [c for c in block.cells if c]
            if len(cells) >= 2 and (
                TOPICS_HEADER.match(cells[0]) or HOURS_HEADER.match(cells[1])
            ):
                continue
            if len(cells) >= 2 and re.fullmatch(r"\d+(?:[.,]\d+)?", cells[1]):
                current.topics.append(
                    Topic(
                        id=f"{current.id}t{len(current.topics) + 1}",
                        title=cells[0],
                        hours=_number(cells[1]),
                    )
                )
            elif cells:
                current.topics.append(
                    Topic(id=f"{current.id}t{len(current.topics) + 1}", title=cells[0])
                )
            continue

        if in_topics:
            # A topic row may be wrapped over several lines, with the hours on the
            # line that ends it. Collect until the hours appear.
            found = TRAILING_NUMBER.match(text)
            head = found.group("title") if found else text
            topic_buffer = _join(topic_buffer, head)
            if found:
                title = topic_buffer.strip(" .,:;—-")
                if title:
                    current.topics.append(
                        Topic(id=f"{current.id}t{len(current.topics) + 1}",
                              title=title, hours=_number(found.group("hours")))
                    )
                topic_buffer = ""
            continue

        totals = HOURS_TOTAL.search(text)
        theory = HOURS_THEORY.search(text)
        practice = HOURS_PRACTICE.search(text)
        if totals or theory or practice:
            if totals:
                current.hours_total = _number(totals.group("total"))
            if theory:
                current.hours_theory = _number(theory.group("h"))
            if practice:
                current.hours_practice = _number(practice.group("h"))
            in_outcomes = False
            continue

        if in_outcomes:
            cleaned = BULLET.sub("", text).strip()
            if cleaned:
                current.outcomes.append(
                    Outcome(
                        id=f"{current.id}o{len(current.outcomes) + 1}",
                        text=cleaned,
                        level=_guess_level(cleaned),
                    )
                )
            continue

        # "7 Тема 2. Разработка базы данных SQL": a ТУП names its topics outright
        # and prefixes them with the plan table's row number.
        named_topic = NUMBERED_TOPIC.match(text)
        if named_topic:
            title = named_topic.group("title").strip(" .,:;—-*|")
            hours_found = TRAILING_HOURS.search(title)
            hours = _number(hours_found.group(1)) if hours_found else 0.0
            if hours_found:
                title = title[: hours_found.start()].strip(" .,:;—-")
            if title:
                current.topics.append(
                    Topic(id=f"{current.id}t{len(current.topics) + 1}",
                          title=title, hours=hours)
                )
            continue

        if BULLET.match(text):
            cleaned = BULLET.sub("", text).strip()
            hours_found = TRAILING_HOURS.search(cleaned)
            hours = _number(hours_found.group(1)) if hours_found else 0.0
            if hours_found:
                cleaned = cleaned[: hours_found.start()].strip(" .,:;—-")
            current.topics.append(
                Topic(
                    id=f"{current.id}t{len(current.topics) + 1}",
                    title=cleaned,
                    hours=hours,
                )
            )

    _flush(current, topic_buffer)

    for module in modules:
        if not module.hours_total and module.topics:
            module.hours_total = round(sum(t.hours for t in module.topics), 1)
    return meta, modules


# ---------------------------------------------------------------- validation


def validate_syllabus(syllabus: Syllabus, lang: Lang = Lang.RU) -> list[Warning_]:
    """Everything the methodist should look at before analysis runs."""
    warnings: list[Warning_] = []
    if not syllabus.modules:
        return [
            Warning_(
                code="no_modules",
                severity="blocker",
                message="Не удалось распознать ни одного модуля. "
                        "Проверьте файл или введите модули вручную.",
            )
        ]

    for module in syllabus.modules:
        topic_hours = round(sum(t.hours for t in module.topics), 1)
        if not module.topics:
            warnings.append(
                Warning_(code="module_without_topics", severity="warning",
                         message=f"Модуль «{module.title}»: не распознаны темы.")
            )
        if not module.outcomes:
            warnings.append(
                Warning_(code="module_without_outcomes", severity="warning",
                         message=f"Модуль «{module.title}»: не распознаны "
                                 "результаты обучения.")
            )
        if not module.hours_total:
            warnings.append(
                Warning_(code="module_without_hours", severity="warning",
                         message=f"Модуль «{module.title}»: не указан объём часов.")
            )
        elif module.topics and abs(topic_hours - module.hours_total) > 0.5:
            warnings.append(
                Warning_(
                    code="hours_mismatch",
                    severity="warning",
                    message=(
                        f"Модуль «{module.title}»: сумма часов по темам "
                        f"({topic_hours:g}) не совпадает с объёмом модуля "
                        f"({module.hours_total:g})."
                    ),
                )
            )
        split = module.hours_theory + module.hours_practice
        if split and module.hours_total and abs(split - module.hours_total) > 0.5:
            warnings.append(
                Warning_(
                    code="split_mismatch",
                    severity="info",
                    message=(
                        f"Модуль «{module.title}»: теория и практика в сумме "
                        f"({split:g}) не равны объёму модуля "
                        f"({module.hours_total:g})."
                    ),
                )
            )

    titles = [m.title.strip().lower() for m in syllabus.modules]
    if len(set(titles)) != len(titles):
        warnings.append(
            Warning_(code="duplicate_modules", severity="warning",
                     message="В программе есть модули с одинаковыми названиями.")
        )
    return warnings


def extraction_confidence(syllabus: Syllabus, warnings: list[Warning_]) -> float:
    """How much of the document was read cleanly, 0..1, computed from signals.

    Not a model's self-assessment: it counts modules that have hours, topics and
    outcomes, and penalises each mismatch the validator found.
    """
    if not syllabus.modules:
        return 0.0
    per_module = []
    for module in syllabus.modules:
        signals = [
            bool(module.topics),
            bool(module.outcomes),
            bool(module.hours_total),
            bool(module.topics)
            and abs(sum(t.hours for t in module.topics) - module.hours_total) <= 0.5,
        ]
        per_module.append(sum(signals) / len(signals))
    score = sum(per_module) / len(per_module)
    penalty = 0.05 * sum(1 for w in warnings if w.severity == "warning")
    return round(max(0.0, min(1.0, score - penalty)), 2)


# -------------------------------------------------------------- LLM assist


class _LlmModule(BaseModel):
    code: str | None = None
    title: str
    hours_total: float = 0
    hours_theory: float = 0
    hours_practice: float = 0
    topics: list[dict] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)


class SyllabusExtraction(BaseModel):
    specialty: str | None = None
    region: str | None = None
    year: int | None = None
    modules: list[_LlmModule] = Field(default_factory=list)


LLM_INSTRUCTIONS = """\
You are reading a college syllabus. Extract its structure exactly as written: modules \
with their code and title, the hours each declares (total, theory, practice), the \
topics with their hours, and the learning outcomes.

Copy titles and outcomes in the document's own language and wording. Do not translate, \
do not summarise, do not invent a module, a topic or an outcome that is not written \
there. Do not calculate totals — report the numbers the document states.
"""


def _from_llm(document: Document) -> tuple[SyllabusExtraction | None, dict]:
    return get_client().complete_json(
        task="syllabus",
        instructions=LLM_INSTRUCTIONS,
        document=document.text,
        schema=SyllabusExtraction,
        label="syllabus",
    )


def _merge_llm(modules: list[Module], parsed: SyllabusExtraction) -> list[Module]:
    """Fill only what the parser missed. The document's own structure wins."""
    for module, extracted in zip(modules, parsed.modules):
        if not module.outcomes and extracted.outcomes:
            module.outcomes = [
                Outcome(id=f"{module.id}o{i}", text=text, level=_guess_level(text))
                for i, text in enumerate(extracted.outcomes, start=1)
            ]
        if not module.hours_total and extracted.hours_total:
            module.hours_total = extracted.hours_total
        if not module.hours_theory and extracted.hours_theory:
            module.hours_theory = extracted.hours_theory
        if not module.hours_practice and extracted.hours_practice:
            module.hours_practice = extracted.hours_practice
    return modules


# --------------------------------------------------------------- pipeline


def parse_syllabus(
    document: Document,
    *,
    specialty: str | None = None,
    region: str | None = None,
    lang: Lang = Lang.RU,
    syllabus_id: str | None = None,
    use_llm: bool = True,
) -> AIResult:
    """Uploaded document -> Syllabus awaiting the methodist's review."""
    blocks = (
        document.blocks
        if document.source_format == "docx"
        else reflow(document.blocks)
    )
    meta, modules = parse_blocks(blocks)
    meta_dict: dict = {"model": "parser", "demo_mode": False, "cache_hit": False,
                       "cache_key": None, "repaired": False, "error": None,
                       "latency_ms": None}
    warnings: list[Warning_] = []

    needs_help = not modules or any(not m.outcomes or not m.hours_total for m in modules)
    if use_llm and needs_help:
        parsed, llm_meta = _from_llm(document)
        if parsed is not None:
            if not modules and parsed.modules:
                modules = [
                    Module(
                        id=f"m{i}",
                        code=m.code,
                        title=m.title,
                        order=i,
                        hours_total=m.hours_total,
                        hours_theory=m.hours_theory,
                        hours_practice=m.hours_practice,
                        topics=[
                            Topic(id=f"m{i}t{j}", title=str(t.get("title", "")),
                                  hours=float(t.get("hours", 0) or 0))
                            for j, t in enumerate(m.topics, start=1)
                        ],
                        outcomes=[
                            Outcome(id=f"m{i}o{j}", text=text, level=_guess_level(text))
                            for j, text in enumerate(m.outcomes, start=1)
                        ],
                    )
                    for i, m in enumerate(parsed.modules, start=1)
                ]
                meta_dict = {**llm_meta}
            else:
                modules = _merge_llm(modules, parsed)
                meta_dict = {**llm_meta, "model": f"{llm_meta.get('model')}+parser"}
            meta.setdefault("specialty", parsed.specialty or "")
            meta.setdefault("region", parsed.region or "")
        else:
            warnings.append(
                Warning_(
                    code="llm_unavailable",
                    severity="info",
                    message=(
                        "Структура распознана без ИИ "
                        f"({llm_meta.get('error') or 'нет доступа'}). "
                        "Проверьте результат внимательнее."
                    ),
                )
            )

    year_raw = meta.get("year")
    syllabus = Syllabus(
        id=syllabus_id or f"syl-{uuid.uuid4().hex[:8]}",
        title=document.filename or "Рабочая учебная программа",
        specialty=specialty or meta.get("specialty") or "",
        region=region or meta.get("region") or "",
        lang=lang,
        year=int(year_raw) if year_raw and str(year_raw).isdigit() else None,
        source_format=document.source_format,
        source_filename=document.filename,
        modules=modules,
        needs_review=True,          # always: the methodist confirms before analysis
    )
    warnings += validate_syllabus(syllabus, lang)
    syllabus.extraction_confidence = extraction_confidence(syllabus, warnings)

    return AIResult(
        ok=bool(syllabus.modules),
        meta=AIMeta(**meta_dict),
        data=syllabus,
        warnings=warnings,
    )


def apply_corrections(syllabus: Syllabus, corrections: dict, *, confirm: bool = False) -> Syllabus:
    """The methodist's fixes before analysis. `confirm` clears `needs_review`.

    corrections = {
        "specialty": str, "region": str, "year": int,
        "modules": {module_id: {"title": .., "hours_total": .., "hours_theory": ..,
                                "topics": {topic_id: {"title": .., "hours": ..,
                                                      "locked": bool}},
                                "outcomes": {outcome_id: {"text": .., "level": ..}}}},
        "remove_modules": [module_id], "remove_topics": [topic_id],
    }
    """
    for field in ("specialty", "region", "year", "title"):
        if field in corrections:
            setattr(syllabus, field, corrections[field])

    removed_modules = set(corrections.get("remove_modules", []))
    removed_topics = set(corrections.get("remove_topics", []))
    if removed_modules:
        syllabus.modules = [m for m in syllabus.modules if m.id not in removed_modules]

    for module in syllabus.modules:
        if removed_topics:
            module.topics = [t for t in module.topics if t.id not in removed_topics]
        patch = corrections.get("modules", {}).get(module.id, {})
        for field in ("title", "code", "hours_total", "hours_theory", "hours_practice"):
            if field in patch:
                setattr(module, field, patch[field])
        for topic in module.topics:
            topic_patch = patch.get("topics", {}).get(topic.id, {})
            for field in ("title", "hours", "locked"):
                if field in topic_patch:
                    setattr(topic, field, topic_patch[field])
        for outcome in module.outcomes:
            outcome_patch = patch.get("outcomes", {}).get(outcome.id, {})
            if "text" in outcome_patch:
                outcome.text = outcome_patch["text"]
            if "level" in outcome_patch:
                outcome.level = (
                    Level(outcome_patch["level"]) if outcome_patch["level"] else None
                )

    if confirm:
        syllabus.needs_review = False
    syllabus.extraction_confidence = extraction_confidence(
        syllabus, validate_syllabus(syllabus)
    )
    return syllabus
