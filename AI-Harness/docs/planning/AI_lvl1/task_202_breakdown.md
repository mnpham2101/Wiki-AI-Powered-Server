# TASK-202 Breakdown — Multi-Modal Ingestion Pipeline

**Task list entry:** Build the Multi-Modal Ingestion Pipeline (Text & Table
Parser) (Pham Ngoc Minh, 10/09–12/09/2026, deliverable: *Ingestion Engine
Module*). Test coverage of the parsers is TASK-203; this task ships the
pipeline and its own unit tests.

# Introduction

## What TASK-202 is

TASK-202 is the **front door of the RAG system**: one function that takes any
supported raw document and returns retrieval-ready chunks. Today the pieces
exist but are not connected, and each one covers only part of the input space:

| Piece | Task | Handles | Output |
| --- | --- | --- | --- |
| AUTOSAR PDF parser (`app/parsers/autosar_pdf`) | 201 | AUTOSAR PDFs only | Markdown |
| Markdown chunker (`app/chunking`) | 201-a | Markdown only | `Chunk[]` |
| Vector store (`app/vectorstore`) | 301 | `Chunk[]` | vectors in Qdrant |

Users will upload more than AUTOSAR PDFs: project requirement and design
documents as Word files, PDFs from other sources, Markdown and text notes
(the README lists PDF, DOCX, TXT and MD). TASK-202 adds the missing layer:

```
raw file → [ TASK-202: detect → parse → normalise → chunk → tag → verify ] → IngestionResult → TASK-301
```

## Why "multi-modal"

A document mixes **modalities** — prose, tables and diagrams — and each needs
different handling to stay searchable. A table flattened into a paragraph
loses its row/column meaning; a diagram embedded as prose is noise. The
pipeline therefore keeps the modality of every piece of content from parsing
through to the stored chunk (`chunk_type` = `text` | `table` | `diagram`).

The task title covers **text and tables**. Diagrams are already solved for
AUTOSAR PDFs by TASK-201 (PlantUML + SVG) and flow through unchanged; the new
Word/PDF/Markdown parsers do not attempt diagram extraction (see *Out of
scope*).

## What it delivers

- `ingest_document(path, workspace_id, process_id) -> IngestionResult`, the
  single entry point that TASK-303 (upload API) and TASK-401 (end-to-end) call.
- Three new parsers (generic PDF, DOCX, Markdown/text) behind one parser
  interface, plus an adapter for the existing AUTOSAR PDF parser.
- A CLI to ingest a file and inspect the chunks without the API.

## What it does not do

Embedding and storage (TASK-301), retrieval (TASK-302), HTTP endpoints
(TASK-303/402), and the formal parser test report (TASK-203).

# Concept

![Multi-Modal Ingestion Pipeline: raw file, detect and route, parse by format, canonical Markdown, chunk by type, tag and verify, hand off to TASK-301](../../assets/task-202-ingestion-pipeline.svg)

Read the diagram left to right. Each stage has one job and one output that the
next stage can rely on.

## 1. Detect and route

The file's format decides which parser runs. Detection uses the extension
**and** the first bytes (`%PDF-` for PDF, a `PK` zip header with a
`word/document.xml` entry for DOCX), because a renamed file must not be
mis-parsed. A PDF is then probed for the AUTOSAR cover page (`Document
Identification No`); a match routes to the specialised TASK-201 parser,
anything else to the generic PDF parser. An unsupported, empty or corrupt file
raises `IngestionError` with a reason. It is never skipped silently, so the
upload API can show the user why.

## 2. Parse by format

Each parser reads one format and emits Markdown; parsers know nothing about
chunking.

- **AUTOSAR PDF** — the TASK-201 `build_markdown`: sections, requirement
  units, tables and diagrams, faithful to the source.
- **Generic PDF** — PyMuPDF text blocks. Headings are inferred from font size
  relative to body text (the same signal AUTOSAR parsing uses, without the
  AUTOSAR-specific outline); tables come from `page.find_tables()` and are
  written as pipe tables, with their text removed from the surrounding prose
  so it is not indexed twice.
- **DOCX** — `python-docx` walked in **body order**, so a table stays where the
  author put it. `Heading N` styles become `#` levels, list styles become
  bullets, tables become pipe tables. Merged cells are repeated into each
  spanned cell so every row keeps its full context.
- **Markdown / text** — read as UTF-8 and passed through. Plain text has no
  headings, so it gets a single section titled after the file name.

## 3. Normalise to canonical Markdown

Every parser converges on **one contract**: the Markdown format TASK-201
already produces and the chunker already reads. This is the central design
choice: adding a new format later means writing one parser, and the chunker,
the store and the tests never change. The contract is:

- a `#` title, then a `*Release <r> - <status> - Document ID <id>*` line;
- numbered/unnumbered `#…` headings for structure;
- GFM pipe tables (with an optional `Table N:` caption above);
- for AUTOSAR only, `![Figure N](…)` + a fenced PlantUML block.

Non-AUTOSAR files have no release or document ID, so the pipeline **synthesises**
them: the ID is a short hash of the file content. This matters because
`chunk_id` is `<document_id>:<index>` and the chunker falls back to `doc`
when the ID is missing, so two documents would collide in the vector store.
Hashing the *content* (not the name) also makes re-uploading an unchanged file
idempotent.

## 4. Chunk by type

The TASK-201-a chunker splits by heading, then by content type: text targets
300–500 tokens with ~12% overlap, a table stays whole (or is split into row
groups that each repeat the header), a diagram becomes one chunk with its
caption and PlantUML. Every chunk carries its heading path so a small fragment
still says where it came from. TASK-202 calls it as-is.

## 5. Tag and verify

**Tag:** the chunker's `Chunk` describes the *document*; the pipeline adds the
*ownership*: `workspace_id`, `process_id`, `source_filename`, detected
`format`. Retrieval later filters and cites on these fields.

**Verify:** `verify_coverage` (TASK-201-a) checks that every non-heading line
of the Markdown appears in some chunk. The pipeline runs it on every ingest
and fails the ingest on a gap, so "no text or table is lost" is checked at
ingest time and not only in tests. A second check warns when the parser wrote
tables but no `table` chunk exists.

## Key concepts

| Term | Meaning here |
| --- | --- |
| Modality | The kind of content: text, table, diagram. Kept as `chunk_type`. |
| Canonical Markdown | The single intermediate format all parsers emit and the chunker reads. |
| Route | Choosing the parser from detected format, not from the file name alone. |
| Verbatim | Content is sliced from the source, never summarised or reworded. |
| Idempotent ingest | Same file in twice gives the same `document_id` and `chunk_id`s, so TASK-301 overwrites instead of duplicating. |
| Synthetic document ID | Content hash standing in for the AUTOSAR *Document ID* on other files. |

# Design decisions

- **Markdown as the seam.** Parsers and chunker meet at Markdown text only;
  no shared in-memory model beyond `ParsedDocument`.
- **Parser registry.** `PARSERS: dict[DocFormat, Parser]`; the orchestrator
  looks up, never branches on format.
- **Reuse, don't fork.** The AUTOSAR path is an adapter over TASK-201; the
  chunker is called unchanged. If the chunker needs a change (for example
  carrying the tags), it is a separate `feat`/`refactor` commit.
- **Tags live on `Chunk`.** `workspace_id`, `process_id`, `source_filename`
  and `source_format` were added to `Chunk` (empty when chunking bare
  Markdown), so the TASK-301 payload is self-contained.
- **Fail loudly.** Unsupported format, unreadable file, empty extraction and
  coverage gaps raise `IngestionError`; low-confidence results (for example a
  scanned PDF with no text layer) are reported in `warnings` rather than
  returning an empty success.
- **No new dependency.** `pymupdf` and `python-docx` are already in
  `requirements.txt`.

Package: `backend/app/ingestion/` (new; imports `parsers` and `chunking`,
imported by the future upload API).

# Subtasks

Each subtask = one objective = one commit (`Task-ID: TASK-202`), tests
alongside.

## ✅ [x] Subtask 1 — Contracts and format detection

**Objective:** define the shared types and choose the parser for a file.

- `models.py`: `DocFormat` (`AUTOSAR_PDF`, `PDF`, `DOCX`, `MARKDOWN`, `TEXT`),
  `ParsedDocument` (`markdown`, `format`, `title`, `table_count`, `warnings`),
  `IngestionResult` (`document_id`, `format`, `chunks`, `counts_by_type`,
  `warnings`), `IngestionError`.
- `detect_format(path) -> DocFormat` (public, `detect.py`): extension plus
  magic bytes plus AUTOSAR cover probe (`_looks_like_autosar_cover`,
  `_sniff_magic`).
- `IngestionConfig`: `max_file_bytes`, `chunking` (a `ChunkConfig`) and
  `asset_dir` (where AUTOSAR diagram SVGs are exported; `None` = not exported).
- Guards: max file size, empty file, extension/content mismatch, encrypted or
  corrupt PDF.

## ✅ [x] Subtask 2 — Markdown and text reader

**Objective:** the simplest parser, which also fixes the canonical header.

- `read_markdown(path) -> ParsedDocument`, `read_text(path)`
  (`parsers/plain.py`): UTF-8 with a fallback decode, normalised newlines.
- `_ensure_header(markdown, title, document_id)` (shared, `canonical.py`):
  adds the `#` title and `*Release … Document ID …*` line when missing, and
  never duplicates an existing one.
- `_content_hash(bytes) -> str`: the synthetic document ID.

## ✅ [x] Subtask 3 — DOCX parser

**Objective:** Word to canonical Markdown with headings and tables in place.

- `parse_docx(path) -> ParsedDocument` (`parsers/docx.py`).
- `Title` becomes `# Title`; `Heading N` becomes `#` x (N+1), because the
  title owns the single `#`.
- Helpers (private): `_iter_body(doc)` (paragraphs and tables in document
  order), `_heading_level(style_name)`, `_table_to_markdown(table)` (merged
  cells repeated; pipes escaped, line breaks collapsed), `_is_list_item(para)`;
  the pipe-table rendering is shared with the PDF parser in
  `parsers/_table.py`.
- Empty paragraphs dropped; header/footer text ignored; images and nested
  tables reported in `warnings`.

## ✅ [x] Subtask 4 — Generic PDF parser

**Objective:** non-AUTOSAR PDFs to canonical Markdown.

- `parse_pdf(path) -> ParsedDocument` (`parsers/pdf.py`).
- Helpers (private): `_heading_levels` (font sizes at least 1.15x the most
  common size, largest first), `_title_block` (a unique largest first heading
  becomes the `#` title), `_page_blocks` (`find_tables`, with text inside a
  table's box left out of the prose), `_strip_running_furniture` (edge-band
  blocks repeating on 60% of pages, digits masked, so page numbers go too;
  skipped under 3 pages).
- No text layer on any page adds a `warnings` entry (`"no text layer — OCR
  not supported"`) and raises if the whole file is empty.

## ✅ [x] Subtask 5 — AUTOSAR adapter and orchestrator

**Objective:** one entry point over all parsers.

- `parse_autosar_pdf(path) -> ParsedDocument` (adapter over
  `extract_*` + `build_markdown`; keeps the diagram SVG/PlantUML output).
- `ingest_document(path, workspace_id, process_id, config=None) ->
  IngestionResult` (public, `pipeline.py`): detect → registry lookup → parse →
  `chunk_markdown` → tag → verify.
- Workspace and process IDs are validated against `[A-Za-z0-9_-]` (same rule
  as the README's path-safety note).
- Decision taken: `Chunk` gained `workspace_id`, `process_id`,
  `source_filename` and `source_format` (a small change to TASK-201-a's
  `models.py`); TASK-301 can store them as payload without a merge step.
  Confirm with the TASK-301 owner.
- `PARSERS` is the format registry; a parser crash surfaces as
  `IngestionError`. `process_id` may contain `.` (ASPICE ids such as `SWE.1`);
  `workspace_id` may not.

## ✅ [x] Subtask 6 — Verification and CLI

**Objective:** prove no content is lost, and let a person inspect results.

- `_verify_ingest(path, parsed, markdown, chunks)`: `verify_coverage` fails
  the ingest with the missing lines; tables parsed but not chunked add a
  warning.
- `python -m app.ingestion <file> [--workspace demo] [--process SWE.1]
  [--out chunks.jsonl]` (run from `backend/`): prints format, counts per
  `chunk_type`, warnings and token-size stats. `--assets <dir>` exports
  AUTOSAR diagram SVGs.

## ✅ [x] Subtask 7 — Tests

**Objective:** verify behaviour without network access.

- Done alongside each subtask, 61 tests in total. Unit tests in
  `backend/tests/ingestion/` on small generated fixtures (DOCX
  built with `python-docx`, PDF built with PyMuPDF, hand-written Markdown):
  detection by magic bytes with a wrong extension; heading and table order
  preserved; merged cells; identical content gives the identical
  `document_id`; corrupt and empty files raise; tag validation rejects
  `../x`; the AUTOSAR sample PDFs route to the specialised parser (skipped
  when `tmp/` is unavailable).
- Larger parser accuracy and the loss report belong to TASK-203.

# Out of scope

- Diagram extraction from DOCX/generic PDF (images, Visio, screenshots); those
  files ingest their text and tables, and diagrams are noted in `warnings`.
- OCR for scanned PDFs.
- Embedding, storage, retrieval (TASK-301/302); upload endpoint (TASK-303).
- Legacy `.doc` and other formats (`.pptx`, `.xlsx`).
- Tuning chunk sizes for non-AUTOSAR documents.

# Suggested order and commits

1 → 2 → 3 → 4 (parsers are independent; 3 and 4 can be parallel) → 5 → 6 → 7,
with each subtask's tests in its own commit or the same commit. Per
[.claude/commit-template.md](../../.claude/commit-template.md): document changes
first, then one subtask per commit, all with `Task-ID: TASK-202`.
