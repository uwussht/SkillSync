# -*- coding: utf-8 -*-
"""Split a demanded skill into the part that lasts and the part that moves.

A syllabus is written for four years; "Siemens TIA Portal V18" will not survive
them. But the knowledge underneath it - programming a PLC - will. So every skill
an employer asks for is split in two:

    "Siemens TIA Portal V18"
        stable core : plc_programming   -> belongs in the syllabus
        changing    : TIA Portal V18    -> belongs in a short course

The split is done here, in code, from `data/products.json`, so the same wording
always splits the same way and a methodist can correct it once. The model is
never asked where the line falls.

A public standard (Modbus, IEC 61131-3, PROFINET) counts as general: it is not
one vendor's product and it outlives any release, so it does not force a course.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.ai.normalize.skills import get_registry, normalize_text
from app.ai.schemas import SkillKind, SkillSplit

DATA = Path(__file__).resolve().parents[1] / "data" / "products.json"

# A release marker: V18, 7.5, 2023, R2023, 16.0.1. Not a bare year inside a
# standard's number - standards are matched before this ever runs.
VERSION = re.compile(
    r"(?<![\w.-])(?:v(?:er(?:sion)?)?\.?\s*)?(\d{1,4}(?:\.\d+){0,3}[a-z]?)(?![\w.])",
    re.IGNORECASE,
)
VERSION_WORD = re.compile(r"(?<![\w-])(v|ver|version|версия|нұсқа)\.?\s*(\d[\w.]*)", re.IGNORECASE)
# A model designation: G120, S7-1500, 1756-L83E. Part of what changes, like a version.
MODEL = re.compile(
    r"(?<![\w-])("
    r"[a-z]{1,4}[-\s]?\d{2,4}[a-z]?(?:[-/][\w]{1,8})?"   # G120, S7-1500, CP1E-N30
    r"|\d{3,4}-[a-z][\w]{1,8}"                            # 1756-L83E
    r")(?![\w])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Product:
    key: str
    vendor: str
    product: str
    stable_core: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Standard:
    key: str
    name: str
    stable_core: str
    aliases: tuple[str, ...]


class ProductRegistry:
    def __init__(self, payload: dict):
        self.products = [
            Product(p["key"], p.get("vendor", ""), p["product"], p["stable_core"],
                    tuple(sorted(p["aliases"], key=len, reverse=True)))
            for p in payload.get("products", [])
        ]
        self.standards = [
            Standard(s["key"], s["name"], s["stable_core"],
                     tuple(sorted(s["aliases"], key=len, reverse=True)))
            for s in payload.get("standards", [])
        ]
        self.vendors = {normalize_text(p.vendor) for p in self.products if p.vendor}
        self.internal_markers = tuple(
            normalize_text(m) for m in payload.get("internal_markers", [])
        )

    def looks_internal(self, text: str) -> bool:
        """One company's own procedure, in any of the three languages.

        A wording like "внутренний регламент компании" names nothing the college
        could teach to a class; it belongs in that employer's own training. The
        methodist can correct the type, and the score follows the correction.
        """
        hay = normalize_text(text)
        return any(marker and marker in hay for marker in self.internal_markers)

    def find_product(self, text: str) -> tuple[Product, str] | None:
        """The longest product alias contained in the text, with that alias."""
        hay = normalize_text(text)
        best: tuple[Product, str] | None = None
        for product in self.products:
            for alias in product.aliases:
                if alias in hay and (best is None or len(alias) > len(best[1])):
                    best = (product, alias)
        return best

    def find_standard(self, text: str) -> tuple[Standard, str] | None:
        hay = normalize_text(text)
        best: tuple[Standard, str] | None = None
        for standard in self.standards:
            for alias in standard.aliases:
                if alias in hay and (best is None or len(alias) > len(best[1])):
                    best = (standard, alias)
        return best


@lru_cache(maxsize=1)
def get_products() -> ProductRegistry:
    return ProductRegistry(json.loads(DATA.read_text(encoding="utf-8")))


def _worded_version(text: str) -> str | None:
    """An explicit release marker: "V18", "version 16", "версия 7.5"."""
    worded = VERSION_WORD.search(text)
    if not worded:
        return None
    # Trailing sentence punctuation is not part of a release: "V18." is "V18".
    token = worded.group(2).upper().strip(".,;:!?)»\"'").lstrip("V")
    return f"V{token}" if token else None


def _version_in(text: str) -> str | None:
    """A bare release number in what is left of the wording, or None."""
    plain = VERSION.search(text)
    if plain:
        token = plain.group(1)
        # A lone small integer is more often a count than a release ("2 года").
        if "." in token or len(token.rstrip("abcdefghijklmnopqrstuvwxyz")) >= 2:
            return token.upper() if token[-1].isalpha() else token
    return None


def _model_in(text: str) -> str | None:
    """A model designation left over after the product name was removed."""
    found = MODEL.search(text)
    return found.group(1).upper().replace(" ", "-") if found else None


def _strip(text: str, *parts: str) -> str:
    """Remove the matched alias and vendor from the wording, keeping punctuation.

    Punctuation has to survive: "7.5" is a release, "7 5" is two numbers, and
    `normalize_text` would turn one into the other.
    """
    out = text.lower().replace("\u00a0", " ")
    for part in parts:
        if part:
            out = out.replace(part.lower(), " ")
    return re.sub(r"\s+", " ", out).strip()


def _names_a_skill_too(leftover: str, detail: str | None) -> bool:
    """Is there a skill left in the wording once the product and its release are out?

    Short connecting words ("in", "в", "с"), the vendor and the bare digits of a
    version are not a skill. Three characters is the shortest word that can be one.
    """
    rest = leftover
    if detail:
        rest = rest.replace(detail.lower(), " ")
    words = [w for w in re.split(r"[^\w]+", rest) if w and not w.isdigit() and len(w) > 2]
    return bool(words)


def split_skill(raw_text: str, *, canonical: str | None = None) -> SkillSplit:
    """Split one demanded wording into its stable core and its changing part.

    `canonical` is the skill key the merging step already resolved, if any; it is
    used when the wording names no product and no standard.
    """
    registry = get_registry()
    products = get_products()
    text = (raw_text or "").strip()

    if products.looks_internal(text):
        key = canonical or registry.resolve_or_new(text)
        return SkillSplit(
            raw_text=text,
            stable_core=key,
            stable_label=registry.labels(key),
            changing="",
            kind=SkillKind.COMPANY_INTERNAL,
        )

    found = products.find_product(text)
    if found:
        product, alias = found
        leftover = _strip(text, alias, product.vendor, product.product)
        # Order matters: an explicit "V18" wins, then a model designation such as
        # 1756-L83E (which contains digits a bare version regex would grab first),
        # then a plain release number like 7.5.
        detail = _worded_version(leftover) or _model_in(leftover) or _version_in(leftover)
        version = detail
        changing = f"{product.product} {detail}".strip() if detail else product.product
        # MIXED or PRODUCT_SPECIFIC is read from the wording, not from the product's
        # declared core: "PLC programming in TIA Portal V18" names a skill as well as
        # a product and keeps half its value when V19 lands, while a bare
        # "Siemens TIA Portal V18" is the product and nothing else.
        kind = (
            SkillKind.MIXED if _names_a_skill_too(leftover, detail)
            else SkillKind.PRODUCT_SPECIFIC
        )
        return SkillSplit(
            raw_text=text,
            stable_core=product.stable_core,
            stable_label=registry.labels(product.stable_core),
            changing=changing,
            kind=kind,
            vendor=product.vendor or None,
            product=product.product,
            version=version,
        )

    standard = products.find_standard(text)
    if standard:
        found_standard, _alias = standard
        return SkillSplit(
            raw_text=text,
            stable_core=found_standard.stable_core,
            stable_label=registry.labels(found_standard.stable_core),
            changing="",
            kind=SkillKind.GENERAL,
            product=found_standard.name,
        )

    key = canonical or registry.resolve_or_new(text)
    return SkillSplit(
        raw_text=text,
        stable_core=key,
        stable_label=registry.labels(key),
        changing="",
        kind=SkillKind.GENERAL,
    )


def split_all(wordings: list[str]) -> list[SkillSplit]:
    return [split_skill(w) for w in wordings]
