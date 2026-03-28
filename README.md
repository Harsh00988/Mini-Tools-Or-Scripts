# Mini-Scripts-Tools

This repository collects small, self-contained utilities and scripts. Each tool lives in its own folder with its own dependencies and instructions so new projects can be added without disturbing existing ones.

## Layout

| Path | Description |
|------|-------------|
| [`arxiv-downloader/`](arxiv-downloader/) | Desktop app to download arXiv PDFs from abstract or PDF URLs. |

Additional tools should follow the same pattern: one directory per tool, with a `pyproject.toml` (or equivalent) where applicable, and optional tool-specific notes in that directory if the maintainer prefers not to expand this file.

## Prerequisites

- **Python 3.10+** is required for the tools listed here unless a subproject states otherwise.
- A dedicated Conda environment is recommended so dependencies stay isolated. For example:

  ```bash
  conda create -n mini-tools python=3.11
  conda activate mini-tools
  ```

  Readers may use any environment name; the examples below assume `mini-tools` when Conda is used.

## Tools

### arXiv PDF Downloader

**Location:** [`arxiv-downloader/`](arxiv-downloader/)

**What it does:** Provides a graphical interface to batch-download papers from [arXiv](https://arxiv.org/). Operators select an output folder, paste one arXiv abstract URL, PDF URL, or bare paper ID per line, and download PDFs into that folder. File names can follow either the **arXiv ID** (e.g. `1706.03762.pdf`) or the **paper title** (resolved via the arXiv API), with safe fallbacks and collision handling.

**Install (editable, from the tool directory):**

```bash
conda activate mini-tools   # if using Conda
cd arxiv-downloader
pip install -e .
```

**Run:**

```bash
python -m arxiv_downloader
```

If the environment’s `Scripts` directory is on `PATH`, the console entry point `arxiv-downloader` may also be used.

**Notes for users:**

- PDFs are fetched from `https://arxiv.org/pdf/<id>.pdf` in line with [arXiv’s guidance](https://info.arxiv.org/help/pdf.html); downloads are intended for local, personal use.
- Title-based file names require a working network connection to the arXiv API.

---

## Adding another tool

1. Create a new top-level directory (e.g. `my-tool/`) with a clear name.
2. Keep dependencies declared in that project (`pyproject.toml`, `requirements.txt`, etc.).
3. Add a short row to the **Layout** table above and a subsection under **Tools** with install and run commands.
4. If the tool needs special system requirements, document them in this README or in a file inside the tool folder.

This keeps the repository easy to navigate as more folders are added over time.
