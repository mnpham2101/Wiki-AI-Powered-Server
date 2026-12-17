# TASK-201 Breakdown — AUTOSAR PDF Parser

# Introduction

## What TASK-201 is

TASK-201 is the **first stage of the ingestion pipeline**: it reads one local
AUTOSAR PDF and produces a single faithful Markdown document, plus a
PlantUML and an SVG rendering of every diagram. Everything downstream (the
chunker in TASK-201-a, embedding in TASK-301, retrieval in TASK-302) works on
that Markdown, so this task decides how much of the specification survives
into the knowledge base.

```
AUTOSAR PDF → [ TASK-201: version · scope · diagrams · sections · tables → Markdown ] → chunker (201-a) → vector store (301)
```

The diagram below shows the whole pipeline; TASK-201 is the orange "AUTOSAR PDF parser" box in stage 2.

![Ingestion pipeline: TASK-201 is the AUTOSAR PDF parser box, its Markdown output feeds the chunker built in TASK-201-a](../../assets/task-202-ingestion-pipeline.svg)

AUTOSAR specifications are hard input: 13 to 200 pages of normative text
with numbered requirements (`[CP_RS_...]`), nested tables, and UML-style
figures drawn as vector graphics. A plain text dump would flatten the
tables, drop the figures and scramble the reading order.

## What it delivers

- `build_markdown(doc)`: the single public entry point returning the whole
  document as Markdown, in document order.
- Building blocks it is made of: `extract_version`, `extract_scope`,
  `extract_diagrams`, `diagram_to_plantuml`, `diagram_to_svg`,
  `extract_sections` and `extract_tables`, one per subtask below.
- A CLI (`python -m app.parsers.autosar_pdf`) to run and inspect the result
  by hand.

## What it does not do

Chunking (TASK-201-a), embedding and storage (TASK-301), and any
summarising or rewording of the content. See *Out of scope* below.

# Why a local PDF parser

The PDF is parsed on the machine with `pymupdf`, not sent to an LLM or a
hosted document-understanding API. Reasons, in order of weight:

- **Tokens and cost.** Sending a PDF to an LLM bills every page as input, and
  a page that is also rendered as an image costs more again. Measured on the
  sample documents with the chunker's `chars / 4` token estimate:

  | Sample PDF | Pages | Extracted text | ≈ tokens to read once |
  | --- | --- | --- | --- |
  | `AUTOSAR_CP_RS_I2CDriver.pdf` | 13 | 13.7k chars | ≈ 3.4k |
  | `AUTOSAR_CP_RS_ADCDriver.pdf` | 25 | 37.0k chars | ≈ 9.2k |
  | `AUTOSAR_AP_EXP_SWArchitecture.pdf` | 198 | 357.9k chars | ≈ 89k |

  An LLM would have to read that input and then write the Markdown back out,
  roughly doubling it, and repeat it on every re-upload. Local parsing costs
  no tokens and no network calls at all; the LLM is spent later, on answering
  questions over retrieved chunks.
- **Faithfulness.** The requirement is verbatim content. A model may reword,
  merge or skip a requirement without saying so; a parser can only return
  what the PDF contains, and `verify_coverage` can prove it.
- **Determinism.** The same PDF always gives the same Markdown, so chunk IDs
  stay stable and re-ingesting overwrites instead of duplicating.
- **Offline and confidential.** The README positions the tool as
  offline-friendly, and project specifications should not leave the machine
  just to be parsed.
- **Speed and scale.** Parsing 198 pages is local file work, not a queue of
  rate-limited API calls.
- **What an LLM cannot do here anyway.** The diagrams are vector drawings;
  the PlantUML is rebuilt from the exact shapes and text, which is geometry,
  not vision.

Trade-off: layout heuristics are needed (headings from the outline, tables
from `find_tables`, diagrams from drawing clusters), and scanned PDFs without
a text layer are unsupported. An LLM is not used as a fallback in this task.

# Subtasks

Optimized/unambiguous prompt this breakdown implements: `.claude/PROMPT-TASK-201.md`
(local-only prompt record, not tracked in this repo).

Package: `backend/app/parsers/autosar_pdf/`. Library: `pymupdf` (layout-aware:
fonts, positions, outline/TOC, vector drawings — needed for headings, bullets,
diagram bounding boxes and SVG export; plain `pypdf` text extraction can't
provide any of that).

Each subtask = one objective = one or more public utility functions, backed
by concise, single-purpose private helpers in `_helpers.py`.

## ✅ [x] Subtask 1 — Version / release extraction

**Objective:** read the release/version and document identity off the cover
page, faithfully, and return it as structured data.

- `extract_version(doc) -> VersionInfo` (public, `version.py`)
  - Reads `Part of Standard Release`, `Document Identification No`,
    `Document Status`, `Document Title`, `Part of AUTOSAR Standard` from the
    cover-page label/value table.
- Helper: `_helpers.extract_cover_fields(page0_text) -> dict[str, str]` —
  generic label→value parser for the AUTOSAR cover-page table layout (shared
  with Subtask 2, which also needs `Document Title`).

## ✅ [x] Subtask 2 — Scope section + entity name(s)

**Objective:** locate the Scope section, return its verbatim text, and
extract the literal entity name(s) the document is about.

- `extract_scope(doc) -> ScopeInfo` (public, `scope.py`)
  - Finds the `Scope`/`Scope of Document` outline entry, extracts its
    verbatim text (via Subtask 4's section-slicing helper), and returns
    `entities: list[str]`.
- Helpers (`scope.py`, private):
  - `_entities_from_sentence(scope_text) -> list[str]` — regex over
    `specifies requirements on (the )?X` / `applies to (the )?X`.
  - `_entities_from_title(title, already_found) -> list[str]` — scans
    `Document Title` for known AUTOSAR domain-suffix words (`Driver`,
    `Platform`, `Architecture`, `Module`, `Manager`, `Interface`, `Cluster`,
    `Stack`); a suffix word already contained in an entity from
    `_entities_from_sentence` is dropped, otherwise it's added lower-cased as
    a standalone tag. Documented rule + rationale: see
    `.claude/PROMPT-TASK-201.md` ("Entity extraction rule").
- **Verified against samples:**
  `AUTOSAR_CP_RS_I2CDriver.pdf` → `["I2C Driver module"]`;
  `AUTOSAR_CP_RS_ADCDriver.pdf` → `["module ADC Driver"]`;
  `AUTOSAR_AP_EXP_SWArchitecture.pdf` → `["AUTOSAR Adaptive Platform",
  "architecture"]`.

## ✅ [x] Subtask 3 — Diagram extraction (ID, PlantUML, SVG)

**Objective:** find every `Figure <id>: <caption>` diagram, and produce two
faithful representations of it. The PlantUML must depict the *same diagram* as
the PDF — its elements, connections, notes and text — plus the figure ID and
caption, not a placeholder.

- `extract_diagrams(doc) -> list[DiagramInfo]` (public, `diagrams.py`)
  — 3a: diagram ID + verbatim caption + page + bounding box.
- `diagram_to_plantuml(doc, diagram) -> str` (public, `diagrams.py`)
  — 3b: PlantUML rebuilt from the diagram's vector shapes and text.
  - `caption Figure <id>: <caption>` (rendered under the diagram, as in the
    PDF) and `' Diagram-ID: <id>` / `' Source: PDF page N` comments.
  - Class/component/deployment/use-case diagrams: one node per drawn box or
    ellipse (`rectangle`/`component`/`node`/`usecase`/`actor`), nested when
    the PDF nests them, filled with the PDF's colour, labelled with its exact
    text lines (compartment dividers → `----`); one edge per connector with
    line style (solid/dashed), head type (open, hollow/filled triangle,
    diamond), label and end multiplicities; leftover text → `note`.
  - Sequence diagrams (dashed lifelines): `participant`s, `create`,
    `activate`/`deactivate`, messages (sync/async/return/self/found/lost),
    `opt`/`loop`/`alt`/`ref` fragments, `destroy`, in top-to-bottom order.
  - Text drawn with a Type3 font that has no Unicode map (control codes only)
    cannot be read from the PDF; it is kept as a marked
    `[text not extractable ...]` note rather than dropped or guessed.
- `diagram_to_svg(doc, diagram) -> str` (public, `diagrams.py`)
  — 3c: vector-faithful SVG crop of the diagram's page region (same
  paths/text as the source, not re-rendered/rasterized).
- Helpers (private):
  - `diagrams._diagram_bbox(page, caption_rect)` — clusters the vector
    drawings directly above the caption (stopping at body-font prose), then
    absorbs touching labels.
  - `diagrams._crop_to_svg(doc, page_number, bbox)` — `show_pdf_page(...,
    clip=bbox)` into a fresh page, then `get_svg_image()`.
  - `_scene.py` — primitives → nodes/containment/edges/labels (dash
    merging, T-junction "bus" nets, arrow-head detection, 3-D node faces).
  - `_sequence.py` — lifelines/messages/fragments for sequence diagrams.
  - `plantuml_builder.py` — emits/escapes PlantUML text.
- **Verified:** all 154 figures of `AUTOSAR_AP_EXP_SWArchitecture.pdf`
  render in PlantUML without syntax errors, and every extractable text line
  inside every figure appears in its PlantUML (0 of 4668 missing). Layout is
  computed by PlantUML, so positions differ from the PDF; content matches.

## ✅ [x] Subtask 4 — Per-section text extraction

**Objective:** extract verbatim text for every section, structured (not a
single flattened blob), with page furniture stripped.

- `extract_sections(doc) -> list[Section]` (public, `sections.py`)
  - Uses `doc.get_toc()` as the ground truth for section boundaries (number,
    heading, level, start page).
  - Each `Section.blocks` is a list of `(kind, text)` pairs, `kind` in
    `{"paragraph", "bullet"}`, preserving structure without altering wording.
  - Subtask 6 extends the kinds with `diagram` (a block carrying the
    `DiagramInfo` of Subtask 3), placed at the diagram's position in reading
    order; text blocks lying inside a diagram's bbox are dropped from the
    paragraph stream (that text lives in the diagram's SVG/PlantUML), while
    the `Figure N:` caption paragraph stays.
- Helpers (`sections.py`, private):
  - `_heading_anchor(page, heading_title) -> Point` — vertical position of a
    heading via `page.search_for`.
  - `_slice_text_blocks(doc, start, end) -> list[block]` — collects text
    blocks between two `(page, y)` anchors, spanning full pages in between.
  - `_is_bullet_line(spans) -> bool` — detects the `CMSY10 '•'` bullet glyph
    span (or a literal `-`/`·` lead character) starting a line.
  - `_strip_running_furniture(blocks, title, doc_id_line) -> list[block]` —
    drops the repeated header (document title + release line) and footer
    (`N of M`, `Document ID ...`) blocks present on every page.

## ✅ [x] Subtask 5 — Table block extraction

**Objective:** add a `table` block kind to the structured section output, so
tables keep their row/column structure instead of being flattened into
`paragraph` blocks (which loses header-to-cell meaning and makes correct
table chunking impossible downstream).

- `extract_tables(page) -> list[TableInfo]` (public, `tables.py`)
  - Wraps `page.find_tables()`; returns for each table: bounding box, header
    row, body rows (`list[list[str]]`), page number, and the verbatim
    `Table <id>: <caption>` caption when one is adjacent.
- Integration with Subtask 4 (`sections.py`):
  - `Section.blocks` kinds extend from `{"paragraph", "bullet"}` to
    `{"paragraph", "bullet", "table"}`; a `table` block carries a `TableInfo`
    instead of a text string.
  - Text blocks whose bbox falls inside a table bbox are dropped from the
    paragraph/bullet stream, so table content is not emitted twice.
- Helpers (`tables.py`, private):
  - `_find_tables(page) -> list[Table]` — calls `find_tables()`, discards
    false positives (single-cell, single-row, or layout-only grids).
  - `_table_header(table) -> list[str]` — first row as header; empty header
    cells filled from the merged cell above where the table has a spanning
    header.
  - `_clean_cell(text) -> str` — normalizes intra-cell line breaks to spaces
    and escapes `|`, without altering wording.
  - `_table_caption(page, table_rect) -> str | None` — regex over
    `Table\s+(\d+(?:\.\d+)*)\s*:\s*(...)` in the text block nearest above
    or below the table bbox.
  - `_merge_split_tables(tables) -> list[Table]` — joins a table continued
    across a page break when the next page's first table repeats the header
    row or has the same column count and directly follows the previous one.
- **Constraints:** verbatim cell text only (no summarizing or reordering);
  rows and columns in source order; header row kept as its own field so a
  downstream chunker can repeat it on every row-split chunk.
- **Not in this subtask:** chunking of tables, OCR of image-based tables, and
  table reconstruction from vector drawings when `find_tables()` finds no grid.

## ✅ [x] Subtask 6 — Markdown construction

**Objective:** assemble one Markdown document from Subtasks 1–5's output, in
document order, with no added/summarized/reordered content.

- `build_markdown(doc) -> str` (public, `markdown_builder.py`)
  - `# <Document Title>` + version/status metadata line (Subtask 1)
  - `## Scope` + verbatim scope text + entity list (Subtask 2)
  - One heading + body per `Section` in outline order (Subtask 4). Every
    diagram (Subtask 3) appears exactly once, at its position in the section
    that contains it (`diagram` blocks): an image reference to the exported
    SVG plus a fenced ` ```plantuml ` block; `table` blocks (Subtask 5)
    rendered as pipe tables.
- Helpers (`markdown_builder.py`, private):
  - `_heading_markdown(level, number, title) -> str` — `#`-repeat for level.
  - `_blocks_to_markdown(doc, blocks, svg_paths) -> str` — paragraph vs.
    `- ` bullet line rendering from Subtask 4's structured blocks; dispatches
    `table` blocks to `_table_markdown` and `diagram` blocks to
    `_diagram_markdown`.
  - `_table_markdown(table) -> str` — caption line + GFM pipe table (header
    row, separator, body rows) from Subtask 5's `TableInfo`.
  - `_diagram_markdown(doc, diagram, svg_relpath) -> str` — image reference
    (or a `[Figure N - SVG not exported]` note) + fenced plantuml block.

## Out of scope (per original request)

- Fetching/downloading PDFs from a URL — input is always a local path.
- Any summarization, paraphrasing, or reordering of extracted content.
- Pixel-exact diagram layout in PlantUML (PlantUML lays diagrams out itself;
  the SVG crop is the pixel-faithful representation).

## Manual verification

Run against the 3 sample PDFs in `tmp/` (not committed — `.gitignore`d) via:

```
python Workshop-Hackathon/backend/app/parsers/autosar_pdf/__main__.py <pdf-path> <output-dir>
```
