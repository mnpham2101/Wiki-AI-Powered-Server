# Phase 2.2 — PDF Parser Implementation Report

## Introduction

This report covers the parser that reads text-based `.pdf` files, one Document per page:

**Tasks Covered:**
- **TASK-M1-P2-05** — PDF parser: `parse_pdf` (`ai_service/parsers/pdf_parser.py`)

**Key Implementation Details:**
- The text is extracted by `PyPDFLoader(path, mode="page").load()` from `langchain-community`, which uses `pypdf` underneath. This is the loader the course teaches
- The parser returns **one `Document` per page**. A 3-page PDF gives a list of 3
- The loader's own metadata (full path, producer, `total_pages`, …) is **thrown away**. Each page gets the three base keys instead, with `page` taken from the page's position (0-based)
- The parser reads text only. There is no OCR, so a scanned page gives empty text
- Failures from `pypdf` are caught and re-raised as `ParseError` with the file name

## High-Level Architecture

### Where this parser sits in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** This parser is one box in the "file parsers" layer. The registry sends `.pdf` files here, and the base supplies `require_file`, `base_metadata` and `log_parse_done` ([2.1 report](Phase2_1_Base_Registry_report.md)).

### From file to Documents

```
quarterly-safety-report.pdf (3 pages)
        ↓  PyPDFLoader(mode="page").load()
[loader Document p0, loader Document p1, loader Document p2]     ← loader metadata: path, producer, total_pages, …
        ↓  keep page_content, replace metadata
[Document(p0), Document(p1), Document(p2)]                       ← metadata: source, file_type, page
        ↓  log_parse_done
parse.done documents=3 chars=407
```

---

## Expected Output

For `quarterly-safety-report.pdf` (3 text pages) the parser returns three Documents:

| `page` | `page_content` (start) | Facts in it |
|--------|------------------------|-------------|
| 0 | `Skylark Fleet Quarterly Safety Report` | `QSR-2026-Q3`, `0.42 per 1000 flight hours` |
| 1 | `Section 2 - Battery Findings` | `B-5519`, `Kestrel-East` |
| 2 | `Section 3 - Audit Plan` | `14 March 2027`, `AUD-8842` |

Real output:

```
--- document 0 ---
Skylark Fleet Quarterly Safety Report
Report code QSR-2026-Q3 (fictional test data).
Incident rate: 0.42 per 1000 flight hours.
Fleet size this quarter: 64 HX-42 drones.
metadata={'source': 'quarterly-safety-report.pdf', 'file_type': 'pdf', 'page': 0}
--- document 1 ---
Section 2 - Battery Findings
Battery recall batch B-5519 affects 12 Volta-9 packs.
Swollen cells were found at depot Kestrel-East.
metadata={'source': 'quarterly-safety-report.pdf', 'file_type': 'pdf', 'page': 1}
--- document 2 ---
Section 3 - Audit Plan
Next external audit: 14 March 2027.
Lead auditor: Teodor Brandvold, licence AUD-8842.
metadata={'source': 'quarterly-safety-report.pdf', 'file_type': 'pdf', 'page': 2}
```

**Metadata:** exactly `source`, `file_type`, `page`. There are **no** extra PDF keys.

**Log line:**

```
INFO ai.parsers event=parse.done source=quarterly-safety-report.pdf file_type=pdf documents=3 chars=407
```

**Edge cases:**

| Input | Output |
|-------|--------|
| Scanned PDF (page images only) | Documents with empty text; `parse.done … chars=0` plus `event=parse.empty` |
| Not a PDF (`b"this is not a PDF"` saved as `.pdf`) | `ParseError: cannot read PDF broken.pdf: …` |
| Missing file | `ParseError: file not found: …` |

---

## Limitations

- **No OCR.** A scanned page, or text stored as an image, gives empty text. The parser logs `parse.empty` only when the **whole file** has zero characters. A PDF that is half scanned and half text passes silently, with some empty pages
- **Layout is whatever `pypdf` gives.** Multi-column pages, tables and text boxes are extracted in the order `pypdf` finds them. Columns can interleave, and a table becomes lines of text with no cell structure. The mock PDF has plain lines, so the tests do not exercise this
- **Headers, footers and page numbers are kept.** Repeating text at the top or bottom of every page is part of `page_content`. Nothing is removed
- **Images, charts and diagrams are ignored.** A figure inside the PDF adds no text unless its labels are real text in the file
- **No document-level metadata.** Title, author, creation date and the outline (bookmarks) are not carried. `source` is only the file name
- **Words can break.** `pypdf` can split a word at a kerned letter (`T emplate`). This affects search quality slightly and is not corrected
- **Text only from the first reading.** Encrypted, password-protected or damaged files are reported as `ParseError` if `pypdf` raises one of the four caught exception types (`PdfReadError`, `OSError`, `ValueError`, `NotImplementedError`). Any other exception type would escape uncaught; this was not tested
- **Character count can drift.** `chars=407` for the mock file depends on how the installed `pypdf` joins lines. A newer version could change it by a few characters
- **Pages are not split further.** A very long page stays one Document. Chunking is Phase 3's job

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The tests parse a real, generated PDF: `quarterly-safety-report.pdf`, built by `make_mock_pdf.py` (standard library only, Helvetica text, three pages). No fake is needed.
* Facts are placed on specific pages, so a test can prove a page boundary: `B-5519` must appear on page 1 and **not** on page 0.
* The error test writes a text file named `broken.pdf`.

#### What the tests exercise

| Test | Business logic exercised |
|------|--------------------------|
| `test_registry_parses_samples[quarterly-safety-report.pdf-…]` | dispatch from the registry; 3 documents; `page` equals the index; metadata values are `str` / `int`; exactly one `parse.done` line with `chars=407` |
| `test_pdf_preserves_page_boundaries` | each fact is on its own page and not on the others |
| `test_unreadable_pdf_reports_parse_error` | a non-PDF file becomes `ParseError` matching `cannot read PDF` |

---

### 2. Business Decision Flow

#### 2.1 When `parse_pdf(path)` is called

```
require_file(path)                              missing → ParseError "file not found"
   ↓
PyPDFLoader(str(path), mode="page").load()
   ├─ PdfReadError / OSError / ValueError / NotImplementedError
   │        → ParseError "cannot read PDF <name>: …"
   └─ list of loader Documents (one per page)
   ↓
for each (index, page):
    Document(page_content = page.page_content,
             metadata     = base_metadata(name, "pdf", index))
   ↓
log_parse_done                                  parse.done (and parse.empty if chars == 0)
```

#### 2.2 Why the loader's metadata is dropped

| Loader key | Problem | What the parser does |
|------------|---------|----------------------|
| `source` (full path) | Differs per machine; the contract wants the file name | replaced by `p.name` |
| `producer`, `creator`, dates, `total_pages` | Extra keys; some values are not `str` / `int` | removed |
| `page` | Comes from the loader | replaced by the loop index |

This keeps every PDF Document in the same shape as every other format, and keeps every value Chroma-safe.

---

## Code Breakdown

### `ai_service/parsers/pdf_parser.py`

| Symbol | Task | Role |
|--------|------|------|
| `parse_pdf(path)` | P2-05 | Validates the file, loads it page by page, rebuilds each Document with base metadata, logs and returns the list |

### Design rules enforced by the code

- **One Document per page, 0-based `page`.** Chroma filters on `page` work the same way for every format
- **Contract keys only.** No loader metadata leaks through
- **Library errors wrapped.** Callers see `ParseError`, never a `pypdf` exception
- **Text only.** No OCR or vision call

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_p2_file_parsers.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_registry_parses_samples` (PDF case) | P2-05 / P2-08 | 1 | 3 documents, correct `page`, safe metadata, exact log line |
| `test_pdf_preserves_page_boundaries` | P2-05 | 1 | Page content is not mixed across pages |
| `test_unreadable_pdf_reports_parse_error` | P2-05 | 1 | Corrupt input gives `ParseError` |

**Total: 3 tests, all offline.**

**Not tested:** a scanned or empty PDF through `parse_pdf` (the empty-text warning is covered only in the base tests and the SVG parser), a missing PDF file, encrypted PDFs, or multi-column and table layouts.

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_file_parsers.py -k pdf -v -s
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

The broken-file test prints two `pypdf` warnings (`invalid pdf header`, `EOF marker not found`) before passing. A `langchain-community` deprecation warning also appears on import.

---

## Integration with Other Phases

**Inputs used:** `require_file`, `base_metadata`, `log_parse_done` from [2.1](Phase2_1_Base_Registry_report.md); `langchain-community` and `pypdf` from `requirements.txt`; the mock PDF.

**Later phases:**
- **P3** receives one Document per page and keeps `page` on every chunk, so an answer can cite "page 2"
- **P4** can filter a Chroma query with `where={"page": 1}` because every format has `page`
- **2.3** returns the pages through `POST /ai/parse` as a `documents` list

**Note:** `langchain-community` prints a deprecation notice. The import still works; a later migration to a standalone integration package is possible.

---

## Commits

### TASK-M1-P2-05 — PDF parser

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). The PDF parser was not committed on its own; it is one of seven tasks in this commit.

**Files Created:**
- `ai_service/parsers/pdf_parser.py`
- `tests/test-scripts/test_p2_file_parsers.py` — PDF tests (shared file)

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), PDF:** each page becomes a Document, so later answers can name a page  
✅ **Contract kept:** only `source`, `file_type` and `page`, all `str` or `int`  
✅ **Safe failure:** a corrupt file gives `ParseError` with the file name  
⚠️ **Scanned PDFs are empty:** no OCR in M1; only an all-empty file triggers a warning

**Key principles:**
- **Page is the unit:** the PDF parser keeps the page boundary that the file already has
- **Replace, don't merge, loader metadata:** the contract is easier to trust when the keys are fixed
- **Do not guess:** empty pages stay empty

---

## Summary

**TASK-M1-P2-05** delivers `parse_pdf`: it loads a text-based PDF with `PyPDFLoader`, returns one Document per page with `source`, `file_type` and a 0-based `page`, and turns library errors into `ParseError`. It cannot read scanned pages or interpret layout. See [2.1](Phase2_1_Base_Registry_report.md) for the shared base and [Phase2_Overall_report.md](Phase2_Overall_report.md).
