# TASK-201 Breakdown — AUTOSAR PDF Parser

Optimized/unambiguous prompt this breakdown implements: `.claude/PROMPT-TASK-201.md`
(local-only prompt record, not tracked in this repo).

Package: `backend/app/parsers/autosar_pdf/`. Library: `pymupdf` (layout-aware:
fonts, positions, outline/TOC, vector drawings — needed for headings, bullets,
diagram bounding boxes and SVG export; plain `pypdf` text extraction can't
provide any of that).

Each subtask = one objective = one or more public utility functions, backed
by concise, single-purpose private helpers in `_helpers.py`.

## Subtask 1 — Version / release extraction

**Objective:** read the release/version and document identity off the cover
page, faithfully, and return it as structured data.

- `extract_version(doc) -> VersionInfo` (public, `version.py`)
  - Reads `Part of Standard Release`, `Document Identification No`,
    `Document Status`, `Document Title`, `Part of AUTOSAR Standard` from the
    cover-page label/value table.
- Helper: `_helpers.extract_cover_fields(page0_text) -> dict[str, str]` —
  generic label→value parser for the AUTOSAR cover-page table layout (shared
  with Subtask 2, which also needs `Document Title`).

## Subtask 2 — Scope section + entity name(s)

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

## Subtask 3 — Diagram extraction (ID, PlantUML, SVG)

**Objective:** find every `Figure <id>: <caption>` diagram, and produce two
faithful representations of it.

- `extract_diagrams(doc) -> list[DiagramInfo]` (public, `diagrams.py`)
  — 3a: diagram ID + verbatim caption + page + bounding box.
- `diagram_to_plantuml(diagram) -> str` (public, `diagrams.py`)
  — 3b: minimal PlantUML placeholder (`@startuml`/note/`@enduml`) carrying
  only the diagram's literal ID + caption. **Not** a shape reconstruction —
  see `.claude/PROMPT-TASK-201.md` ("Diagram fidelity") for why that's the
  faithful option here.
- `diagram_to_svg(doc, diagram) -> str` (public, `diagrams.py`)
  — 3c: vector-faithful SVG crop of the diagram's page region (same
  paths/text as the source, not re-rendered/rasterized).
- Helpers (`diagrams.py`, private):
  - `_find_captions(page_text) -> list[tuple[id, caption]]` — regex over
    `Figure\s+(\d+(?:\.\d+)*)\s*:\s*(...)`.
  - `_diagram_bbox(page, caption_rect) -> Rect` — bounds the diagram between
    the last long-text paragraph block above the caption and the caption
    itself, unioned with any vector drawings in that vertical band.
  - `_crop_to_svg(doc, page_number, bbox) -> str` — copies the clipped region
    into a fresh single-page PDF (`show_pdf_page(..., clip=bbox)`) and calls
    `get_svg_image()` on it, since `Page.get_svg_image()` itself has no
    `clip` argument in the installed pymupdf version (1.28.2).

## Subtask 4 — Per-section text extraction

**Objective:** extract verbatim text for every section, structured (not a
single flattened blob), with page furniture stripped.

- `extract_sections(doc) -> list[Section]` (public, `sections.py`)
  - Uses `doc.get_toc()` as the ground truth for section boundaries (number,
    heading, level, start page).
  - Each `Section.blocks` is a list of `(kind, text)` pairs, `kind` in
    `{"paragraph", "bullet"}`, preserving structure without altering wording.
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

## Subtask 5 — Table block extraction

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

## Subtask 6 — Markdown construction

**Objective:** assemble one Markdown document from Subtasks 1–5's output, in
document order, with no added/summarized/reordered content.

- `build_markdown(doc) -> str` (public, `markdown_builder.py`)
  - `# <Document Title>` + version/status metadata line (Subtask 1)
  - `## Scope` + verbatim scope text + entity list (Subtask 2)
  - One heading + body per `Section` in outline order (Subtask 4), diagrams
    referenced inline where their page falls within a section (Subtask 3):
    an image reference to the exported SVG plus a fenced ` ```plantuml ` block;
    `table` blocks (Subtask 5) rendered as pipe tables.
- Helpers (`markdown_builder.py`, private):
  - `_heading_markdown(level, number, title) -> str` — `#`-repeat for level.
  - `_blocks_to_markdown(blocks) -> str` — paragraph vs. `- ` bullet line
    rendering from Subtask 4's structured blocks; dispatches `table` blocks to
    `_table_markdown`.
  - `_table_markdown(table) -> str` — caption line + GFM pipe table (header
    row, separator, body rows) from Subtask 5's `TableInfo`.
  - `_diagram_markdown(diagram, svg_relpath) -> str` — image + plantuml block.

## Out of scope (per original request)

- Fetching/downloading PDFs from a URL — input is always a local path.
- Any summarization, paraphrasing, or reordering of extracted content.
- True diagram shape reconstruction into PlantUML (documented limitation,
  not attempted — would require a vision/semantic model, and would no longer
  be "faithful parsing").

## Manual verification

Run against the 3 sample PDFs in `tmp/` (not committed — `.gitignore`d) via:

```
python Workshop-Hackathon/backend/app/parsers/autosar_pdf/__main__.py <pdf-path> <output-dir>
```
