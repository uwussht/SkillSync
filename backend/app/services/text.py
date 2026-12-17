"""Text normalization helpers shared by skill merging, dedupe and quote checks."""
from __future__ import annotations

import re
import unicodedata

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+", re.UNICODE)

# Cyrillic/Latin look-alikes: employers mix them freely in KZ job ads.
_HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
    "А": "a", "Е": "e", "О": "o", "Р": "p", "С": "c", "Х": "x", "У": "y",
    "і": "i", "І": "i", "ё": "е",
})


def normalize(text: str | None, *, fold_homoglyphs: bool = False) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).lower().replace("\u00a0", " ")
    if fold_homoglyphs:
        t = t.translate(_HOMOGLYPHS)
    t = _PUNCT.sub(" ", t)
    return _WS.sub(" ", t).strip()


def normalize_quote(text: str | None) -> str:
    """Whitespace-only normalization - keeps letters exactly as written.

    Used for 'the quote must exist word for word in the source': we tolerate
    line wrapping from DOCX/PDF extraction but not changed wording.
    """
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).replace("\u00a0", " ")
    t = t.replace("\u2019", "'").replace("\u2018", "'")
    t = t.replace("\u201c", '"').replace("\u201d", '"')
    t = t.replace("\u2013", "-").replace("\u2014", "-")
    return _WS.sub(" ", t).strip()


# Legal-form words stripped before comparing employer names.
_LEGAL_FORMS = (
    "too", "тоо", "ltd", "llp", "llc", "jsc", "ао", "oao", "ao", "pllc",
    "company", "компания", "компаниясы", "жшс", "ак", "ооо", "зао", "inc",
)


def employer_key(name: str | None) -> str:
    """Normalize an employer name so 'ТОО «Атырау Мунай»' == 'Atyrau Munay LLP'
    is NOT merged (different names stay different) but legal-form noise is."""
    t = normalize(name, fold_homoglyphs=True)
    for noise in _LEGAL_FORMS:
        # fold the noise word the same way, so "ТОО" and "TOO" both match
        folded = normalize(noise, fold_homoglyphs=True)
        t = re.sub(rf"(?<!\w){re.escape(folded)}(?!\w)", " ", t)
    return _WS.sub(" ", t).strip()


def tokens(text: str | None) -> set[str]:
    return set(normalize(text, fold_homoglyphs=True).split())
