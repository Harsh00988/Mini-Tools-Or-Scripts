"""
HTTP download helpers for arXiv PDFs.

PDFs are fetched from ``https://arxiv.org/pdf/<id>.pdf`` as documented at
https://info.arxiv.org/help/pdf.html — downloads are meant for local use;
requests use a descriptive User-Agent and conservative timeouts.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import httpx

# Identify this client; helps operators and aligns with polite automation practice.
DEFAULT_USER_AGENT: Final[str] = (
    "arxiv-downloader/0.1 (Python; respectful batch PDF download; local use only)"
)

DEFAULT_TIMEOUT: Final[httpx.Timeout] = httpx.Timeout(60.0, connect=15.0)


@dataclass(frozen=True, slots=True)
class DownloadResult:
    """Outcome of a single PDF download attempt."""

    arxiv_id: str
    dest_path: Path | None
    error: str | None

    @property
    def ok(self) -> bool:
        return self.error is None and self.dest_path is not None


def pdf_url_for_id(arxiv_id: str) -> str:
    """
    Build the canonical PDF URL for an arXiv identifier.

    Parameters
    ----------
    arxiv_id:
        Normalized id, e.g. ``1706.03762`` or ``hep-th/9901001``.

    Returns
    -------
    str
        URL suitable for GET (e.g. ``https://arxiv.org/pdf/1706.03762.pdf``).
    """
    # Legacy ids contain '/'; URL path must encode segments — httpx will use raw path.
    return f"https://arxiv.org/pdf/{arxiv_id}.pdf"


def safe_pdf_filename(arxiv_id: str) -> str:
    """
    Build a filesystem-safe PDF filename for the given arXiv id.

    Slashes in legacy identifiers become underscores so paths work on Windows.
    """
    safe = arxiv_id.replace("/", "_").replace("\\", "_")
    return f"{safe}.pdf"


def destination_path(output_dir: Path, arxiv_id: str, dest_filename: str | None = None) -> Path:
    """
    Full path where the PDF should be written.

    If ``dest_filename`` is given, it must be a basename only (no directories),
    typically ending in ``.pdf``. Invalid values fall back to the id-based name.
    """
    name = dest_filename if dest_filename is not None else safe_pdf_filename(arxiv_id)
    safe = _validate_pdf_basename(name, arxiv_id)
    return output_dir / safe


def _validate_pdf_basename(name: str, arxiv_id: str) -> str:
    """
    Ensure ``name`` is a single path segment suitable as a save filename.

    Falls back to ``safe_pdf_filename(arxiv_id)`` when ``name`` is unsafe.
    """
    if not name or name.strip() != name:
        return safe_pdf_filename(arxiv_id)
    if name != Path(name).name:
        return safe_pdf_filename(arxiv_id)
    if not name.lower().endswith(".pdf"):
        return safe_pdf_filename(arxiv_id)
    return name


def is_writable_dir(path: Path) -> bool:
    """Return True if ``path`` exists, is a directory, and appears writable."""
    import os

    try:
        resolved = path.resolve()
        if not resolved.is_dir():
            return False
        return os.access(resolved, os.W_OK)
    except OSError:
        return False


def download_pdf(
    arxiv_id: str,
    output_dir: Path,
    *,
    client: httpx.Client | None = None,
    timeout: httpx.Timeout | None = None,
    dest_filename: str | None = None,
) -> DownloadResult:
    """
    Download the PDF for ``arxiv_id`` into ``output_dir``.

    Either creates a temporary client or uses the provided ``client`` for
    connection reuse across many downloads.

    Parameters
    ----------
    arxiv_id:
        Normalized arXiv identifier.
    output_dir:
        Existing directory to write into.
    client:
        Optional shared ``httpx.Client`` (recommended for batches).
    timeout:
        Optional timeout override.
    dest_filename:
        Optional output basename (e.g. ``Attention Is All You Need.pdf``). When
        omitted, the file name is derived from the arXiv id only.

    Returns
    -------
    DownloadResult
        Success with destination path, or failure with an error message string.
    """
    out = output_dir.resolve()
    if not is_writable_dir(out):
        return DownloadResult(
            arxiv_id=arxiv_id,
            dest_path=None,
            error="Output folder is missing or not writable.",
        )

    dest = destination_path(out, arxiv_id, dest_filename)
    url = pdf_url_for_id(arxiv_id)
    headers = {"User-Agent": DEFAULT_USER_AGENT}
    to = timeout or DEFAULT_TIMEOUT

    def _do_request(c: httpx.Client) -> DownloadResult:
        try:
            with c.stream("GET", url, headers=headers, follow_redirects=True) as response:
                if response.status_code == 404:
                    return DownloadResult(
                        arxiv_id=arxiv_id,
                        dest_path=None,
                        error=f"Not found (404): {url}",
                    )
                response.raise_for_status()
                with dest.open("wb") as fh:
                    for chunk in response.iter_bytes(chunk_size=64 * 1024):
                        fh.write(chunk)
        except httpx.HTTPStatusError as exc:
            return DownloadResult(
                arxiv_id=arxiv_id,
                dest_path=None,
                error=f"HTTP {exc.response.status_code}: {url}",
            )
        except httpx.HTTPError as exc:
            return DownloadResult(
                arxiv_id=arxiv_id,
                dest_path=None,
                error=f"Network error: {exc}",
            )
        except OSError as exc:
            return DownloadResult(
                arxiv_id=arxiv_id,
                dest_path=None,
                error=f"Failed to write file: {exc}",
            )
        return DownloadResult(arxiv_id=arxiv_id, dest_path=dest, error=None)

    if client is not None:
        return _do_request(client)

    try:
        with httpx.Client(timeout=to) as c:
            return _do_request(c)
    except httpx.HTTPError as exc:
        return DownloadResult(
            arxiv_id=arxiv_id,
            dest_path=None,
            error=f"Network error: {exc}",
        )


def download_batch(
    arxiv_ids: list[str],
    output_dir: Path,
    *,
    use_paper_title: bool = False,
) -> list[DownloadResult]:
    """
    Download multiple PDFs sequentially using one HTTP client.

    Parameters
    ----------
    arxiv_ids:
        List of normalized identifiers (callers should deduplicate if needed).
    output_dir:
        Target directory.
    use_paper_title:
        When True, resolves each paper title via the arXiv API and saves as
        ``<Sanitized Title>.pdf``, with disambiguation if titles collide. When
        a title is missing, falls back to the id-based file name.

    Returns
    -------
    list[DownloadResult]
        One result per id, in the same order.
    """
    from arxiv_downloader.metadata import assign_unique_pdf_filenames, fetch_titles_for_ids

    results: list[DownloadResult] = []
    to = DEFAULT_TIMEOUT
    try:
        with httpx.Client(timeout=to) as client:
            if use_paper_title:
                title_map = fetch_titles_for_ids(arxiv_ids, client)
                filenames = assign_unique_pdf_filenames(
                    arxiv_ids,
                    title_map,
                    use_title_when_available=True,
                )
            else:
                filenames = {aid: safe_pdf_filename(aid) for aid in arxiv_ids}

            for aid in arxiv_ids:
                results.append(
                    download_pdf(
                        aid,
                        output_dir,
                        client=client,
                        timeout=to,
                        dest_filename=filenames[aid],
                    ),
                )
    except OSError as exc:
        # Client creation failure is rare; still report.
        err = f"Could not start HTTP client: {exc}"
        return [
            DownloadResult(arxiv_id=aid, dest_path=None, error=err) for aid in arxiv_ids
        ]
    return results
