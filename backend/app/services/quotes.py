"""Quote verification - one implementation, two callers.

Rule from the spec: every quote must exist word for word in its source.
Verification happens in code - a quote that fails is discarded, never shown as
evidence - and it happens in exactly one place, `app/ai/verify/quotes.py`, so the
API, the screens and the AI pipelines accept and reject the same quotes.

That checker allows three forgiving transforms, all of which keep every word:
whitespace and line-break collapsing (PDF and DOCX extraction breaks sentences
mid-line), NFKC and quote/dash folding, and leading or trailing punctuation on
the quote itself. Nothing that changes a word is allowed. It is also stricter
than this module's first draft in one way worth knowing: a fragment under
`MIN_QUOTE_CHARS` characters is refused, because "ПЛК" occurs in almost any
source text and proves nothing.

These wrappers return the plain bool the routers and the importer expect. Use
`app.ai.verify.quotes.verify_quote` directly when you also want the reason and
the character offsets.
"""
from __future__ import annotations

from app.ai.verify.quotes import verify_quote as _check

MIN_QUOTE_CHARS = 12


def verify_quote(quote: str | None, source_text: str | None) -> bool:
    """Does this quote stand word for word in the source?"""
    return _check(quote or "", source_text or "", min_chars=MIN_QUOTE_CHARS).ok


def keep_verified(quotes: list[str], source_text: str) -> list[str]:
    """Return only the quotes that really occur in the source."""
    return [q for q in quotes if verify_quote(q, source_text)]


def verify_or_none(quote: str | None, source_text: str | None) -> str | None:
    return quote if verify_quote(quote, source_text) else None


def verified_wording(quote: str | None, source_text: str | None) -> str | None:
    """The source's own wording for a verified quote, or None if it fails.

    Line-wrapped text verifies but should be stored as the source writes it, not
    as the model copied it; this is what the importer stores.
    """
    check = _check(quote or "", source_text or "", min_chars=MIN_QUOTE_CHARS)
    return check.matched_text if check.ok else None
