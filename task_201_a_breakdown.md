# TASK-201-a Breakdown — Markdown Chunker

# Introduction

## What TASK-201-a is

TASK-201-a is the **second stage of the ingestion pipeline**: it takes the
Markdown that TASK-201 produced for one AUTOSAR PDF and cuts it into
**chunks**, the units that are embedded, stored and later retrieved as
evidence for an answer.

```
AUTOSAR PDF → Markdown (201) → [ TASK-201-a: split by heading, then by type ] → Chunk[] → embed & store (301) → search (302)
```

It reads Markdown text only, never the PDF, so it also serves any future
parser that emits the same Markdown (see TASK-202).

## What it delivers

- `chunk_markdown(markdown) -> list[Chunk]`, the single public entry point.
- Each `Chunk` is a verbatim slice of the document plus what retrieval and
  citation need: chunk type, heading path, section number, requirement IDs,
  document metadata and links to neighbouring chunks.
- A CLI with a coverage check proving no content line was lost.

## What it does not do

Embedding, vector storage, retrieval and reranking (TASK-301/302), and
choosing the final size parameters. See *Out of scope* below.

# Why chunking is needed

A specification cannot be indexed or fed to a model as one piece. Chunking
exists because of four constraints:

- **Embedding limits and precision.** An embedding model reads a bounded
  input (`text-embedding-3-small` accepts 8,191 tokens), and one vector
  summarises whatever it is given. A whole 198-page document (≈ 89k tokens
  with the `chars / 4` estimate, see TASK-201) does not fit, and even a
  fitting 10-page section becomes one blurred vector that matches everything
  loosely and nothing well. A chunk about one requirement produces a vector
  that matches a question about that requirement.
- **Answer cost and quality.** The RAG engine puts the top-k chunks (k = 4 in
  the WBS) into the prompt. Four chunks of about 400 tokens are ≈ 1.6k tokens
  of evidence; sending the whole document per question would cost ≈ 89k
  tokens each time, exceed many context windows, and bury the relevant
  passage. Chunks keep the prompt small and focused, so the LLM spends
  tokens on answering, not on reading.
- **Citations.** The UI must show where an answer came from (TASK-404). A
  chunk that knows its heading path (`Doc > 4 > 4.2`), section number and
  requirement IDs can be cited precisely; a blob cannot.
- **Content types break under naive splitting.** Cutting every N characters
  would slice a requirement in half, separate a table row from its header,
  or split a figure from its caption. That is why this module splits by
  structure first and then by type (text, table, diagram), each with its own
  sizing rule.

Size is a trade-off, not a constant: too small loses the context that makes a
sentence meaningful, too large dilutes the match. Hence the 300–500 token
target for text, the overlap only where a cut is arbitrary, and the
configurable `ChunkConfig` to tune against a real question set later.

# Subtasks

Consumes the Markdown that TASK-201 Subtask 6 (`build_markdown`) produces for
one AUTOSAR PDF, and returns a list of retrieval-ready chunks. See
[task_201_breakdown.md](task_201_breakdown.md) for the input format.

Package: `backend/app/chunking/` (new module, independent of `autosar_pdf`; it
reads Markdown text only, never the PDF). No new dependency: token counting is
a pluggable callable, defaulting to a `chars / 4` estimate.

Each subtask = one objective = one or more public functions, backed by
concise, single-purpose private helpers in `_helpers.py`.

## Design decisions

- **Two axes, in order:** (1) split by *structure* (headings), then (2) split
  each section's body by *type* (`text` | `table` | `diagram`). Each type has
  its own sizing rule; types never merge into each other.
- **Sweet spot:** text targets 300–500 tokens (hard max 800, since AUTOSAR
  text is dense and normative); all sizes are `ChunkConfig` fields, to be
  tuned against a question set rather than fixed.
- **Overlap only where a cut is arbitrary:** ~12% overlap when one section's
  text is split by size. Heading-aligned chunks, tables and diagrams get none.
- **Context travels with every chunk:** the heading path (`Doc > 4 > 4.2`)
  is prefixed to the embedded text and stored as metadata.
- **Nothing is summarized or reworded.** Chunk text is a verbatim slice of the
  Markdown; every non-heading line of the input appears in at least one chunk.

## ✅ [x] Subtask 1 — Structural split

**Objective:** cut the Markdown into sections along its headings and capture
document-level metadata.

- `split_by_structure(markdown) -> tuple[DocMeta, list[MdSection]]`
  (public, `structure.py`)
  - `DocMeta`: `title` (the `#` heading), `release` / `status` / `document_id`
    (parsed from the `*Release R25-11 - published - Document ID 1100*` line),
    `entities` (the `Entities:` line under `## Scope`).
  - `MdSection`: `level`, `number`, `title`, `heading_path` (titles of all
    ancestors + self, numbers included), `body` (Markdown between this
    heading and the next).
- Helpers (private):
  - `_iter_lines_outside_fences(markdown)` — ignores `#` lines inside
    fenced code (PlantUML blocks contain `'` and `#` characters).
  - `_parse_version_line(line) -> dict` — inverse of `_version_line` in
    `markdown_builder.py`.
  - `_update_heading_stack(stack, level, label) -> list[str]` — maintains the
    ancestor path when levels jump or go back up.
- Empty sections (a heading immediately followed by another) are kept in the
  path but emit no chunk.

## ✅ [x] Subtask 2 — Typed block segmentation

**Objective:** split one section body into an ordered list of typed blocks so
tables and diagrams are never chunked as prose.

- `segment_blocks(body) -> list[Block]` (public, `blocks.py`);
  `Block.kind` in `{"text", "table", "diagram"}`.
  - **table** — a GFM pipe table (header row + `---` separator + rows) with
    its optional caption line (`Table N: ...`) directly above; parsed into
    `caption`, `header`, `rows`.
  - **diagram** — the `![Figure N](path)` line (or `[Figure N - SVG not
    exported]` note) + the fenced ` ```plantuml ` block, plus the `Figure N:
    caption` paragraph that follows, if any; parsed into `figure_id`,
    `caption`, `svg_path`, `plantuml`.
  - **text** — everything else, kept as ordered units: paragraph, bullet
    list (lead-in sentence stays with its bullets), or **requirement unit**
    (`[CP_RS_..] Title ⌈ ... ⌋`, including the key/value tables inside it,
    which are part of the requirement and therefore not separate `table`
    blocks).
- Helpers (private): `_is_table_start`, `_parse_pipe_table`,
  `_parse_diagram`, `_group_bullets`, `_group_requirement`.

## ✅ [x] Subtask 3 — Type-specific chunking

**Objective:** turn each block type into chunks using that type's sizing rule.

- `chunk_text_units(units, config, count_tokens) -> list[TextPiece]`
  (public, `splitters.py`; `TextPiece` = `text` + `overlap_chars`)
  - Greedy packing of units up to `target_tokens`; a unit is never cut unless
    it alone exceeds `max_tokens`, then split at sentence boundaries, then at
    word boundaries.
  - When a section yields more than one chunk, each chunk after the first is
    prefixed with the trailing `overlap_ratio` of the previous one (whole
    units where possible, else a word-aligned tail). A requirement is never
    quoted partially, so a requirement-ending chunk gets no overlap.
- `chunk_table(table, config, count_tokens) -> list[str]` (public,
  `splitters.py`) — whole table if it fits `max_tokens`, otherwise row groups
  with the caption and header row repeated on every chunk; no overlap.
- `chunk_diagram(diagram, config, count_tokens) -> tuple[str, dict]`
  (public, `splitters.py`) — one chunk: `Figure N: caption` + PlantUML source
  when it fits `max_diagram_tokens`; caption only (and
  `plantuml_truncated=True`) otherwise. The full PlantUML and SVG path always
  go in metadata, so nothing is lost.
- `ChunkConfig` and the `Chunk` record live in `models.py`.
- Helpers (private): `_split_oversized` (blank line → line → sentence → word →
  characters), `_pack`, `_overlap_prefix`, `_tail_for_overlap`, `_row_groups`.

## ✅ [x] Subtask 4 — Chunk assembly and metadata

**Objective:** run Subtasks 1–3 end to end and emit uniform `Chunk` records.

- `chunk_markdown(markdown, config=None, count_tokens=None) -> list[Chunk]`
  (public, `chunker.py`)
- `Chunk`: `chunk_id` (`<document_id>:<index:04d>`), `chunk_type`, `text`,
  `embedding_text` (heading path + text), `heading_path`, `section_number`,
  `doc_id`, `document_title`, `release`, `status`, `entities`,
  `chunk_index`, `token_count`, `requirement_ids`, `caption`, `figure_id`,
  `table_id`, `svg_path`, `plantuml`, `plantuml_truncated`, `merged_headings`,
  `related_chunk_ids` (the
  neighbouring text chunks of a table/diagram in the same section, so an
  answer can pull in surrounding context), `overlap_chars`.
- `ChunkConfig`: `target_tokens=400`, `max_tokens=800`, `min_tokens=100`,
  `overlap_ratio=0.12`, `max_table_tokens=800`, `max_diagram_tokens=1500`.
- `_merge_undersized` (private, `chunker.py`) merges a `text` chunk under
  `min_tokens` into the following `text` chunk if both share the same parent
  heading and the result stays within `target_tokens`; it never merges across
  tables/diagrams or parent boundaries. The folded-in headings are recorded in
  `Chunk.merged_headings`.
- Text pieces with no letters or digits (the PDF's expand/collapse widget
  glyphs, which reach the Markdown as lone `- ▽` / `- △` bullets) are dropped.
- Chunks are emitted in document order; `chunk_index` is contiguous.

## ✅ [x] Subtask 5 — CLI and verification

**Objective:** run the chunker from the command line and prove it loses no
content.

- `python -m app.chunking <markdown-file> [out.jsonl] [--verify]` (run from
  `backend/`) — writes one JSON object per chunk (JSON Lines), and prints
  counts per `chunk_type` and the min/median/max token size.
- `verify_coverage(markdown, chunks) -> list[str]` (public, `_verify.py`) —
  returns every non-heading Markdown line not carried by any chunk (expected:
  empty). A line cut by size splitting counts as carried when its sentences
  are; PlantUML/SVG kept only in diagram metadata counts as carried; the
  release line and glyph-only lines are skipped. Used by the tests and by the
  CLI (`--verify`, exit code 1 on missing lines).
- Unit tests (`backend/tests/chunking/`) cover each subtask on small
  fixtures, plus a coverage test on Markdown generated from the sample PDFs
  when `tmp/` is available.

## Out of scope

- Embedding, vector storage, retrieval and reranking (TASK-301/302).
- Semantic (embedding-similarity) boundary detection — structure is reliable
  for AUTOSAR documents, so it is not needed here.
- Tuning the size parameters — needs a question set and the embedding model
  chosen in Phase 3; the defaults are configurable starting points.
- Chunking from the PDF or from `Section` objects — this module reads
  Markdown only.
