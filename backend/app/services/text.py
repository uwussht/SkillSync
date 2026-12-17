"""Text normalization helpers shared by skill merging, dedupe and quote checks.

The normalizing, the homoglyph folding and the stemmer all live in
`app/ai/normalize/skills.py` and are re-exported here, because the routers, the
importer and the seeds already import them from this module. One folding table
matters more than it sounds: these three steps are applied in sequence, and when
each side folded a different set of look-alike letters, a suffix list built for
one table stopped matching text folded by the other, so Russian case endings
silently stopped folding on the database side.

The shared table folds twelve Cyrillic/Latin look-alikes (а е о р с х у к в м н т)
where this module's first draft folded seven, and reads Kazakh "і" as Cyrillic "и"
rather than Latin "i", which is what it is.
"""
from __future__ import annotations

import re
import unicodedata

from app.ai.normalize.skills import _skeleton, normalize_text

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+", re.UNICODE)


def normalize(text: str | None, *, fold_homoglyphs: bool = False) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    if not text:
        return ""
    return _skeleton(text) if fold_homoglyphs else normalize_text(text)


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


# Light stemming lives in app/ai/normalize/skills.py, so the API, the screens and
# the AI pipelines fold the same endings. `stem` is re-exported here because the
# routers, the importer and the seeds already import it from this module.
#
# It is a suffix stripper, not a morphology engine: it removes only the endings a
# vacancy text actually varies, never shortens a token below MIN_STEM characters,
# and leaves Latin tokens alone so "vfd", "plc" and "scada" keep their spelling.
from app.ai.normalize.skills import MIN_STEM, stem_token as stem  # noqa: E402

__all__ = ["MIN_STEM", "stem", "stem_tokens"]


def stem_tokens(text: str | None) -> set[str]:
    """Token set with every token reduced to its stem."""
    return {stem(tok) for tok in normalize(text, fold_homoglyphs=True).split()}
