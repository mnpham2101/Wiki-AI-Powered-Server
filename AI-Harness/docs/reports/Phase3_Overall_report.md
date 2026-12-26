# Phase 3 — Splitting / Chunking with Multiple Strategies (Overall Report)

## Objective

Phase 3 turns parsed documents into **chunks**: small `Document` objects that Phase 4 will embed into Chroma. It adds the package `AI/ai_service/chunking/` with eight strategies, one dispatcher, and one route, `POST /ai/chunk`. It does **not** parse files and it does **not** embed or store anything, with one exception: the `semantic` strategy calls the embedding model to decide where to cut.

**Key deliverables:**
- Shared helpers: chunk metadata builder, plain-text splitter, segment cutter, log line, Chroma-safety check, and the regex patterns for images, tables, code fences and headings (`chunking/base.py`, `chunking/patterns.py`)
- Eight strategies, each in its own module, each returning chunks with the same metadata contract
- A dispatcher, `chunk(documents, strategy, **params)` and `chunk_text(text, strategy, metadata, **params)` (`chunking/dispatcher.py`)
- `POST /ai/chunk` with the error codes 422 (unknown strategy) and 400 (bad parameter) (`api/routes_chunk.py`)
- Mock documents and code samples, so every test runs offline

---

## Concepts

### What chunking is and why it is needed

A parsed document can be many pages long. A language model cannot read all of it for every question, and a vector search cannot rank a 40-page file as one unit. **Chunking** cuts the text into pieces small enough to embed and retrieve on their own.

The pieces must be good in two ways:
- **Small enough** that one chunk is about one idea, so a search hit is relevant and the prompt stays short
- **Whole enough** that a chunk makes sense alone: a sentence is not cut in half, a table row is not separated from its header, a function is not cut in the middle

These two goals pull against each other. No single cutting rule is best for every kind of content, which is why Phase 3 offers several.

### The two controls: `chunk_size` and `chunk_overlap`

| Control | Meaning | Unit |
|---------|---------|------|
| `chunk_size` | The largest a chunk may be | characters for most strategies, **tokens** for the `token` strategy |
| `chunk_overlap` | How much of the end of one chunk is repeated at the start of the next | same unit |

Overlap protects a fact that falls on a cut: it appears whole in at least one chunk. Its cost is repeated text, so more chunks to store and embed.

### What a token is

A token is the unit a language model reads: a word, part of a word, or a punctuation mark. A **tokenizer** defines the cutting rule. Different tokenizers give different counts for the same text.

| Encoding | Used by | Role in this phase |
|----------|---------|--------------------|
| `gpt2` | LangChain's default for `TokenTextSplitter` | Default of the `token` strategy |
| `cl100k_base` | `text-embedding-3-small` (our embedding model) | Optional, with `encoding_name="cl100k_base"` |

The tokenizer used for chunking only decides **where to cut**. It does not change the embedding vector, and nothing is sent to an API for it.

### How the chunker packs text

`RecursiveCharacterTextSplitter` tries a list of separators from coarse to fine (`"\n\n"`, then `"\n"`, then `" "`, then `""`). It cuts at the coarsest separator that works, then **packs** neighbouring pieces together while they still fit in `chunk_size`. A short heading is just a short piece, so it can be packed with the paragraph before or after it. This packing explains many results in the strategy reports.

### Chunk types

Each chunk has a `content_type`, so later phases can treat an image, a table or a piece of code differently from prose:

| `content_type` | Produced by |
|----------------|-------------|
| `text` | every strategy that handles prose |
| `image` | `text_image`, `code_mixed` |
| `table` | `table_text` |
| `code` | `code_language`, `code_mixed` |

---

## The Eight Strategies and the Tools They Use

| Strategy name | What it does | Main tool (course source) | Other tools | Report |
|---------------|--------------|---------------------------|-------------|--------|
| `recursive_paragraph` | Cuts prose at blank lines first, then lines, then words | `RecursiveCharacterTextSplitter` (rag-with-langchain §Chunking strategy, §1.3) | none | [Paragraph](Phase3_2_Paragraph_report.md) |
| `recursive_section` | Cuts markdown at headings; stores the heading in `section` | `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN)` (rag-with-langchain "By language type") | `HEADING_RE` (stdlib `re`) | [Section](Phase3_2_Section_report.md) |
| `text_image` | Each `![alt](src)` and inline `<svg>` becomes an `image` chunk; the rest becomes `text` chunks | stdlib `re` (`IMAGE_RE`, `SVG_TITLE_RE`) | `RecursiveCharacterTextSplitter` for the prose | [Text and Image](Phase3_2_Text_Image_report.md) |
| `table_text` | Each pipe table or HTML `<table>` becomes one `table` chunk, with header columns in metadata | stdlib `re` (`TABLE_RE`, `HTML_CELL_RE`) and `json` | `RecursiveCharacterTextSplitter` for the prose | [Table and Text](Phase3_2_Table_Text_report.md) |
| `token` | Fixed token windows with overlap; `token_count` in metadata | `TokenTextSplitter` (graph-rag-with-langchain §1.2) | `tiktoken.encoding_for_model` / `get_encoding` (curriculum-reference §2) | [Token](Phase3_2_Token_report.md) |
| `code_language` | Source files cut at `class` / `def` / `function` boundaries | `RecursiveCharacterTextSplitter.from_language(Language.PYTHON / JS …)` (rag-with-langchain) | `PurePath` for the file suffix | [Code Language](Phase3_2_Code_Language_report.md) |
| `code_mixed` | Fenced code becomes `code` chunks (by fence tag); images become `image` chunks; prose becomes `text` chunks | stdlib `re` (`FENCE_RE` + `IMAGE_RE` in one pattern) | `from_language` splitter, `image_fields` from `text_image`, `split_code` from `code_language` | [Composite: Code Mixed](Phase3_3_Composite_Code_Mixed_report.md) |
| `semantic` | Cuts where the embedding of neighbouring sentences changes sharply | `langchain_experimental.text_splitter.SemanticChunker` (rag-with-langchain "Semantic splitting") | `get_embeddings()` live, `FakeEmbeddings` in tests | [Semantic](Phase3_2_Semantic_report.md) |

**Scope rule.** Only splitters and arguments taught in the course notes are used: `split_text()`, `chunk_size`, `chunk_overlap`, and the `SemanticChunker` knobs. `MarkdownHeaderTextSplitter`, `HTMLHeaderTextSplitter` and `model_name=` are not used. The one added argument is the optional `encoding_name` on the `token` strategy (TASK-M1-P3-13); when it is not given the course default (`gpt2`) applies.

### Choosing a strategy

| Content | Strategy to choose | Why |
|---------|--------------------|-----|
| Markdown, HTML, web pages with headings | `recursive_section` | Each chunk keeps its heading in `section` |
| PDF and SVG text, plain prose | `recursive_paragraph` | Reliable on text with no headings |
| Prose with embedded images | `text_image` | Images become their own chunks with `image_src` and `image_alt` |
| Documents with tables | `table_text` | A table stays whole, with its header columns in metadata |
| Fixed-size windows, or token budgets | `token` | Predictable size; ignores sentence boundaries |
| Source code files | `code_language` | Classes and functions stay together |
| Technical markdown with code, images and prose | `code_mixed` | Three content types separated in one pass |
| Long prose with several topics | `semantic` | Cuts where the topic changes; needs the embedding key |

**Default per file type for Phase 4** (decided): `recursive_section` for `md`, `html` and `web`; `recursive_paragraph` for `pdf` and `svg`. Phase 4 passes the choice to `chunk()`.

---

## Architecture Scope Overview

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

### Layers

```
POST /ai/chunk  (3.4)            api/routes_chunk.py        request validation, error mapping
        │
        ▼
dispatcher  (3.4)                chunking/dispatcher.py     STRATEGIES registry: name → function
        │
        ▼
strategies  (3.2, 3.3)           paragraph · section · text_image · table_text
                                 tokens · code_language · semantic · code_mixed
        │
        ▼
shared helpers  (3.1)            base.py: make_chunk, split_plain_text, split_segments,
                                          log_done, is_chroma_safe, format_chunks
                                 patterns.py: HEADING_RE, IMAGE_RE, SVG_TITLE_RE, TABLE_RE,
                                          HTML_CELL_RE, FENCE_RE
```

| Layer | What it does | Report |
|-------|--------------|--------|
| **Entry (3.4)** | `POST /ai/chunk` accepts `{text, strategy, params?, metadata?}`, calls `chunk_text`, returns `{chunks: [...]}` | [Exposure](Phase3_4_Exposure_report.md) |
| **Dispatcher (3.4)** | `chunk()` looks the strategy up in `STRATEGIES` and calls it with the parameters | [Exposure](Phase3_4_Exposure_report.md) |
| **Strategies (3.2)** | Seven independent modules; each owns one module and one test file | the seven strategy reports above |
| **Composite (3.3)** | `code_mixed` reuses pieces of `text_image` and `code_language` | [Composite](Phase3_3_Composite_Code_Mixed_report.md) |
| **Helpers (3.1)** | Metadata builder, log line and patterns shared by all strategies | this report, below |

### Input and output

- **Input:** a `list[Document]` whose `page_content` is the raw text (for markdown, with image references and `<svg>` kept in place). Phase 3 reads only `page_content`; it never opens files. In tests the documents are built from the mock assets with `Path.read_text(encoding="utf-8")`, which also turns Windows line endings into `\n`.
- **Output:** a `list[Document]` of chunks. Each chunk copies the **parent's metadata**, then adds the keys below. `chunk_index` restarts at 0 for each input document, so Phase 4 can build ids as `f"{doc_id}:v{version}:{chunk_index}"`.

### The shared helpers (subphase 3.1)

| Helper | File | Role |
|--------|------|------|
| `make_chunk(parent, content, strategy, chunk_index, content_type="text", section="", language="", **extra)` | `base.py` | Copies the parent metadata and adds the contract keys plus any strategy keys. The parent is never modified |
| `split_plain_text(text, chunk_size=1000, chunk_overlap=200)` | `base.py` | One `RecursiveCharacterTextSplitter(...).split_text(text)` call. Used by every strategy that has prose between special blocks |
| `split_segments(text, pattern)` | `base.py` | Cuts text into `("text", str, None)` and `("match", str, re.Match)` pieces in document order; blank text between matches is dropped |
| `log_done(strategy, documents, chunks)` | `base.py` | Writes the `event=chunk.done` line and returns the chunks |
| `is_chroma_safe(metadata)` | `base.py` | `True` when every value is `str`, `int`, `float` or `bool` |
| `format_chunks(chunks)` | `base.py` | Text dump of every chunk with its metadata; tests print it with `-s` |
| `HEADING_RE`, `IMAGE_RE`, `SVG_TITLE_RE`, `TABLE_RE`, `HTML_CELL_RE`, `FENCE_RE` | `patterns.py` | Regular expressions (standard-library `re`) that find headings, images, inline SVG, tables and code fences |

### Chunk metadata contract

Keys set for **every** chunk:

| Key | Type | Value |
|-----|------|-------|
| *(parent keys)* | str / int | `source`, `file_type`, optional `page`, `image_refs`, … copied unchanged |
| `content_type` | str | `text`, `image`, `table` or `code` |
| `strategy` | str | the strategy name |
| `chunk_index` | int | position in the document, from 0 |
| `section` | str | `""`, except for `recursive_section` |
| `language` | str | `""`, except for code chunks (`python`, `js`, … as LangChain `Language` values) |

Keys added by one strategy:

| Key | Type | Set by | Example |
|-----|------|--------|---------|
| `image_src` | str | image chunks | `observatory-dome.svg`, `inline-svg` |
| `image_alt` | str | image chunks | alt text, or the inline SVG's `<title>` |
| `table_format` | str | table chunks | `pipe` or `html` |
| `table_columns` | str (JSON list) | table chunks | `["Service", "Price (EUR)", "Duration"]` |
| `table_rows` | int | table chunks | `3` (header not counted) |
| `token_count` | int | `token` chunks | `100` |

Every value is a `str`, `int`, `float` or `bool`, because Chroma metadata cannot hold lists or `None`. A list is stored as a JSON string.

### Log line

Every strategy writes one line on the logger `ai.chunking`:

```
INFO ai.chunking event=chunk.done strategy=text_image input_docs=1 chunks=7
```

### The two API keys

Only the `semantic` strategy calls an API. It uses `get_embeddings()`, which needs `EMBEDDING_API_KEY` and `EMBEDDING_MODEL` (`text-embedding-3-small`). The gateway issues keys per model, so the chat key `LLM_API_KEY` does not work for embeddings, and there is no fallback from one to the other. The other seven strategies run locally and need no key. The tokenizer for the `token` strategy downloads its vocabulary file once; `TIKTOKEN_CACHE_DIR` (set in `ai_service/config.py` to `AI/data/tiktoken`, which is git-ignored) keeps it for offline runs.

The plan for this phase is [phase-3-chunking-strategies.md](../planning/AI_lvl2/milestone_1/phase-3-chunking-strategies.md).

---

## Subphases and Implementation Status

| Subphase | Tasks | Status | Report |
|----------|-------|--------|--------|
| **3.1 Foundation** | P3-01 (mock assets) · P3-02 (helpers and patterns) | ✅ Done | this report |
| **3.2 Strategies** | P3-03 (paragraph) · P3-04 (section) · P3-05 (text and image) · P3-06 (table and text) · P3-07 (token, plus P3-13) · P3-08 (code language) · P3-10 (semantic) | ✅ Done | [Paragraph](Phase3_2_Paragraph_report.md) · [Section](Phase3_2_Section_report.md) · [Text and Image](Phase3_2_Text_Image_report.md) · [Table and Text](Phase3_2_Table_Text_report.md) · [Token](Phase3_2_Token_report.md) · [Code Language](Phase3_2_Code_Language_report.md) · [Semantic](Phase3_2_Semantic_report.md) |
| **3.3 Composite** | P3-09 (code mixed) | ✅ Done | [Phase3_3_Composite_Code_Mixed_report.md](Phase3_3_Composite_Code_Mixed_report.md) |
| **3.4 Exposure** | P3-11 (dispatcher) · P3-12 (`POST /ai/chunk`) | ✅ Done | [Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md) |

**Note on grouping.** P3-01 and P3-02 have no report of their own; the mock assets and helpers are described here. P3-13 (optional `encoding_name`) was added after the plan and is described in the Token report.

---

## Objectives Achieved

✅ **M1-R08 (recursive chunking):** paragraph and section strategies  
✅ **M1-R09 (images separate from text):** `text_image` gives each image its own chunk with `image_src` and `image_alt`  
✅ **M1-R10 (tables separate from text):** `table_text` keeps each table whole, with `table_columns` and `table_rows`  
✅ **M1-R11 (token chunking):** `token` with `token_count`, and an optional `encoding_name`  
✅ **M1-R12 (code chunking):** `code_language` for source files and `code_mixed` for markdown with code  
✅ **M1-R13 (semantic chunking):** `semantic` with offline-deterministic tests and one live test  
✅ **One entry point:** `chunk()` in-process and `POST /ai/chunk` over HTTP  
✅ **Traceable:** every strategy writes one `event=chunk.done` line  
✅ **Offline tests:** no test needs the network, except the first download of a tokenizer file and the optional `live` test  

---

## Key Architectural Principles

- **One strategy, one module, one test file:** the seven strategies share no files, so they could be built in parallel
- **One metadata contract:** every chunk carries the same six keys, so Phase 4 and Phase 6 never branch on strategy
- **Chroma-safe values only:** lists travel as JSON strings; `is_chroma_safe` is asserted in every test
- **Parent metadata is kept:** a chunk knows its `source` and `file_type` without a lookup
- **Chunks never share an index across documents:** `chunk_index` restarts at 0 per input document
- **Use the course API:** only taught splitters and arguments, plus `re` for detection
- **Fail with a clear error:** an unknown strategy, an unknown language or a bad `encoding_name` raises `ValueError`; a wrong parameter name raises `TypeError`. The route turns both into HTTP 400

---

## Known Limitations (Phase 3 as a whole)

| Area | Limitation | Report |
|------|------------|--------|
| Packing | The recursive splitter packs neighbouring pieces, so a heading can share a chunk with the paragraph before it | [Paragraph](Phase3_2_Paragraph_report.md) |
| Section | Small sections merge when they fit in `chunk_size`; `section` then names only the first heading | [Section](Phase3_2_Section_report.md) |
| Images | Images are references only; their pixels are never read, and the file is never opened | [Text and Image](Phase3_2_Text_Image_report.md) |
| Tables | A very large table stays one chunk even when longer than `chunk_size` (decided for M1) | [Table and Text](Phase3_2_Table_Text_report.md) |
| Tokens | Windows ignore sentences, so chunks start and end mid-sentence; `gpt2` counts differ from the embedding model's counts by roughly 10% | [Token](Phase3_2_Token_report.md) |
| Code | Detection by `re` and file suffix; only languages in `ALIASES` are split by language | [Code Language](Phase3_2_Code_Language_report.md) |
| Semantic | Needs the embedding key live; real results depend on the model; default settings merge more | [Semantic](Phase3_2_Semantic_report.md) |
| Dispatcher | One strategy per call; strategies cannot be combined, so a markdown file with tables **and** code needs two passes | [Exposure](Phase3_4_Exposure_report.md) |

---

## Test Coverage Summary

| Subphase | Test file | Tests |
|----------|-----------|-------|
| 3.1 | `test_chunk_base.py` | 4 |
| 3.2 | `test_chunk_paragraph.py` 2 · `test_chunk_section.py` 3 · `test_chunk_text_image.py` 2 · `test_chunk_table_text.py` 2 · `test_chunk_tokens.py` 4 · `test_chunk_code_language.py` 4 · `test_chunk_semantic.py` 2 | 19 |
| 3.3 | `test_chunk_code_mixed.py` | 3 |
| 3.4 | `test_chunk_dispatcher.py` 4 · `test_routes_chunk.py` 4 | 8 |

Total: 4 + 19 + 3 + 8 = **34 tests**, all offline. One more test, `test_semantic_with_real_embeddings`, carries the `live` marker; it is deselected by default and skips when `LLM_BASE_URL` or `EMBEDDING_API_KEY` is empty. Every test prints its chunks with `format_chunks`, so `-s` shows each chunk's content and metadata.

**Verified when this report was written:** `-k chunk` gave 34 passed. The whole `AI` suite gave 144 passed and 7 deselected (live) before the documentation commits.

```powershell
cd AI-Harness
.\.venv\Scripts\python -m pytest AI\tests\test-scripts -k "chunk" -s -v     # -s prints every chunk and its metadata
.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_semantic.py -s -v -m live   # real embeddings; needs the key
```

---

## Phase 3 "done when" status

Checked against the Phase 3 plan, section 5.

| Criterion | Status |
|-----------|--------|
| `-k chunk` passes and every test prints each chunk's content and metadata | ✅ 34 passed (the plan said 31; three tests were added for `encoding_name`) |
| Each strategy logs one `event=chunk.done` line on `ai.chunking` | ✅ asserted with `caplog` in each strategy's test |
| `set(STRATEGIES)` equals the eight contract names; every chunk passes `is_chroma_safe` | ✅ |
| `POST /ai/chunk` returns 200, 422 for an unknown strategy, 400 for bad parameters | ✅ |
| `-m live` semantic test passes with the gateway, or skips when the key is empty | ⏳ not run for this report |
| No untaught splitter is imported | ✅ for `MarkdownHeaderTextSplitter`, `HTMLHeaderTextSplitter`, `model_name`; `encoding_name` now appears **only** in `tokens.py` by decision (P3-13) |
| One commit per task, subject ≤ 72 characters | ✅ 13 task commits (see Commits) |

**Differences from the plan** (the code is the source of truth):
- The package is `ai_service`, not `ai`. The logger name is still `ai.chunking`
- `chunk_by_tokens` has the extra optional argument `encoding_name` (TASK-M1-P3-13)
- The commit for P3-03 first contained P3-07's files because parallel agents shared one git index; the history was split afterwards into one commit per task

**Decisions recorded in the plan:** `gpt2` stays the default tokenizer; the tiktoken cache directory is set in `.env.example`; `recursive_section` and `recursive_paragraph` are the per-file-type defaults for Phase 4; a table stays one chunk in M1.

---

## Outputs for Later Phases

| Output | Used By |
|--------|---------|
| `ai_service.chunking.dispatcher.chunk(docs, strategy, **params)` | P4 `UserDocumentStore` (`parse → chunk → add`), P6 |
| `chunk_text(text, strategy, metadata, **params)` | P4, P6, tests |
| Chunk metadata contract above | P4 (adds `doc_id`, `version`, `owner_type`, `owner_id`), P5 filters (`content_type`, `language`, `section`) |
| `POST /ai/chunk` | manual inspection; backend tools later |
| `format_chunks()` | debugging in P4 and P6 |
| Mock assets in `AI/tests/test-assets/p3-chunking/` and `AI/tests/test-scripts/samples/` | P3 tests |

---

## Commits

| Task | Commit | Report |
|------|--------|--------|
| P3-01 `test(chunking): add phase-3 mock docs and code samples` | `1f7d39d` (the assets arrived inside the earlier commit `chore(backend): move legacy backend to backup [TASK-00]`, not in a commit of their own) | this report |
| P3-02 `feat(chunking): add shared chunk helpers and patterns` | `4635723` | this report |
| P3-03 `feat(chunking): add recursive paragraph chunking` | `4af1a5d` | [Paragraph](Phase3_2_Paragraph_report.md) |
| P3-04 `feat(chunking): add recursive section chunking` | `24afcd5` | [Section](Phase3_2_Section_report.md) |
| P3-05 `feat(chunking): chunk images separately from text` | `7f24002` | [Text and Image](Phase3_2_Text_Image_report.md) |
| P3-06 `feat(chunking): chunk tables separately from text` | `5003a5e` | [Table and Text](Phase3_2_Table_Text_report.md) |
| P3-07 `feat(chunking): add token chunking with tiktoken` | `23c0b30` | [Token](Phase3_2_Token_report.md) |
| P3-08 `feat(chunking): add programming-language code chunking` | `9631d74` | [Code Language](Phase3_2_Code_Language_report.md) |
| P3-09 `feat(chunking): separate fenced code, images and text` | `e7998b6` | [Composite](Phase3_3_Composite_Code_Mixed_report.md) |
| P3-10 `feat(chunking): add semantic chunking` | `08e9239` | [Semantic](Phase3_2_Semantic_report.md) |
| P3-11 `feat(chunking): add chunk strategy dispatcher` | `a333956` | [Exposure](Phase3_4_Exposure_report.md) |
| P3-12 `feat(api): add POST /ai/chunk endpoint` | `8e14f5c` | [Exposure](Phase3_4_Exposure_report.md) |
| P3-13 `feat(chunking): add optional encoding_name to token chunking` | `44ffad5` | [Token](Phase3_2_Token_report.md) |

---

## Status: Complete in code ✅

All twelve planned tasks and the added P3-13 are implemented, and the 34 offline tests pass. The live semantic test was not run for this report. Phase 4 can call `chunk(docs, strategy)` and rely on the metadata contract above.
