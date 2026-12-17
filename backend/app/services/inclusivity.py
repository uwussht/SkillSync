# -*- coding: utf-8 -*-
"""Flag vacancy requirements that may exclude people unnecessarily.

Output is advisory only: every flag goes to a human for review. Nothing here
is ever used to rank or filter a person - only to question an employer's
wording. Teacher recommendations never see these fields.
"""
from __future__ import annotations

import re

from .text import normalize

# (code, pattern, what to tell the methodist)
PATTERNS: list[tuple[str, str, str]] = [
    ("age", r"\b(возраст|жас шамасы|жасы|age)\b.{0,24}\b(до|дейін|under|to)?\s?\d{2}\b",
     "age_limit"),
    ("age", r"\b(до|dо)\s?\d{2}\s?(лет|года|жас)\b", "age_limit"),
    ("gender", r"\b(только мужчины|только женщины|мужчина|женщина|male only|female only|ер адам|әйел адам)\b",
     "gender_requirement"),
    ("health", r"\b(без ограничений по здоровью|полностью здоров|no health restrictions|медицинских противопоказаний нет)\b",
     "health_requirement"),
    ("disability", r"\b(инвалид|мүгедек|disability)\b", "disability_mention"),
    ("marital", r"\b(семейное положение|не замужем|не женат|marital status)\b", "marital_status"),
    ("nationality", r"\b(национальность|ұлты|nationality|славянской внешности)\b", "nationality_requirement"),
    ("appearance", r"\b(приятная внешность|презентабельная внешность|attractive appearance)\b",
     "appearance_requirement"),
    ("driving", r"\b(личный автомобиль|own car)\b", "own_car_requirement"),
]


def scan_text(text: str) -> list[dict]:
    """Return flags with the exact matched fragment from the source."""
    if not text:
        return []
    hay = normalize(text)
    flags: list[dict] = []
    seen: set[str] = set()
    for category, pattern, code in PATTERNS:
        for m in re.finditer(pattern, hay, flags=re.IGNORECASE | re.UNICODE):
            fragment = m.group(0).strip()
            key = f"{code}:{fragment}"
            if key in seen:
                continue
            seen.add(key)
            flags.append({
                "category": category,
                "code": code,
                "fragment": fragment,
                "needs_human_review": True,
            })
    return flags
