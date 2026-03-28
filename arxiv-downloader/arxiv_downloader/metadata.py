"""
Fetch paper titles from the arXiv API (Atom) for filename generation.

Uses ``http://export.arxiv.org/api/query`` as documented in the API user manual.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Final
from urllib.parse import urlencode

import httpx

# Same spirit as PDF downloads; identifies this app to arXiv.
API_USER_AGENT: Final[str] = (
    "arxiv-downloader/0.1 (Python; arXiv API metadata for local filenames)"
)

ARXIV_API_QUERY: Final[str] = "http://export.arxiv.org/api/query"
ATOM_NS: Final[str] = "{http://www.w3.org/2005/Atom}"

# Batch size keeps query URLs reasonable; API allows many ids per request.
_ID_LIST_CHUNK: Final[int] = 40


def _strip_version_suffix(arxiv_id: str) -> str:
    """Remove a trailing ``v7``-style version suffix for matching API ids."""
    return re.sub(r"v\d+$", "", arxiv_id.strip(), flags=re.IGNORECASE)


def _ids_match(requested: str, from_atom_abs_path: str) -> bool:
    """
    Return True if a requested id refers to the same paper as the short id
    taken from an Atom ``<id>`` URL (e.g. ``1706.03762v7``).
    """
    a = _strip_version_suffix(requested).replace(" ", "")
    b = _strip_version_suffix(from_atom_abs_path).replace(" ", "")
    return a == b


def _short_id_from_atom_id_url(url: str) -> str:
    """Extract ``1706.03762v7`` from ``http://arxiv.org/abs/1706.03762v7``."""
    return url.rstrip("/").rsplit("/", maxsplit=1)[-1]


def _normalize_title_text(raw: str) -> str:
    """Collapse whitespace and trim a title from Atom."""
    return " ".join(raw.split()).strip()


def sanitize_title_for_filename(title: str, *, max_len: int = 160) -> str:
    """
    Turn a paper title into a single path segment safe on Windows and Unix.

    Removes characters that are invalid in file names, collapses spaces, and
    truncates to ``max_len`` so paths stay well below typical limits.

    Parameters
    ----------
    title:
        Raw title string from the API or UI.
    max_len:
        Maximum length of the result (before adding ``.pdf`` elsewhere).

    Returns
    -------
    str
        Non-empty sanitized string; may be shortened to ``max_len`` characters.
    """
    # Windows reserved: <>:"/\|?* and ASCII control chars
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    cleaned = " ".join(cleaned.split()).strip()
    cleaned = cleaned.rstrip(". ")
    if not cleaned:
        return "untitled"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip()
    return cleaned or "untitled"


def assign_unique_pdf_filenames(
    ordered_ids: list[str],
    title_by_id: dict[str, str | None],
    *,
    use_title_when_available: bool,
) -> dict[str, str]:
    """
    Build a unique ``*.pdf`` file name per arXiv id.

    When ``use_title_when_available`` is True, uses the mapped title when
    present; otherwise falls back to the id-based name. Missing or failed
    titles fall back to id-based names. Colliding sanitized titles get a
    disambiguating suffix (arxiv id fragment).

    Parameters
    ----------
    ordered_ids:
        Download order (used for stable disambiguation).
    title_by_id:
        Map from each ``ordered_ids`` entry to title string or None.
    use_title_when_available:
        If False, every file name is derived from the arXiv id only.

    Returns
    -------
    dict[str, str]
        Maps each id to a basename ending in ``.pdf``.
    """
    from arxiv_downloader.download import safe_pdf_filename

    result: dict[str, str] = {}
    used_lower: set[str] = set()

    def fallback_name(aid: str) -> str:
        return safe_pdf_filename(aid)

    for aid in ordered_ids:
        name: str
        if not use_title_when_available:
            name = fallback_name(aid)
        else:
            t = title_by_id.get(aid)
            if t:
                stem = sanitize_title_for_filename(t)
                name = f"{stem}.pdf"
            else:
                name = fallback_name(aid)

        key = name.lower()
        if key not in used_lower:
            used_lower.add(key)
            result[aid] = name
            continue

        # Disambiguate: append short id fragment before .pdf
        base, ext = name.rsplit(".", 1) if "." in name else (name, "pdf")
        safe_id = aid.replace("/", "_").replace("\\", "_")
        candidate = f"{base} [{safe_id}].{ext}"
        n = 2
        while candidate.lower() in used_lower:
            candidate = f"{base} [{safe_id}] ({n}).{ext}"
            n += 1
        used_lower.add(candidate.lower())
        result[aid] = candidate

    return result


def fetch_titles_for_ids(
    arxiv_ids: list[str],
    client: httpx.Client,
) -> dict[str, str | None]:
    """
    Query the arXiv API for titles, returning one entry per requested id.

    Unmatched or missing entries are set to None. On total request failure,
    returns a dict with every value None.

    Parameters
    ----------
    arxiv_ids:
        Normalized identifiers in the order the user requested.
    client:
        Shared HTTP client (same timeouts as downloads).

    Returns
    -------
    dict[str, str | None]
        Maps each id from ``arxiv_ids`` to a title or None.
    """
    out: dict[str, str | None] = {i: None for i in arxiv_ids}
    if not arxiv_ids:
        return out

    headers = {"User-Agent": API_USER_AGENT}

    for chunk_start in range(0, len(arxiv_ids), _ID_LIST_CHUNK):
        chunk = arxiv_ids[chunk_start : chunk_start + _ID_LIST_CHUNK]
        id_list = ",".join(chunk)
        url = f"{ARXIV_API_QUERY}?{urlencode({'id_list': id_list, 'max_results': len(chunk)})}"
        try:
            response = client.get(url, headers=headers, follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPError:
            continue

        try:
            root = ET.fromstring(response.text)
        except ET.ParseError:
            continue

        for entry in root.findall(f"{ATOM_NS}entry"):
            id_el = entry.find(f"{ATOM_NS}id")
            title_el = entry.find(f"{ATOM_NS}title")
            if id_el is None or id_el.text is None:
                continue
            short = _short_id_from_atom_id_url(id_el.text.strip())
            title_text = (
                _normalize_title_text(title_el.text)
                if title_el is not None and title_el.text
                else None
            )
            for req in chunk:
                if _ids_match(req, short):
                    out[req] = title_text
                    break

    return out
