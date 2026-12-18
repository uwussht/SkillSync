# -*- coding: utf-8 -*-
"""Importing vacancies from JSON / CSV / pasted text. No live scraping.

Everything imported is treated as data; the parsers below never evaluate it.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from typing import Any

LIST_SEPARATORS = re.compile(r"[;,/|]")

FIELD_ALIASES = {
    "title": ["title", "position", "должность", "вакансия", "лауазым", "name"],
    "employer": ["employer", "company", "работодатель", "компания", "жұмыс беруші"],
    "region": ["region", "city", "регион", "город", "өңір", "қала"],
    "occupation_code": ["occupation_code", "profession_code", "nkz_code", "код профессии", "код занятия"],
    "occupation_name": ["occupation", "profession", "occupation_name", "profession_name", "профессия", "занятие", "наименование профессии"],
    "date_posted": ["date_posted", "date", "published", "дата", "дата публикации", "жарияланған"],
    "experience": ["experience", "опыт", "тәжірибе"],
    "required_level": ["level", "required_level", "уровень", "деңгей"],
    "skills": ["skills", "навыки", "требования", "дағдылар", "requirements"],
    "tools": ["tools", "инструменты", "по", "software", "құралдар"],
    "certificates": ["certificates", "сертификаты", "допуски", "сертификаттар"],
    "source_url": ["source_url", "url", "link", "ссылка", "сілтеме"],
    "description": ["description", "text", "описание", "текст", "сипаттама", "body"],
    "external_id": ["id", "external_id", "vacancy_id"],
}

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y")


def parse_date(value: Any) -> dt.date | None:
    if not value:
        return None
    if isinstance(value, dt.date):
        return value
    s = str(value).strip()[:10]
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _pick(row: dict, field: str) -> Any:
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    for alias in FIELD_ALIASES[field]:
        if alias in lowered and lowered[alias] not in (None, ""):
            return lowered[alias]
    return None


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [p.strip() for p in LIST_SEPARATORS.split(str(value)) if p.strip()]


def normalize_row(row: dict) -> dict:
    """One imported record -> the shape the vacancy importer expects."""
    skills = _as_list(_pick(row, "skills"))
    description = _pick(row, "description") or ""
    occupation_code = _pick(row, "occupation_code")
    occupation_name = _pick(row, "occupation_name")
    if not occupation_code and occupation_name and re.fullmatch(r"(?:nkz_)?\d{4}-\d", str(occupation_name).strip(), re.IGNORECASE):
        occupation_code = occupation_name
        occupation_name = None
    if occupation_code:
        occupation_code = re.sub(r"^nkz_", "", str(occupation_code).strip(), flags=re.IGNORECASE)
    if not description:
        parts = [f'{k}: {v}' for k, v in row.items() if v not in (None, "")]
        description = "\n".join(parts)
    return {
        "external_id": (str(_pick(row, "external_id")) if _pick(row, "external_id") else None),
        "title": str(_pick(row, "title") or "").strip(),
        "employer": str(_pick(row, "employer") or "").strip(),
        "region": (str(_pick(row, "region")).strip() if _pick(row, "region") else None),
        "occupation_code": str(occupation_code).strip() if occupation_code else None,
        "occupation_name": str(occupation_name).strip() if occupation_name else None,
        "date_posted": parse_date(_pick(row, "date_posted")),
        "experience": (str(_pick(row, "experience")).strip() if _pick(row, "experience") else None),
        "required_level": (str(_pick(row, "required_level")).strip()
                           if _pick(row, "required_level") else None),
        "skills": skills,
        "tools": _as_list(_pick(row, "tools")),
        "certificates": _as_list(_pick(row, "certificates")),
        "source_url": (str(_pick(row, "source_url")).strip() if _pick(row, "source_url") else None),
        "raw_text": str(description),
    }


def from_json(payload: str | bytes) -> list[dict]:
    data = json.loads(payload)
    if isinstance(data, dict):
        for key in ("vacancies", "items", "results", "data"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    return [normalize_row(r) for r in data if isinstance(r, dict)]


def from_csv(payload: str | bytes) -> list[dict]:
    text = payload.decode("utf-8-sig") if isinstance(payload, bytes) else payload
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [normalize_row(r) for r in reader]


BLOCK_SPLIT = re.compile(r"\n\s*(?:-{3,}|={3,}|\*{3,})\s*\n|\n{2,}")
KV_RE = re.compile(r"^\s*([\wа-яёәғқңөұүһі ]{2,40})\s*[:：]\s*(.+)$", re.IGNORECASE | re.UNICODE)


def from_text(payload: str) -> list[dict]:
    """Pasted text: blocks separated by a blank line or a --- rule.

    Lines of the form 'Key: value' are read as fields; everything else stays in
    the description so quotes can still be verified against it.
    """
    blocks = [b.strip() for b in BLOCK_SPLIT.split(payload or "") if b.strip()]
    rows: list[dict] = []
    for block in blocks:
        fields: dict[str, Any] = {}
        leftovers: list[str] = []
        for line in block.splitlines():
            m = KV_RE.match(line)
            if m:
                fields[m.group(1).strip().lower()] = m.group(2).strip()
            else:
                leftovers.append(line.strip())
        if leftovers and "description" not in fields:
            fields["description"] = "\n".join(leftovers)
        if not fields.get("title") and leftovers:
            fields["title"] = leftovers[0][:200]
        row = normalize_row(fields)
        row["raw_text"] = block            # keep the block verbatim for quote checks
        rows.append(row)
    return rows


def parse_vacancies(*, content: str | bytes, fmt: str) -> list[dict]:
    fmt = (fmt or "").lower()
    if fmt == "json":
        return from_json(content)
    if fmt == "csv":
        return from_csv(content)
    if fmt == "text":
        return from_text(content.decode("utf-8") if isinstance(content, bytes) else content)
    raise ValueError(f"unsupported format: {fmt}")
