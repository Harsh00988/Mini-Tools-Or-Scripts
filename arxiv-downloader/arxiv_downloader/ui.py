"""
CustomTkinter UI for batch arXiv PDF downloads.

Layout and colors are tuned for a compact, readable dark theme suitable
for daily use.
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from arxiv_downloader.download import DownloadResult, download_batch, is_writable_dir
from arxiv_downloader.parse import extract_arxiv_id, nonempty_lines

# Appearance
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

FONT_TITLE = ("Segoe UI", 22, "bold")
FONT_SUB = ("Segoe UI", 12)
FONT_BODY = ("Segoe UI", 13)
FONT_SMALL = ("Segoe UI", 11)

COLOR_MUTED = ("#9ca3af", "#9ca3af")
COLOR_CARD = ("#1e293b", "#1e293b")
COLOR_BORDER = ("#334155", "#334155")


def parse_links_block(text: str) -> tuple[list[str], list[tuple[str, str]]]:
    """
    Parse user text into valid arXiv ids and (line, error) pairs for invalid lines.

    Returns
    -------
    tuple[list[str], list[tuple[str, str]]]
        Deduplicated ids in first-seen order, then invalid lines with reasons.
    """
    valid: list[str] = []
    seen: set[str] = set()
    invalid: list[tuple[str, str]] = []

    for raw in nonempty_lines(text):
        aid = extract_arxiv_id(raw)
        if aid is None:
            invalid.append((raw, "Unrecognized arXiv link or id"))
            continue
        if aid not in seen:
            seen.add(aid)
            valid.append(aid)

    return valid, invalid


class ArxivDownloaderApp(ctk.CTk):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title("arXiv PDF Downloader")
        self.minsize(640, 620)
        self.geometry("760x700")

        self._output_dir: Path | None = None
        self._busy = False
        self._filename_style = tk.StringVar(value="ArXiv ID")

        self._build_ui()

    def _build_ui(self) -> None:
        self.configure(fg_color=("#0f172a", "#0f172a"))
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(28, 8))
        title = ctk.CTkLabel(
            header,
            text="arXiv PDF Downloader",
            font=FONT_TITLE,
            text_color=("#f8fafc", "#f8fafc"),
        )
        title.pack(anchor="w")
        sub = ctk.CTkLabel(
            header,
            text="Choose a folder, paste one link per line, then download.",
            font=FONT_SUB,
            text_color=COLOR_MUTED,
        )
        sub.pack(anchor="w", pady=(4, 0))

        # Output folder card
        folder_card = ctk.CTkFrame(self, fg_color=COLOR_CARD, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        folder_card.grid(row=1, column=0, sticky="ew", padx=28, pady=(16, 8))
        folder_card.grid_columnconfigure(1, weight=1)

        fld_lbl = ctk.CTkLabel(
            folder_card,
            text="Output folder",
            font=("Segoe UI", 12, "bold"),
            text_color=("#e2e8f0", "#e2e8f0"),
        )
        fld_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 6))

        self._folder_var = tk.StringVar(value="No folder selected — click Browse")
        self._folder_entry = ctk.CTkEntry(
            folder_card,
            textvariable=self._folder_var,
            state="readonly",
            height=40,
            font=FONT_BODY,
            fg_color=("#0f172a", "#0f172a"),
            border_color=COLOR_BORDER,
        )
        self._folder_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=(16, 8), pady=(0, 16))
        folder_card.grid_columnconfigure(0, weight=1)

        browse = ctk.CTkButton(
            folder_card,
            text="Browse…",
            width=120,
            height=40,
            font=FONT_BODY,
            command=self._on_browse,
        )
        browse.grid(row=1, column=2, padx=(0, 16), pady=(0, 16))

        name_lbl = ctk.CTkLabel(
            folder_card,
            text="PDF file name",
            font=("Segoe UI", 12, "bold"),
            text_color=("#e2e8f0", "#e2e8f0"),
        )
        name_lbl.grid(row=2, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 6))

        self._filename_seg = ctk.CTkSegmentedButton(
            folder_card,
            values=["ArXiv ID", "Paper title"],
            variable=self._filename_style,
            font=FONT_BODY,
            height=36,
        )
        self._filename_seg.grid(row=3, column=0, columnspan=3, sticky="ew", padx=16, pady=(0, 16))

        hint = ctk.CTkLabel(
            folder_card,
            text="Paper title: names come from the arXiv API; missing titles use the id.",
            font=("Segoe UI", 11),
            text_color=COLOR_MUTED,
            anchor="w",
        )
        hint.grid(row=4, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 16))

        # Links + actions
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=28, pady=8)
        body.grid_rowconfigure(1, weight=1)
        body.grid_columnconfigure(0, weight=1)

        links_lbl = ctk.CTkLabel(
            body,
            text="Paper links & IDs",
            font=("Segoe UI", 12, "bold"),
            text_color=("#e2e8f0", "#e2e8f0"),
            anchor="w",
        )
        links_lbl.grid(row=0, column=0, sticky="w", pady=(0, 6))

        self._links_box = ctk.CTkTextbox(
            body,
            font=FONT_BODY,
            fg_color=COLOR_CARD,
            border_color=COLOR_BORDER,
            border_width=1,
            corner_radius=10,
            wrap="none",
        )
        self._links_box.grid(row=1, column=0, sticky="nsew")
        self._links_box.insert("1.0", "https://arxiv.org/abs/1706.03762\n")
        self._links_box.focus()

        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        btn_row.grid_columnconfigure(0, weight=1)

        self._download_btn = ctk.CTkButton(
            btn_row,
            text="Download PDFs",
            height=44,
            font=("Segoe UI", 14, "bold"),
            command=self._on_download_clicked,
        )
        self._download_btn.grid(row=0, column=0, sticky="ew")

        self._progress = ctk.CTkProgressBar(btn_row, mode="indeterminate", height=4)
        self._progress.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self._progress.grid_remove()

        # Log
        log_lbl = ctk.CTkLabel(
            self,
            text="Activity",
            font=("Segoe UI", 12, "bold"),
            text_color=("#e2e8f0", "#e2e8f0"),
            anchor="w",
        )
        log_lbl.grid(row=3, column=0, sticky="w", padx=28, pady=(16, 6))

        self._log_box = ctk.CTkTextbox(
            self,
            height=160,
            font=FONT_SMALL,
            fg_color=COLOR_CARD,
            border_color=COLOR_BORDER,
            border_width=1,
            corner_radius=10,
            state="disabled",
        )
        self._log_box.grid(row=4, column=0, sticky="ew", padx=28, pady=(0, 24))

        foot = ctk.CTkLabel(
            self,
            text="PDFs use https://arxiv.org/pdf/<id>.pdf — keep downloads for personal use.",
            font=("Segoe UI", 10),
            text_color=COLOR_MUTED,
        )
        foot.grid(row=5, column=0, pady=(0, 20))

    def _append_log(self, message: str) -> None:
        self._log_box.configure(state="normal")
        self._log_box.insert("end", message + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _run_on_ui(self, fn: Callable[[], None]) -> None:
        self.after(0, fn)

    def _on_browse(self) -> None:
        path = filedialog.askdirectory(title="Select output folder for PDFs")
        if not path:
            return
        self._output_dir = Path(path)
        self._folder_var.set(str(self._output_dir.resolve()))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self._download_btn.configure(state=state)
        self._filename_seg.configure(state=state)
        if busy:
            self._progress.grid()
            self._progress.start()
        else:
            self._progress.stop()
            self._progress.grid_remove()

    def _on_download_clicked(self) -> None:
        if self._busy:
            return

        out = self._output_dir
        if out is None:
            self._append_log("Please choose an output folder first.")
            return
        if not is_writable_dir(out):
            self._append_log(f"Output folder is not usable: {out}")
            return

        text = self._links_box.get("1.0", "end")
        ids, invalid = parse_links_block(text)

        for line, reason in invalid:
            self._append_log(f"Skip ({reason}): {line}")

        if not ids:
            self._append_log("No valid arXiv links or IDs to download.")
            return

        self._set_busy(True)
        use_title = self._filename_style.get() == "Paper title"
        if use_title:
            self._append_log(
                f"Downloading {len(ids)} paper(s) to {out.resolve()} "
                "(paper titles from arXiv API for file names)…",
            )
        else:
            self._append_log(f"Downloading {len(ids)} paper(s) to {out.resolve()}…")

        def worker() -> None:
            try:
                results = download_batch(ids, out, use_paper_title=use_title)
            except Exception as exc:  # noqa: BLE001 — surface unexpected errors in log
                self._run_on_ui(lambda: self._finish_with_error(f"Unexpected error: {exc}"))
                return

            self._run_on_ui(lambda: self._finish_downloads(results))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_with_error(self, msg: str) -> None:
        self._append_log(msg)
        self._set_busy(False)

    def _finish_downloads(self, results: list[DownloadResult]) -> None:
        for r in results:
            if r.ok and r.dest_path is not None:
                self._append_log(f"OK  {r.arxiv_id}  →  {r.dest_path}")
            else:
                self._append_log(f"FAIL {r.arxiv_id}: {r.error or 'Unknown error'}")
        self._append_log("Done.")
        self._set_busy(False)


def run_app() -> None:
    """Start the CustomTkinter main loop."""
    app = ArxivDownloaderApp()
    app.mainloop()
