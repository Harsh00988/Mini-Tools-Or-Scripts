"""
Entry point: ``python -m arxiv_downloader`` or console script ``arxiv-downloader``.
"""

from __future__ import annotations

import sys


def main() -> None:
    """Launch the GUI or print a friendly error if Tk / CustomTkinter cannot start."""
    try:
        from arxiv_downloader.ui import run_app

        run_app()
    except ImportError as exc:
        print("Failed to import UI dependencies:", exc, file=sys.stderr)
        print("Install with: pip install -e .", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001
        print("Could not start application:", exc, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
