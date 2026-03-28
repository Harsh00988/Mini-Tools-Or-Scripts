"""
Pure functions for extracting arXiv paper identifiers from pasted text.

Supports typical abstract URLs, PDF URLs, and bare identifiers in new
(YYMM.NNNNN) and legacy (archive/YYMMNNN) formats.
"""

from __future__ import annotations

import re
from typing import Final

# Abstract or PDF path: arxiv.org/abs/<id> or arxiv.org/pdf/<id>[.pdf]
_URL_ID: Final = re.compile(
    r"arxiv\.org/(?:abs|pdf)/(?P<id>[^?\s#]+?)(?:\.pdf)?(?=[?\s#]|$)",
    re.IGNORECASE,
)

# New-style id: 1706.03762 or 1706.03762v7
_BARE_NEW: Final = re.compile(r"^\s*(\d{4}\.\d{4,5}(?:v\d+)?)\s*$", re.IGNORECASE)

# Legacy id: hep-th/9901001 or math-ph/0309025
_BARE_LEGACY: Final = re.compile(
    r"^\s*([a-z][a-z0-9.-]*/\d{7}(?:v\d+)?)\s*$",
    re.IGNORECASE,
)


def extract_arxiv_id(line: str) -> str | None:
    """
    Return a normalized arXiv identifier from a single line, or None if invalid.

    Accepts full URLs (abstract or PDF), or a bare paper id. Empty or
    whitespace-only lines yield None.

    Parameters
    ----------
    line:
        One logical line from the user (no embedded newlines).

    Returns
    -------
    str | None
        Normalized identifier such as ``1706.03762`` or ``hep-th/9901001``,
        or None when the line cannot be interpreted as an arXiv id.
    """
    stripped = line.strip()
    if not stripped:
        return None

    match = _URL_ID.search(stripped)
    if match:
        return match.group("id").rstrip("/")

    m_new = _BARE_NEW.match(stripped)
    if m_new:
        return m_new.group(1)

    m_legacy = _BARE_LEGACY.match(stripped)
    if m_legacy:
        return m_legacy.group(1)

    return None


def nonempty_lines(text: str) -> list[str]:
    """
    Split block text into non-empty stripped lines (blank lines dropped).

    Parameters
    ----------
    text:
        Raw multi-line input from the user.

    Returns
    -------
    list[str]
        Lines that contain at least one non-whitespace character after strip.
    """
    return [ln.strip() for ln in text.splitlines() if ln.strip()]
