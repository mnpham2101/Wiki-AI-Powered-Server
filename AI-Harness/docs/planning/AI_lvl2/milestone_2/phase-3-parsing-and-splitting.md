# Phase 3 — Document Parsing & Splitting Strategies (Milestone 2)

> Gap-analysis sections: §1.4 Chunking (Text Splitting) · §1.11 loader rows (`PyPDFLoader`, `UnstructuredHTMLLoader`, `CSVLoader`) · §2.1 #3 (tiktoken), #6 (LangChain splitter as an option) · §3 (custom document parsers, typed chunking system, human review gate) · M1 source plans: [phase-2 parsers](../milestone_1/phase-2-document-parsers.md), [phase-3 chunking](../milestone_1/phase-3-chunking-strategies.md), [phase-1a curation](../milestone_1/phase-1a-backend-controller-ui.md), [phase-4 approve-embedding](../milestone_1/phase-4-chroma-vector-store.md), [phase-0 §3.7 metadata](../milestone_1/phase-0-architecture-environment.md#37-ai-data-shapes) · Capstone reference: `backend-backup/app/ingestion/`, `app/parsers/autosar_pdf/`, `app/chunking/`, `app/parser_eval/`, `app/review/`, plus `app/api/defaults.py` (`ReviewFinalizer`) and `app/api/routes_files.py` (upload)

## 1. Introduction

### What this phase changes and why

In M1, parsers turn each file into flat LangChain `Document`s using the course loaders. A splitter chosen per call (default `recursive_section`) then cuts those Documents. Both steps run **inside** the embed call, after the owner has approved the file without seeing a single chunk. This has three weaknesses:

1. **PDF structure is lost.** Headings and tables are flattened, and running headers and footers repeat in every chunk.
2. **Nothing checks for lost text.** No step confirms that the chunks still carry all the parsed text.
3. **No human sees the chunks** before they reach the knowledge base.

The capstone fixes these with:

- detection based on file content;
- one **canonical Markdown** intermediate produced by every parser;
- a **structure-aware typed chunker** with token budgets, table row splitting and **coverage verification**;
- a **parser-evaluation harness**;
- a **human review gate** that shows the chunks before anything is embedded.

M2 adopts all of these. It keeps M1's course loaders and splitters as selectable adapters and strategies, as gap §2.1 #6 recommends. It also keeps the things M1 does better than the capstone:

- PDF page numbers;
- HTML, website and SVG ingestion;
- version-aware chunk ids;
- curator approval with separation of duties;
- SQLite in place of JSON files.

Where the code lives (D1):

| Process | Package | Holds |
|---|---|---|
| AI service | `AI/ai/ingestion/` (new) | `detect_format`, canonical-Markdown helpers, `ParsedDocument`, `prepare_document` pipeline |
| AI service | `AI/ai/parsers/` (M1 package, extended) | One module per format. Each returns a `ParsedDocument`. The M1 loader-based parsers stay as adapters |
| AI service | `AI/ai/chunking/` (M1 package, extended) | M1's eight strategies, plus a `structured` sub-package (structure, blocks, splitters, chunker, verify) |
| AI service | `AI/ai/parser_eval/` (new) | Corpus, oracle, metrics, report CLI |
| Backend | `backend/app/review/` (new) | SQLite review records, the review API, and approve/reject wiring into the existing files and curation services |
| Frontend | document view | Chunk review panel: chunks grouped by type, warnings, edit, re-chunk, approve/reject |

### Inputs

| From | What this phase uses |
|---|---|
| M1 P2 | `parse(path_or_url)`, the per-format parsers, `ParseError` / `UnsupportedFormatError` / `FetchError`, mock assets in `AI/tests/test-assets/p2-parsers/` |
| M1 P3 | `chunk(documents, strategy, **params)`, the eight strategies, `POST /ai/chunk`, mock assets in `p3-chunking/` |
| M1 P1A | Files service (upload, replace, `version`, archive), curation service, SQLite `documents` and `curation_requests` |
| M1 P4 | `POST /api/files/{doc_id}/approve-embedding`, `POST /ai/documents/embed`, `backend_client` file fetch |
| M1 P0 §3.7 | Chunk metadata keys; chunk id `{doc_id}:v{version}:{chunk_index}` |
| M2 P1 | `Settings` keys (see §4 assumptions), dependency injection, the httpx client used for website fetch |
| M2 P4 | Indexer that embeds pre-built chunk records and replaces a document's points by filter delete |

### Outputs

| Output | Consumer |
|---|---|
| `prepare_document(...)` and `POST /ai/documents/prepare`. Detects, parses, chunks and verifies, with no embedding. Returns format, title, `content_hash`, chunks, `counts_by_type`, warnings and the coverage result | Backend review service |
| Chunk record: `text`, `embedding_text` (heading path + text), metadata from row 17 | P4 indexer; P5 filters (`content_type`, `heading_path`); P6 citations (`heading_path`, `page_start`) |
| Strategy registry with `structured` as the default and the M1 strategies selectable | `POST /ai/chunk`, review re-chunk, P6 evaluation |
| Review API `/api/files/{doc_id}/review` (view, edit, re-chunk, reject) and the changed `approve-embedding` | Frontend, P6 UC-1 / UC-2 |
| `parser_eval` CLI and offline regression tests | CI, P6 evaluation report |

### What stays unchanged from M1

- **Process boundaries.** The frontend calls only the backend, and the backend calls the AI service. The AI service still fetches file bytes through M1's `backend_client`.
- **Existing routes.** `POST /ai/parse` and `POST /ai/chunk` keep their request shapes. Their responses gain fields, but no field is renamed.
- **Course APIs remain callable:** `PyPDFLoader`, `UnstructuredHTMLLoader`, `RecursiveCharacterTextSplitter` (and `.from_language`), `TokenTextSplitter`, `SemanticChunker`.
- **Storage.** File layout `uploads/`, `archive/v<N>/` and `curation/<doc_id>/`; the Core-KB copy and `registry.json`; SQLite as the only database.
- **Curation rules.** Curator approval, and the rule that the uploader cannot accept their own document.
- **Identifiers and errors.** Chunk id scheme, the `page` key, the `ParseError` family and its HTTP mapping (415 / 422 / 502).
- **Logging and tests.** Log lines `event=parse.done` and `event=chunk.done`; offline tests with fakes.

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | Format detection | `parse()` picks a parser from the file extension; any other extension raises `UnsupportedFormatError` (415) | `detect_format()` reads the first bytes: `%PDF-` means PDF, a ZIP holding `word/document.xml` means DOCX. The extension decides only between text formats. Refuses empty, oversize (`MAX_UPLOAD_SIZE_MB`), password-protected and binary-in-text files, giving a reason. `IngestionError` subclasses M1's `ParseError`, and any parser crash is wrapped with the file name and format | A renamed or mislabelled file is parsed as what it really is. A broken upload gets a one-line reason instead of a library stack trace. M1's HTTP error mapping keeps working | §3 custom parsers · `ingestion/detect.py`, `pipeline._parse` | AI-17 |
| 2 | Canonical Markdown intermediate | Each parser returns `list[Document]` in its own shape (raw md, flat page text, flattened HTML). Every splitter re-finds structure with regex | Every parser returns a `ParsedDocument` (`markdown`, `format`, `title`, `content_hash`, `table_count`, `parser`, `warnings`). The Markdown follows one contract: `#` title, `##…` headings, GFM pipe tables, fenced code, figure lines, page markers. Document facts travel as fields, not as the capstone's AUTOSAR `*Release … Document ID …*` line | One chunker and one verifier serve every format. A new format needs one parser module and one registry entry. The intermediate is readable and diffable, so parser bugs and chunker bugs can be told apart | §3 · `ingestion/canonical.py`, `ingestion/models.py` | AI-17, CORE-02 |
| 3 | PDF parser | `PyPDFLoader` (pypdf): one Document of flat text per page | PyMuPDF by default: headings from font size, tables from `find_tables()` rendered as pipe tables, bullets grouped, running headers, footers and page numbers removed, scanned PDFs refused with "no text layer". `PyPDFLoader` stays as an adapter (`PDF_PARSER=pypdf`) and also serves as the parser-eval oracle | Headings and tables survive, so heading-first chunks and table chunks become possible. Page furniture no longer repeats in every chunk. The course loader stays demonstrable and gains a second role | §1.11 `PyPDFLoader` → PyMuPDF (BEYOND) · `ingestion/parsers/pdf.py` | AI-17, AI-03 |
| 4 | PDF structure taken from the AUTOSAR parser | None | The generic parts move into the PDF parser. The PDF outline (`get_toc()`) gives heading levels when present, with font size as the fallback. A table that continues on the next page is joined to its first part (`join_if_continued`). `Table N:` and `Figure N:` captions are attached. Vector figure regions are cropped to SVG assets (the `diagram_to_svg` technique). **Not ported (AUTOSAR-only):** cover-page detection, the release / Document-ID line, `[ID] ⌈…⌋` requirement units, scope and entities, the PlantUML scene rebuild (`_scene.py`, `_sequence.py`) | PDFs with bookmarks get exact heading levels. A multi-page table becomes one table before row splitting. Figures become retrievable `diagram` chunks with captions. About 1,100 lines of AUTOSAR-tuned geometry stay out of the generic path | `parsers/autosar_pdf/sections.py`, `tables.py`, `diagrams.py` | AI-03 |
| 5 | Page provenance | `page` is set on every Document: the 0-based PDF page, or `0` for other formats | **Kept from M1.** PDF parsers write page markers into the canonical Markdown. The block segmenter gives each chunk `page_start` / `page_end`, and `page` = `page_start`. The capstone concatenated all pages and lost page numbers | Citations can still name the page, so P6 citations stay as precise as in M1 | M1 P0 §3.7 · capstone `ingestion/parsers/pdf.py` (no page) | AI-08 |
| 6 | DOCX | Not supported (415) | python-docx walks the document body in order: `Title` → `#`, `Heading N` → N+1 `#`, list paragraphs → bullets, tables → pipe tables. A merged cell's text is repeated in every slot it spans, and a nested table is flattened into its cell. Images are listed in `warnings` | Word documents, the most common business format, become ingestible, with each table where the author placed it | §3 · `ingestion/parsers/docx.py` | AI-17 |
| 7 | HTML file and website | `UnstructuredHTMLLoader` gives flat text with nav and footer kept (X6). Websites are fetched with `requests.request("GET")` | **Kept from M1 and upgraded.** `UnstructuredHTMLLoader(mode="elements")` categories map to Markdown: `Title` → heading, `Table` → pipe table, `ListItem` → bullet. `<nav>`, `<header>` and `<footer>` are dropped before loading. The fetch uses P1's httpx client. `url`, `domain` and `fetch_date` are kept | The course loader stays. Web pages now chunk like Markdown, as AI-17 asks, and boilerplate stops polluting chunks. The capstone had no HTML or URL ingestion | §1.11 `UnstructuredHTMLLoader` (GAP in the capstone) | AI-17, AI-18 |
| 8 | Markdown, text and SVG | `.md` is read raw; `.svg` is read with ElementTree; `.txt` is not supported | `.md` and `.txt` use the capstone reader: UTF-8 (BOM tolerated), with a Windows-1252 fallback that adds a warning, and normalised newlines. A `.txt` file is titled from its file name. SVG files and inline `<svg>` become figure blocks carrying title, desc and labels (kept from M1). `![alt](src)` stays in place for the segmenter | Files saved by Windows editors no longer fail. SVG support is kept from M1; the capstone had none | `ingestion/parsers/plain.py` · M1 P2 `svg_parser` | AI-17 |
| 9 | CSV | Not supported | The stdlib `csv` module turns the file into one pipe table, first row as header, in the canonical Markdown. Row splitting (row 14) follows. `CSVLoader` (one Document per row) stays as a selectable adapter | Closes the §1.11 gap in both programs. Every row group carries its column names | §1.11 `CSVLoader` (GAP in both) | AI-17 |
| 10 | Default chunking strategy | `recursive_section` (`from_language(MARKDOWN)`), 1000 characters, no overlap (X3) | `structured`: `split_by_structure` (sections with `heading_path`) → `segment_blocks` → per-type splitters → `chunk_markdown`. Text units are packed to `target_tokens` 400, hard maximum 800. A unit is cut only when it alone exceeds the maximum, trying blank line, then line, sentence and word. Text under `min_tokens` 100 merges with a sibling under the same parent heading | A paragraph, a list with its lead-in, or a code fence is never cut while it fits. The heading path is embedded with the text (`embedding_text`), so every chunk is self-describing. Sizes follow the embedding model's token limits | §1.4 structure-aware (BEYOND) · `chunking/structure.py`, `blocks.py`, `splitters.py`, `chunker.py` | CORE-02, AI-03 |
| 11 | Typed blocks | A chunk type exists only inside its own strategy (`text_image` → image, `table_text` → table, `code_mixed` → code), so one run yields one family | One pass yields `text`, `table` and `diagram` (from the capstone) plus `code` (fence language in `language`) and `image` (raster reference with alt text), both kept from M1. Table and diagram chunks point to the text chunks next to them (`related_chunk_ids`) | A document gets all its types in one run. A retrieved table can bring its explaining paragraph along. M1's code and image types survive; the capstone folded code into text and dropped images | `blocks.segment_blocks`, `chunker._link_related` | AI-03 |
| 12 | Token sizing and overlap | Sizes in characters. Tokens are used only by the `token` strategy (`TokenTextSplitter`, gpt2 encoding) | The chunker takes a `count_tokens` function. The default is tiktoken with the embedding model's encoding; the capstone's `len/4` estimate is the fallback when the BPE cache is missing. Overlap is 12 % of the target, built from whole trailing units (a word-aligned tail as the last resort), and recorded in `overlap_chars` | Real token counts instead of a guess (gap §2.1 #3). Overlap never starts mid-word. Reviewers and the verifier can tell repeated text from new text | §2.1 #3 · `splitters._overlap_prefix`, `_helpers.estimate_tokens` | CORE-02 |
| 13 | M1 strategies | Eight strategies behind `chunk(documents, strategy, **params)` and `POST /ai/chunk` | The same registry plus `structured`. Each strategy runs on the canonical Markdown. The strategy is chosen by `CHUNK_STRATEGY` or per request, including re-chunking during review. Every strategy goes through coverage verification and the review gate | `RecursiveCharacterTextSplitter`, `from_language`, `TokenTextSplitter` and `SemanticChunker` stay demonstrable next to the custom chunker (gap §2.1 #6). Strategies can be compared on the same file | §1.4 splitter rows (GAP / BEYOND) · §2.1 #6 | CORE-02 |
| 14 | Large tables | A table is always one chunk, even when it is longer than `chunk_size` (M1 P3 open question 4) | `chunk_table` keeps the table whole when it is at most `max_table_tokens` (800). Otherwise it splits the table into row groups, and each group repeats the caption, header and separator. Each part carries `table_part` / `table_parts` and M1's `table_columns` | Large tables no longer overflow the embedding input or blur into one vector. Each part is readable on its own | §1.4 `chunk_table()` (BEYOND) · `splitters.chunk_table` | AI-03, AI-17 |
| 15 | Coverage verification | None: lost text goes unnoticed | `verify_coverage(markdown, chunks)` runs after every strategy. Each non-heading line must appear in a chunk, whole, sentence by sentence, or word by word. A miss fails the prepare and shows sample lines. "Tables parsed but no table chunk" becomes a warning | Lost content becomes a visible failure at upload instead of a wrong answer later | `chunking/_verify.py`, `ingestion/pipeline._verify_ingest` | CORE-02 |
| 16 | Parser evaluation | Unit tests per parser on mock assets | `AI/ai/parser_eval`. **Corpus:** files built in code, each setting a known trap: DOCX structure, merged and nested cells; PDF furniture, a ruled table and two columns; Markdown; text; plus new CSV and HTML traps. M1's mock assets are added. **Oracle:** reads each file by an independent route (pypdf, raw DOCX XML, stdlib). **Metrics:** word recall and table-cell recall. Golden files must score 1.0 and real documents 0.97. **Output:** a Markdown report CLI and offline pytest regression tests | A parser regression shows up as a number in CI. Because the oracle and the parsers use different libraries, a shared bug is unlikely to hide lost text | `parser_eval/corpus.py`, `oracle.py`, `metrics.py`, `runner.py`, `report.py` · `tests/parser_eval/test_regression.py` | CORE-02 |
| 17 | Chunk metadata | §3.7 keys: `content_type`, `strategy`, `chunk_index`, `section`, `language`, plus the table and image keys | **Added keys:** `heading_path` (list), `section_number`, `page_start`, `page_end`, `token_count` (on every chunk), `overlap_chars`, `caption`, `table_id`, `figure_id`, `svg_path`, `table_part`, `table_parts`, `related_chunk_ids`, `merged_headings`, `content_hash`, `source_format`, `parser`, `review_id`, `edited`. **Changed:** `content_type` gains `diagram`; `section` holds the last heading. The chunk id stays `{doc_id}:v{version}:{chunk_index}` | Retrieval can filter by type and heading. Citations can show the heading path and page. Version-aware ids keep per-document replace working; the capstone's ids came from the content hash only | `chunking/models.Chunk` | AI-08, AI-16 |
| 18 | Chunk-review gate | None: parsing and chunking run inside the embed call | After an upload or replace, the backend calls `POST /ai/documents/prepare`, which detects, parses, chunks and verifies without embedding. The result goes into new SQLite tables `chunk_reviews` and `review_chunks` with status `pending_review`. The owner sees chunks grouped by type, with warnings and counts. The owner can edit chunk text (the original is kept), re-chunk with another strategy, then approve or reject. There is one open review per (`doc_id`, `version`); a replace supersedes it | Parser errors are caught before they reach the knowledge base (gap §3). SQLite gives transactions and queries where the capstone used one JSON file per workspace behind a process lock. Every edit is auditable | §3 human review gate · `review/models.py`, `review/routes.py`, `review/storage.py`, `api/routes_files.py` | AI-23.5 |
| 19 | Approve-embedding contract | `POST /api/files/{doc_id}/approve-embedding` makes the AI service fetch, parse and chunk the file again, then embed it | Same route, which now approves the pending review. The backend sends the reviewed chunks to `POST /ai/documents/embed` in the request body. P4 deletes the document's old points with a filter and upserts the new ones. An embedding failure sets status `failed` and returns 502. Reject sets status `rejected` and keeps the file; the capstone deleted the upload | Exactly what the human approved is embedded, with no re-parse drift. Failed batches are reported, as the capstone's `ReviewFinalizer` does. M1's file archive and transparency are kept | `api/defaults.py::ReviewFinalizer`, `review/routes.py` | AI-16, AI-23.5 |
| 20 | Curator flow | The curator sees metadata only (X9). On accept, the Core-KB copy is fetched, parsed and chunked again into `core_kb` (X1) | **Kept from M1:** the curation request, a curator who is not the uploader, the Core-KB copy and `registry.json`. **New:** a request needs an approved review for the same version. The curator sees metadata plus a review summary: counts by type, warnings, coverage result, and a duplicate flag from `content_hash`. Accept embeds the same approved chunk set with `owner_type=core` | Core knowledge holds exactly what was reviewed. The curator sees the validation results that AI-23.3 asks for. Exact duplicates are caught by content hash (AI-23.2). The capstone had no curator step | M1 P1A curation · `ingestion/canonical.content_hash` | AI-23.2, AI-23.3 |

## 3. Data paths — M1 vs M2

### 3.1 Ingestion path

![Phase 3 ingestion path, Milestone 1 vs Milestone 2](../../../assets/phase-3-ingestion.svg)

- **When parsing happens.** M1 parses and chunks inside the embed call, after the click. M2 parses at upload time in a separate `prepare` call, so the chunks exist before anyone approves them.
- **How structure is found.** M1 passes flat Documents to a splitter that finds structure again with regex. M2 converts every format to canonical Markdown once, cuts it into sections by heading, and types each block before sizing it.
- **New quality checks.** M2 adds content sniffing before parsing and coverage verification after chunking. It also adds an offline parser-eval harness. M1 has none of these.
- **What stays selectable.** `PyPDFLoader`, `CSVLoader` and all eight M1 strategies stay as adapters (dashed boxes). The embed step now receives the approved chunks instead of a file to parse.

### 3.2 Approval flow

![Phase 3 approval flow, Milestone 1 vs Milestone 2](../../../assets/phase-3-approval.svg)

- **What the owner approves.** In M1 the owner approves a file without seeing its chunks. In M2 the owner approves a concrete chunk set, and can edit it, re-chunk it or reject it.
- **Document status.** The status grows from `uploaded → embedded | failed` to `uploaded → pending_review → embedded | rejected | failed`.
- **Curation.** M1's curator, separation of duties, Core-KB copy and registry are unchanged. A curation request now requires an approved review, and acceptance reuses that review's chunks instead of parsing the copy again.
- **What the curator sees.** The curator now sees a review summary as well as metadata (open question 2).

## 4. Dependencies, risks and open questions

### Depends on

- **M1 implemented**, including P1A files and curation, P2 parsers, P3 strategies and P4 approve-embedding. This plan describes changes to that code.
- **P1:** `Settings` keys, the dependency-injection scaffold, and the httpx client used for website fetch.
- **P4:** only the approve step. Detection, parsing, chunking, verification, parser eval and the review records can be built in parallel with P2 and P4. Embedding approved chunks needs P4's indexer.
- **Consumers:**
  - P5 filters on `content_type` and `heading_path`, and uses `embedding_text`.
  - P6 cites `heading_path` and `page_start`. Its UC-1 / UC-2 flows gain a review-approval step.

### Assumptions about other phases' interfaces

1. **P1 `Settings`** exposes these keys:
   - `PDF_PARSER`: `pymupdf` (default) or `pypdf`;
   - `CHUNK_STRATEGY`: default `structured`;
   - `CHUNK_TARGET_TOKENS` and `CHUNK_MAX_TOKENS`;
   - `MAX_UPLOAD_SIZE_MB`, which already exists.

   P1 also provides a shared httpx client factory.
2. **P4's indexer** accepts pre-built chunk records (`id`, `text`, `embedding_text`, payload):
   - It embeds `embedding_text` and stores `text`.
   - It derives Qdrant point ids as uuid5 of `{owner_type}:{owner_id}:{chunk_id}` (P4 row 13). The owner prefix keeps a curator-accepted core copy from overwriting the user copy.
   - The retained Chroma adapter JSON-encodes list payload values (`heading_path`, `related_chunk_ids`), because Chroma accepts only scalars.
3. **One shared tiktoken `count_tokens` helper.** P2 owns it (M1 P1B's helper, unchanged), and P3 reuses it (README contract C5).
4. **P6 integration tests** approve the pending review through the API, or a test helper, before asking a question.

### Risks

- **PyMuPDF licence.** PyMuPDF is AGPL-3.0 or commercial. That is fine for a local course project but blocks closed-source distribution. The `PDF_PARSER=pypdf` adapter is the fallback.
- **Layout heuristics.** Font-size headings and `find_tables()` can misfire on two-column pages or borderless tables. Mitigations:
  - read the outline first when the PDF has one;
  - coverage verification catches lost text;
  - the review gate lets a human fix what remains;
  - the eval corpus includes a two-column trap.
- **Prepare latency.** Large PDFs, or the `semantic` strategy (which calls the embedding model), can take tens of seconds during upload. M2 runs prepare synchronously with a timeout. On timeout the document stays `uploaded` and can be retried. A background queue is Milestone 3.
- **Extra manual step.** Every upload now needs a human click before it is searchable. Demos and tests need an approve helper (open question 3).
- **Edits versus coverage.** A reviewer's edit can remove content. Coverage is re-run on approve and reported as a warning, not a block.
- **Coverage blind spot.** The word-level fallback can accept a line whose words appear in scattered places. The parser-eval recall metrics complement it.
- **Review storage.** `review_chunks` duplicates chunk text in SQLite. This is acceptable at M2 volumes; superseded reviews may need pruning.
- **Dependency weight.** New or heavier packages: `pymupdf`, `python-docx`, `lxml` (for the oracle), and `unstructured` in elements mode.

### Open questions for the user

1. **Rejected uploads.** Keep the file and mark it `rejected` (proposed, following M1's transparency), or delete it as the capstone did?
2. **Curator view.** M1's X9 limits the curator to metadata, but AI-23.3 asks for validation results and a diff. The proposal is metadata plus a review summary, with read-only chunk text on demand. Is that acceptable?
3. **Auto-approve.** Should a setting (for example `REVIEW_REQUIRED=false`) or a trusted role skip the review gate for user documents?
4. **AUTOSAR PDFs.** Does M2 need the full AUTOSAR parser as an optional adapter, with cover-page detection routing to it, or is the generic PDF parser enough?
5. **Default sizes.** The capstone uses a 400-token target and an 800-token maximum; M1 uses 1000 characters (about 250 tokens). Keep the capstone values until P6's evaluation tunes them?
6. **Re-chunk choices.** During review, may the owner choose any strategy, including `semantic` (which costs embedding calls), or only strategies that make no model calls?
7. **Spreadsheets and slides.** Is `.csv` enough for M2, leaving `.xlsx` and `.pptx` for Milestone 3?

### Milestone 3 next steps

- **More input types (AI-17):** OCR or a vision model for scanned PDFs, images and DOCX pictures; `.xlsx`, `.pptx` and video transcripts.
- **Diagrams:** PlantUML diagram reconstruction generalised beyond AUTOSAR.
- **Web pages (AI-18):** full readability extraction and scheduled re-fetch for freshness.
- **Versions (AI-16.3):** keep old versions side by side instead of replacing them.
- **Background ingestion** for large uploads (Celery / Redis, D6).
- **Approval:** a second approver for core knowledge (BE-05 §5.5) and the full AI-23.2 validation checks (LLM source-authenticity and coherence scoring).
