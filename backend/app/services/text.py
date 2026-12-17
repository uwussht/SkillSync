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


# Light stemming: Russian and Kazakh job ads inflect every noun, so an alias
# stored as "датчики" has to match "датчиками" and "диагностика ПЛК" has to
# match "диагностики ПЛК". This is a suffix stripper, not a morphology engine:
# it only removes endings a vacancy text actually varies, never shortens a
# token below MIN_STEM characters, and leaves Latin tokens alone so "vfd",
# "plc" and "scada" keep their exact spelling.
MIN_STEM = 4

# Kazakh plural, possessive and case endings. They are only stripped from a
# token that carries a Kazakh-specific letter: "лер" is also the tail of
# Russian words such as "контроллер", which must not be cut back to the stem
# of "контроль".
_KK_SUFFIXES = (
    "лары", "лері", "дары", "дері", "тары", "тері",
    "ның", "нің", "дың", "дің", "тың", "тің",
    "лар", "лер", "дар", "дер", "тар", "тер",
    "мен", "бен", "пен", "ға", "ге", "қа", "ке",
)

# Russian endings, longest first. "-ка" is deliberately absent: it is part of
# the stem in "диагностика", "разработка", "наладка".
_RU_SUFFIXES = (
    "иями", "ями", "ами", "ого", "ему", "ыми", "ими",
    "ов", "ев", "ей", "ой", "ый", "ий", "ая", "яя", "ое", "ее",
    "ые", "ие", "ых", "их", "ам", "ям", "ах", "ях", "ом", "ем",
    "ую", "юю",
    "а", "я", "ы", "и", "е", "о", "у", "ю", "ь",
)

_HAS_CYRILLIC = re.compile(r"[а-яёәғқңөұүһі]")
_HAS_KAZAKH = re.compile(r"[әғқңөұүһі]")


def _with_folded(suffixes: tuple[str, ...]) -> tuple[str, ...]:
    """Each ending, plus its homoglyph-folded twin.

    normalize(fold_homoglyphs=True) rewrites Cyrillic а/е/о/р/с/х/у as their
    Latin look-alikes, so a stem has to recognise both "ами" and "aми".
    Longest first, so the fullest ending wins.
    """
    both = set(suffixes)
    both.update(normalize(x, fold_homoglyphs=True) for x in suffixes)
    return tuple(sorted(both, key=len, reverse=True))


_RU_FOLDED = _with_folded(_RU_SUFFIXES)
_KK_FOLDED = _with_folded(_KK_SUFFIXES)


def stem(token: str) -> str:
    """Strip one inflectional ending from a Cyrillic token."""
    if not token or not _HAS_CYRILLIC.search(token):
        return token
    suffixes = _RU_FOLDED
    if _HAS_KAZAKH.search(token):
        suffixes = _KK_FOLDED + _RU_FOLDED
    for suffix in suffixes:
        if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM:
            return token[: -len(suffix)]
    return token


def stem_tokens(text: str | None) -> set[str]:
    """Token set with every token reduced to its stem."""
    return {stem(tok) for tok in normalize(text, fold_homoglyphs=True).split()}
