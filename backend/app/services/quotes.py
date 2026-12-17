"""Quote verification.

Rule from the spec: every quote must exist word for word in its source.
Verification happens here, in code - a quote that fails is discarded, never
shown as evidence.
"""
from __future__ import annotations

from .text import normalize_quote


def verify_quote(quote: str | None, source_text: str | None) -> bool:
    q = normalize_quote(quote)
    s = normalize_quote(source_text)
    if not q or not s or len(q) < 3:
        return False
    return q in s


def keep_verified(quotes: list[str], source_text: str) -> list[str]:
    """Return only the quotes that really occur in the source."""
    return [q for q in quotes if verify_quote(q, source_text)]


def verify_or_none(quote: str | None, source_text: str | None) -> str | None:
    return quote if verify_quote(quote, source_text) else None
