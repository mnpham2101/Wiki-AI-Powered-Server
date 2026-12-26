# Phase 2 — Tools to Read and Parse Documents (Overall Report)

## Objective

Phase 2 turns a local file or a web URL into LangChain `Document` objects that carry the metadata every later phase relies on. It adds the package `AI/ai_service/parsers/` and one route, `POST /ai/parse`. It does **not** split, embed or store anything: it only reads.

**Key deliverables:**
- Shared base: three error types, `base_metadata`, `to_json`, `require_file` and the `parse.done` / `parse.empty` log lines (`parsers/base.py`)
- Four file parsers: SVG, PDF, Markdown and HTML, plus a website parser that fetches a page and reuses the HTML extractor
- A registry, `parse(path_or_url)`, that picks the parser by URL scheme or file extension (`parsers/registry.py`)
- `POST /ai/parse`, with a path guard and the error codes 400 / 403 / 415 / 422 / 502 (`api/routes_parse.py`)
- Mock documents and a PDF generator, so every test runs offline

## Concepts Used by Every Parser

### What a LangChain `Document` is

A `Document` (`langchain_core.documents.Document`) is the unit that LangChain loaders produce and that splitters, embedders and vector stores consume. It is a small data object with four fields:

| Field | Type | Meaning in this project |
|-------|------|--------------------------|
| `page_content` | `str` | The text of the document, or of one page of it. This is what will later be split, embedded and shown to the LLM |
| `metadata` | `dict` | Facts *about* the text: where it came from, what format it was, which page. This is what Chroma filters on and what a citation is built from |
| `id` | `str \| None` | Optional identifier. The parsers leave it empty; Phase 4 assigns chunk ids |
| `type` | `"Document"` | Fixed marker added by the library. Ignored here |

Created directly, as the markdown and SVG parsers do:

```python
Document(page_content="SVG diagram: Coolant Loop CL-9\n…", metadata={"source": "cooling-loop-diagram.svg", "file_type": "svg", "page": 0})
```

A parser always returns a **list** of `Document`, never a single one. Most formats give a list of length 1; a PDF gives one per page. Every caller can therefore treat every parser the same way.

### `page_content`: the text

`page_content` is plain text. The parsers differ only in how much they keep:

| Format | What `page_content` holds |
|--------|----------------------------|
| Markdown | The raw file, unchanged (headings, tables, code fences, image links, inline `<svg>`) |
| PDF | The text of one page, as extracted by `pypdf` |
| HTML / website | The visible text of the body, whitespace collapsed to single spaces |
| SVG | A short rebuilt summary: title, description and the text labels |

Nothing is split here. A 40-page markdown file is still one `Document`. Cutting text into chunks is Phase 3's job.

### `metadata`: the facts about the text

Every Document has the three **base metadata** keys from Phase 0 §3:

| Key | Value | Example |
|-----|-------|---------|
| `source` | File **name** for a file, the **full URL** for a web page | `policy.md`, `https://example.org/a` |
| `file_type` | `md`, `svg`, `pdf`, `html` or `web` | `pdf` |
| `page` | 0-based page number for PDF; `0` for every other format | `2` |

Each parser then adds its own keys on top. This table is the full contract:

| Format | Extra keys |
|--------|------------|
| `md` | `title`, `image_refs` (JSON), `image_count`, `inline_svgs` (JSON), `inline_svg_count` |
| `svg` | `title`, `desc`, `text_labels` (JSON) |
| `pdf` | none |
| `html` | `title` |
| `web` | `title`, `url`, `domain`, `fetch_date` |

**Two rules apply to every value:**
1. It is a `str` or an `int`. Chroma metadata cannot hold lists or `None`, so a list is stored as a JSON string by `to_json()` (for example `image_refs`).
2. Every Document has the same three base keys, so a Chroma filter on `page` or `file_type` works for every format.

### Where each concept is implemented

| Concept | Where | Report |
|---------|-------|--------|
| Base metadata, errors, log line, registry | `parsers/base.py`, `parsers/registry.py` | [2.1](Phase2_1_Base_Registry_report.md) |
| SVG, PDF, Markdown, HTML and website content and extra metadata | `parsers/*_parser.py` | [SVG](Phase2_2_SVG_Parser_report.md) · [PDF](Phase2_2_PDF_Parser_report.md) · [Markdown](Phase2_2_Markdown_Parser_report.md) · [HTML](Phase2_2_HTML_Parser_report.md) |
| Exposing the result over HTTP | `api/routes_parse.py` | [2.3](Phase2_3_Integration_report.md) |

## Architecture Scope Overview

![Phase 2 parser flow](../assets/phase-2-flow.svg)

The flow has one entry point and four layers:
- **Entry (2.3):** `POST /ai/parse` receives `{path}` or `{url}`, guards the path and calls `parse()`
- **Registry (2.1):** `parse()` sends an `http(s)` URL to the website parser, and any other input to the parser registered for its file extension
- **Parsers (2.2):** one function per format builds the `Document` list
- **Base (2.1):** every parser calls `require_file`, `base_metadata` and `log_parse_done`

The plan for this phase is [phase-2-document-parsers.md](../planning/AI_lvl2/milestone_1/phase-2-document-parsers.md).

---

## Subphases and Implementation Status

| Subphase | Tasks | Status | Report |
|----------|-------|--------|--------|
| **2.1 Foundation** | P2-01 (mock assets and test helper) · P2-02 (base: errors, metadata, log line) · P2-08 (registry `parse()`) | ✅ Done | [Phase2_1_Base_Registry_report.md](Phase2_1_Base_Registry_report.md) |
| **2.2 File parsers** | P2-03 (SVG) · P2-04 (Markdown) · P2-05 (PDF) · P2-06 (HTML) · P2-07 (website) | ✅ Done | [SVG](Phase2_2_SVG_Parser_report.md) · [Markdown](Phase2_2_Markdown_Parser_report.md) · [PDF](Phase2_2_PDF_Parser_report.md) · [HTML and website](Phase2_2_HTML_Parser_report.md) |
| **2.3 Integration** | P2-09 (`POST /ai/parse`) | ✅ Done | [Phase2_3_Integration_report.md](Phase2_3_Integration_report.md) |

**Note on grouping.** The plan places the registry (P2-08) in subphase 2.3. These reports describe it with the base in 2.1, because the registry and the base are the two pieces every caller touches first. The 2.3 report covers only the HTTP route.

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents):** SVG, PDF, Markdown, HTML and web pages become `Document` lists with `source`, `file_type` and `page`  
✅ **One entry point:** `parse(path_or_url)` and `POST /ai/parse` give every caller the same behaviour  
✅ **Named failures:** `ParseError`, `UnsupportedFormatError` and `FetchError` map to HTTP 422, 415 and 502  
✅ **Traceable:** every parse writes one `event=parse.done` line, and an empty result adds `event=parse.empty`  
✅ **Offline tests:** no test needs the network; the website fetch is mocked  

---

## Key Architectural Principles

- **Parse, do not split:** a parser returns whole text; chunking belongs to Phase 3 ([2.1](Phase2_1_Base_Registry_report.md))
- **One metadata contract:** the base keys are identical for every format, so later filters never branch on format
- **Chroma-safe values only:** `str` and `int`; lists travel as JSON strings
- **Text only, no vision:** there is no OCR and no image model, so what is drawn but not written as text is not read (see each parser's limitations)
- **Fail with a name:** unreadable input raises `ParseError` with the file name in the message, never a raw library exception
- **Guarded entry:** the route accepts only paths inside the repository root and only public `http(s)` hosts

---

## Known Limitations (Phase 2 as a whole)

| Area | Limitation | Report |
|------|------------|--------|
| SVG | Shapes and connecting lines are not read, so the relationships in an architecture diagram are lost | [SVG](Phase2_2_SVG_Parser_report.md) |
| PDF | Scanned pages give empty text; table and column layout depends on `pypdf` | [PDF](Phase2_2_PDF_Parser_report.md) |
| Markdown | Images are recorded as references only; a raster image's content is not read | [Markdown](Phase2_2_Markdown_Parser_report.md) |
| HTML / web | Navigation and footer text is kept; table structure is flattened; pages built by JavaScript are empty | [HTML](Phase2_2_HTML_Parser_report.md) |
| Route | Parsing is synchronous and one document per request | [2.3](Phase2_3_Integration_report.md) |

---

## Test Coverage Summary

| Subphase | Test files | Tests | Where |
|----------|-----------|-------|-------|
| **2.1** | `test_p2_assets.py` 3 · `test_p2_parser_base.py` 6 · registry cases inside `test_p2_file_parsers.py` | 9 + 6 | `AI/tests/test-scripts/` |
| **2.2** | `test_p2_file_parsers.py` (10 parser tests) · `test_p2_web_parser.py` 8 | 18 | `AI/tests/test-scripts/` |
| **2.3** | `test_p2_parse_route.py` | 13 | `AI/tests/test-scripts/` |

`test_p2_file_parsers.py` holds 16 tests: 4 registry sample cases (parametrized), 2 registry routing tests, and 10 tests for the SVG, Markdown, PDF and HTML parsers. Total: 3 + 16 + 6 + 8 + 13 = **46 tests**, all offline.

**Verified when this report was written:**

| File | Result |
|------|--------|
| `test_p2_assets.py` | 3 passed |
| `test_p2_parser_base.py` | 6 passed |
| `test_p2_file_parsers.py` | 16 passed |
| `test_p2_web_parser.py` | 8 passed |
| `test_p2_parse_route.py` | ⏳ not run for this report: it imports the whole AI app, which needs `chromadb` and the LLM packages that were not installed in the throwaway environment used |

The 33 tests that were run total 3 + 6 + 16 + 8; the route's 13 tests are counted from the file but were not executed here.

```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts -k p2 -v -s     # -s prints every Document and its metadata
```

---

## Phase 2 "done when" status

Checked against the Phase 2 plan, section 5.

| Criterion | Status |
|-----------|--------|
| `parsers/` holds base, svg, markdown, pdf, html, web, registry and `__init__` with exports | ✅ |
| All `test_p2_*.py` pass offline | ✅ for 4 of 5 files run here; ⏳ route tests not run (see above) |
| Every parser logs one `event=parse.done source=… file_type=… documents=N chars=M` line | ✅ asserted for svg, md, pdf, html and web |
| Every Document has `source`, `file_type`, `page`; values are `str` or `int` | ✅ asserted in `test_registry_parses_samples` |
| Markdown stays one raw Document; `image_refs` / `inline_svgs` are JSON strings | ✅ |
| `parse()` raises `UnsupportedFormatError` naming the extension and the supported list | ✅ |
| `POST /ai/parse` returns 400 / 403 / 415 / 422 / 502 | ✅ in the test file; ⏳ not run here |
| Nine commits, each ending in `[TASK-M1-P2-nn]` | ⚠️ the repository has three: P2-01, P2-02, and one commit `42a5b33` for the rest (tagged P2-09). See Commits |

**Differences from the plan** (the code is the source of truth):
- The package is `ai_service`, not `ai`
- HTML uses `BeautifulSoup`, not `UnstructuredHTMLLoader`; the loader and `tempfile` step were dropped
- PDF is read with `PyPDFLoader(..., mode="page")` and its errors are narrowed to four exception types
- The website parser adds protections beyond the plan: public-address check, redirect limit, HTML-only content type and a 5 MiB size limit

---

## Outputs for Later Phases

| Output | Used By |
|--------|---------|
| `ai_service.parsers.parse(path_or_url) -> list[Document]` | P3 chunkers (input), P4 embed pipeline (`parse → chunk → add`) |
| `parse_markdown`, `parse_svg`, `parse_pdf`, `parse_html`, `parse_website` | P3 tests; P3 reads `image_refs` and `inline_svgs` for image chunks |
| `ParseError`, `UnsupportedFormatError`, `FetchError` | P4 embed route (maps them to HTTP errors) |
| `POST /ai/parse` | manual checks; a later backend `ai_client` call |
| Mock assets in `AI/tests/test-assets/p2-parsers/` | P2 tests; P3 may reuse the markdown file |

---

## Commits

| Task | Commit | Report |
|------|--------|--------|
| P2-01 `test(parsers): add mock documents and pdf generator` | `71a4399` | [2.1](Phase2_1_Base_Registry_report.md) |
| P2-02 `feat(parsers): add parser errors, metadata and log line` | `3267d7a` | [2.1](Phase2_1_Base_Registry_report.md) |
| P2-03 to P2-09 `feat(parsers): complete phase 2 m1` (one commit, tagged P2-09) | `42a5b33` | [2.1](Phase2_1_Base_Registry_report.md) · [2.2](Phase2_2_SVG_Parser_report.md) · [2.3](Phase2_3_Integration_report.md) |

Commit `42a5b33` bundles seven tasks (SVG, Markdown, PDF, HTML, website, registry and route) in 16 files, which departs from the project rule of one objective per commit.

---

## Status: Complete in code ✅

All nine Phase 2 tasks are implemented. The offline parser tests pass; the route tests were not run for this report. Phase 3 can start from `parse()` and the metadata contract above.
