"""Every quote must exist word for word in its source. Checked here, in code.

The model is told to copy quotes verbatim, but models paraphrase. A quote that is not a
literal fragment of the source is discarded — it never reaches the "Why?" button, and a
suggestion whose quotes all fail loses its evidence rather than showing a fabricated one.

We allow exactly three forgiving transforms, all of which preserve the words:
  * whitespace and line-break collapsing (PDF extraction inserts newlines mid-sentence),
  * unicode NFKC folding and quote/dash character variants,
  * leading/trailing punctuation and ellipses on the quote itself.
Nothing that changes a word is allowed.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.ai.schemas import Quote

_WS = re.compile(r"\s+")
_TRIM = re.compile(r"^[\s\"'«»„“”‘’…\-–—:;,.]+|[\s\"'«»„“”‘’…\-–—:;,]+$")

_CHAR_FOLD = {
    "«": '"', "»": '"', "„": '"', "“": '"', "”": '"', "‟": '"',
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "–": "-", "—": "-", "−": "-", "‒": "-",
    "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\ufeff": "",
}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    for src, dst in _CHAR_FOLD.items():
        text = text.replace(src, dst)
    return _WS.sub(" ", text).strip().casefold()


def _build_index(source: str) -> tuple[str, list[int]]:
    """Folded source plus a map from folded offset -> original offset."""
    folded_chars: list[str] = []
    offsets: list[int] = []
    prev_space = True
    for index, char in enumerate(source or ""):
        char = _CHAR_FOLD.get(char, char)
        normalized = unicodedata.normalize("NFKC", char)
        if normalized.isspace():
            if prev_space:
                continue
            folded_chars.append(" ")
            offsets.append(index)
            prev_space = True
            continue
        prev_space = False
        for piece in normalized.casefold():
            folded_chars.append(piece)
            offsets.append(index)
    while folded_chars and folded_chars[-1] == " ":
        folded_chars.pop()
        offsets.pop()
    return "".join(folded_chars), offsets


@dataclass
class QuoteCheck:
    ok: bool
    reason: str = ""
    char_start: int | None = None
    char_end: int | None = None
    matched_text: str | None = None


def verify_quote(quote_text: str, source: str, *, min_chars: int = 12) -> QuoteCheck:
    """Is `quote_text` a literal fragment of `source`?"""
    cleaned = _TRIM.sub("", quote_text or "")
    if not cleaned.strip():
        return QuoteCheck(False, "empty quote")
    if len(cleaned.strip()) < min_chars:
        return QuoteCheck(False, f"quote shorter than {min_chars} characters")
    if not (source or "").strip():
        return QuoteCheck(False, "no source text to check against")

    folded_source, offsets = _build_index(source)
    needle = _fold(cleaned)
    position = folded_source.find(needle)
    if position == -1:
        return QuoteCheck(False, "quote not found verbatim in source")
    start = offsets[position]
    end = offsets[min(position + len(needle), len(offsets)) - 1] + 1
    return QuoteCheck(True, "", start, end, source[start:end])


def verify_quotes(quotes: list[Quote], source: str) -> tuple[list[Quote], list[Quote]]:
    """Return (verified, rejected). Verified quotes get real offsets and the exact text."""
    verified: list[Quote] = []
    rejected: list[Quote] = []
    for quote in quotes:
        check = verify_quote(quote.text, source)
        if check.ok:
            quote.verified = True
            quote.char_start = check.char_start
            quote.char_end = check.char_end
            if check.matched_text:
                quote.text = check.matched_text  # the source's own wording wins
            verified.append(quote)
        else:
            quote.verified = False
            rejected.append(quote)
    return verified, rejected


def filter_verified(quotes: list[Quote], source: str) -> list[Quote]:
    return verify_quotes(quotes, source)[0]
