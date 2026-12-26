# Phase 2.1 — Parser Base and Registry Implementation Report

## Introduction

This report covers the foundation every parser stands on, and the single entry point that chooses a parser:

**Tasks Covered:**
- **TASK-M1-P2-01** — Mock documents, a PDF generator and the shared test helper (`tests/test-assets/p2-parsers/`, `tests/test-scripts/p2_helpers.py`)
- **TASK-M1-P2-02** — Parser base: errors, base metadata, JSON helper and the log line (`ai_service/parsers/base.py`)
- **TASK-M1-P2-08** — Registry: `parse(path_or_url)` (`ai_service/parsers/registry.py`)

**Key Implementation Details:**
- `base.py` holds no parsing logic. It holds the pieces all parsers share, so each parser stays short and every Document looks the same
- Three exception types form one family: `ParseError` is the parent of `UnsupportedFormatError` and `FetchError`. A caller can catch the parent or a specific child
- `base_metadata(source, file_type, page=0)` builds the three keys Phase 0 requires on every Document
- `log_parse_done()` writes one `INFO` line per parse and an extra `WARNING` when the parse produced no text
- `parse()` is a dictionary lookup on the file extension, with URLs checked first

## High-Level Architecture

### Where this sub-phase sits in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** This sub-phase implements the shared layer under every parser box and the dispatcher above them. The parser boxes themselves are in the 2.2 reports, and the HTTP route above the dispatcher is in 2.3.
>
> | Diagram box | Status after 2.1 | Report |
> |---|---|---|
> | Base: errors, metadata, log line | **Implemented** (P2-02) | this report |
> | Registry `parse()` | **Implemented** (P2-08) | this report |
> | SVG, Markdown, PDF, HTML, website parsers | Implemented in 2.2 | [SVG](Phase2_2_SVG_Parser_report.md) · [Markdown](Phase2_2_Markdown_Parser_report.md) · [PDF](Phase2_2_PDF_Parser_report.md) · [HTML](Phase2_2_HTML_Parser_report.md) |
> | `POST /ai/parse` | Implemented in 2.3 | [Phase2_3_Integration_report.md](Phase2_3_Integration_report.md) |

### How a parser uses the base

Every file parser follows the same four steps. The base supplies steps 1, 3 and 4:

```
1. require_file(path)                    → Path, or ParseError "file not found: …"
2. read and extract (format specific)    → text
3. base_metadata(name, file_type, page)  → {source, file_type, page}  (+ the parser's own keys)
4. log_parse_done(docs, name, file_type) → logs, returns docs unchanged
```

### How the registry chooses

```
parse(x)
  ├─ x is a str starting http:// or https:// (any case)  → parse_website(x)
  └─ otherwise take the extension, lower-cased
        ├─ in PARSERS (.md .markdown .svg .pdf .html .htm)  → that parser(Path(x))
        └─ not found                                          → UnsupportedFormatError
```

---

## Expected Output

### Base metadata

Every Document from every parser carries these keys, with these value types:

| Key | Type | Value | Example |
|-----|------|-------|---------|
| `source` | str | File name for a file; full URL for a web page | `quarterly-safety-report.pdf` |
| `file_type` | str | `md`, `svg`, `pdf`, `html` or `web` | `pdf` |
| `page` | int | 0-based page for PDF, `0` otherwise | `2` |

```python
>>> base_metadata("a.md", "md")
{'source': 'a.md', 'file_type': 'md', 'page': 0}
```

### Log lines

Logger name `ai.parsers`. Two events come from the base:

| Level | Line | When |
|-------|------|------|
| INFO | `event=parse.done source=<src> file_type=<type> documents=<n> chars=<total>` | every successful parse |
| WARNING | `event=parse.empty source=<src> file_type=<type>` | in addition, when the total text length is 0 (for example a scanned PDF) |

Captured from the test run:

```
INFO     ai.parsers:base.py:43 event=parse.done source=x.md file_type=md documents=2 chars=5
INFO     ai.parsers:base.py:43 event=parse.done source=scan.pdf file_type=pdf documents=1 chars=0
WARNING  ai.parsers:base.py:51 event=parse.empty source=scan.pdf file_type=pdf
```

The website parser adds one more line, `event=web.fetched …`, described in the [HTML report](Phase2_2_HTML_Parser_report.md).

### Errors

| Exception | Raised when | Raised by | HTTP code (2.3) |
|-----------|-------------|-----------|-----------------|
| `ParseError` | File not found; corrupt or unreadable input | `require_file` and every parser | 422 |
| `UnsupportedFormatError` (is a `ParseError`) | The file extension has no parser | `parse()` | 415 |
| `FetchError` (is a `ParseError`) | A web page could not be downloaded | the website parser | 502 |

Messages:

```
file not found: C:\...\nope.md
unsupported file type '.docx'; supported: .htm, .html, .markdown, .md, .pdf, .svg or an http(s) URL
```

`base.py` itself raises only `ParseError`. The other two are defined there so every module can import them from one place.

### What the registry returns

The result of the chosen parser, unchanged. For the four sample files:

| Input | Documents | `file_type` |
|-------|-----------|-------------|
| `drone-maintenance-guide.md` | 1 | `md` |
| `cooling-loop-diagram.svg` | 1 | `svg` |
| `quarterly-safety-report.pdf` | 3 | `pdf` |
| `harbor-ops-handbook.html` | 1 | `html` |
| `https://…` | 1 | `web` |

---

## Limitations

- **The registry decides by extension only.** It never opens the file or looks at its content. A PDF renamed `report.txt` is rejected as unsupported, and a text file renamed `a.pdf` fails inside the PDF parser as `ParseError`
- **Unsupported types are not guessed.** `.docx`, `.txt`, `.png` and `.jpg` all raise `UnsupportedFormatError`. A raster image is not parsed at all
- **Order of checks.** The extension is checked before the file is opened, so a missing `report.docx` reports "unsupported file type", not "file not found"
- **URL detection is a string prefix.** A `Path` object is never treated as a URL. Only `http://` and `https://` count; `ftp://` is treated as a file name and fails on its extension
- **`page` is always an `int`, even for formats with no pages.** A caller cannot tell "page 0 of a PDF" from "a single-document format" by `page` alone; use `file_type`
- **A parse is logged once, at the end.** A parser that raises writes no `parse.done` line. The failure is visible through the exception only
- **`base_metadata` does not validate.** It accepts any `source` and `file_type` string. The "values are `str` or `int`" rule is kept by the parsers and checked in tests, not enforced in code
- **`to_json` expects JSON-serialisable input.** It uses `ensure_ascii=False`, so non-ASCII text stays readable

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The base functions are pure or nearly pure, so they are tested directly with no fake: a temporary path for `require_file`, hand-built `Document`s for `log_parse_done`.
* The log line is read through pytest's `caplog` at `INFO` on the logger `ai.parsers`.
* Shared helper `p2_helpers.py` gives every Phase 2 test `ASSETS` (the mock folder), `show()` (prints each Document so `pytest -s` shows the output) and `FakeResponse` (stands in for `requests.Response`).
* The registry is tested through real parsers on the mock files. The URL branch replaces `parse_website` with a one-line stub, because only the choice is under test.

#### Mock assets

| File | Used by | A fact the tests assert |
|------|---------|--------------------------|
| `drone-maintenance-guide.md` | Markdown | `MNT-7781`, 2 image refs, 1 inline SVG |
| `cooling-loop-diagram.svg` | SVG | `Coolant Loop CL-9`, six labels |
| `quarterly-safety-report.pdf` | PDF | 3 pages; `B-5519` only on page 1 |
| `harbor-ops-handbook.html` | HTML | `Dock 14 opens at 05:40` |
| `website-lumen-tides.html` | website | served by the mocked fetch |

The PDF is produced by `tests/test-scripts/samples/make_mock_pdf.py` (standard library only), and `test_pdf_generator_builds_three_pages` checks that it still works.

#### What each test exercises

| Test | Business logic exercised |
|------|--------------------------|
| `test_base_metadata_has_contract_keys` | exactly the three keys, in the right types |
| `test_to_json_round_trips_a_list` | a list becomes a string that loads back to the same list |
| `test_require_file_raises_for_missing` | `ParseError` with `file not found` |
| `test_error_hierarchy` | both children are subclasses of `ParseError` |
| `test_log_parse_done_line` | the `parse.done` line has the right counts (`documents=2 chars=5`) and the list is returned unchanged |
| `test_empty_text_logs_warning` | `chars=0` adds the `parse.empty` warning |
| `test_registry_parses_samples` (4 cases) | dispatch by extension; metadata keys and types; the log is exactly one `parse.done` line |
| `test_registry_routes_http_url` | an upper-case `HTTPS://` string goes to the website parser |
| `test_registry_lists_supported_formats` | `.docx` raises `UnsupportedFormatError` that names `.docx` and `.pdf` |

---

### 2. Business Decision Flow

#### 2.1 `require_file`

```
require_file(path)
   ↓
Path(path).is_file()
   ├─ true  → return the Path
   └─ false → ParseError "file not found: <path>"
```

`is_file()` is false for a directory as well as for a missing path, so both give the same message.

#### 2.2 `log_parse_done`

```
chars = sum of len(page_content) over docs
   ↓
log INFO  event=parse.done …                always
   ↓
chars == 0 ?
   └─ yes → log WARNING event=parse.empty …  and still return docs
```

An empty result is **not** an error. The caller gets the (empty) Documents and the warning is the only signal. This lets a scanned PDF pass through the pipeline and be noticed in the log, without stopping a batch.

#### 2.3 `parse()`

| Step | Input | Decision |
|------|-------|----------|
| 1 | a `str` starting `http://` or `https://` (any case) | `parse_website(value)` |
| 2 | anything else | `Path(value).suffix.lower()` |
| 3 | suffix in `PARSERS` | call that parser with a `Path` |
| 4 | suffix not in `PARSERS` | `UnsupportedFormatError` naming the suffix (or `(none)`) and the supported list |

Because the lookup lower-cases the suffix, `UPPER.MD` and `a.Pdf` work.

---

## Code Breakdown

### `ai_service/parsers/base.py`

| Symbol | Task | Role |
|--------|------|------|
| `log` | P2-02 | The logger named `ai.parsers`, shared by all parser modules |
| `ParseError` | P2-02 | Parent error: input could not be read or parsed |
| `UnsupportedFormatError` | P2-02 | No parser for this format |
| `FetchError` | P2-02 | A web page could not be downloaded |
| `require_file(path)` | P2-02 | Returns a `Path`, or raises `ParseError` if it is not a file |
| `base_metadata(source, file_type, page=0)` | P2-02 | Returns the three contract keys |
| `to_json(values)` | P2-02 | `json.dumps(..., ensure_ascii=False)`, for list metadata |
| `log_parse_done(docs, source, file_type)` | P2-02 | Logs `parse.done` (and `parse.empty`), returns `docs` |

### `ai_service/parsers/registry.py`

| Symbol | Task | Role |
|--------|------|------|
| `PARSERS` | P2-08 | Dict: extension → parser function (`.htm .html .markdown .md .pdf .svg`) |
| `is_url(value)` | P2-08 | True when the string starts with `http://` or `https://`, any case |
| `parse(path_or_url)` | P2-08 | The dispatcher described above |

`ai_service/parsers/__init__.py` exports `parse`, `is_url`, `PARSERS` and the three errors.

### Design rules enforced by the code

- **No parsing in the base.** The module imports only `json`, `logging`, `pathlib` and `Document`
- **One log shape.** Every parser ends with `return log_parse_done(docs, …)`, so `parse.done` has one format
- **Errors by name.** Parsers wrap library exceptions in `ParseError`, so callers handle one family

---

## Test Coverage

**Test files:** `AI/tests/test-scripts/`

| File | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_p2_assets.py` | P2-01 | 3 | All five mock files exist; the SVG is valid XML; the PDF generator builds 3 pages |
| `test_p2_parser_base.py` | P2-02 | 6 | Base metadata keys; JSON round trip; missing file; error hierarchy; log line; empty-text warning |
| `test_p2_file_parsers.py` (registry part) | P2-08 | 6 | Dispatch for four formats; URL routing; clear error for `.docx` |

**Total: 15 tests, all offline.**

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_assets.py tests\test-scripts\test_p2_parser_base.py -v -s
python -m pytest tests\test-scripts\test_p2_file_parsers.py -k registry -v -s
```

**Result when this report was written:** `test_p2_parser_base.py` 6 passed, `test_p2_assets.py` 3 passed, `test_p2_file_parsers.py` 16 passed (the registry cases are part of that file).

---

## Integration with Other Phases

**Inputs used:**
- `ai_service/` package and `pytest.ini` (P0-01, P0-03)
- Logger naming `ai.*` and the `event=` format (P0-05)
- The shared metadata contract (Phase 0 §3)

**Later phases:**
- **P3** receives the `list[Document]` and splits it. It relies on `source`, `file_type` and `page` being present, and on `image_refs` and `inline_svgs` being JSON strings
- **P4** catches `ParseError` and its children and maps them to HTTP errors
- **2.2** parsers import `require_file`, `base_metadata`, `to_json` and `log_parse_done` from `base.py`
- **2.3** imports `parse`, `is_url` and the three errors from the package

---

## Commits

### TASK-M1-P2-01 — Mock assets and test helper

**Commit:** `test(parsers): add mock documents and pdf generator [TASK-M1-P2-01]` (`71a4399`)

**Files Created:** `tests/test-scripts/p2_helpers.py`, `tests/test-scripts/test_p2_assets.py` (the mock assets and `make_mock_pdf.py` were created during planning)

---

### TASK-M1-P2-02 — Parser base

**Commit:** `feat(parsers): add parser errors, metadata and log line [TASK-M1-P2-02]` (`3267d7a`)

**Files Created:**
- `ai_service/parsers/__init__.py`
- `ai_service/parsers/base.py`
- `tests/test-scripts/test_p2_parser_base.py` — 6 tests

---

### TASK-M1-P2-08 — Registry

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). The registry was not committed separately; it is part of the single commit that finished the phase.

**Files Created:** `ai_service/parsers/registry.py`; `ai_service/parsers/__init__.py` modified to export `parse`

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), foundation:** one set of errors, one metadata contract and one log line, shared by all parsers  
✅ **One entry point:** `parse()` picks the parser from the URL scheme or the extension  
✅ **Clear failure:** an unsupported type names the extension and lists what is supported  
⚠️ **Commit rule:** the registry shares a commit with six other tasks

**Key principles:**
- **Shared pieces, short parsers:** each parser is about 25 to 50 lines because the base does the common work
- **Same shape for every format:** three base keys, `str` and `int` values only
- **Empty is a warning, not an error:** the pipeline keeps going and the log says why

---

## Summary

**TASK-M1-P2-01, P2-02 and P2-08** deliver the foundation of Phase 2:

- **P2-01** adds the mock files and the test helper that every Phase 2 test uses
- **P2-02** adds `base.py`: three errors, `base_metadata`, `to_json`, `require_file` and the `parse.done` / `parse.empty` log lines
- **P2-08** adds `parse()`, which sends a URL to the website parser and a file to the parser for its extension

The format parsers are in the 2.2 reports; the HTTP route is in [2.3](Phase2_3_Integration_report.md). See [Phase2_Overall_report.md](Phase2_Overall_report.md).
