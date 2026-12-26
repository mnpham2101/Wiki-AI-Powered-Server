# Phase 3 — Splitting / Chunking with Multiple Strategies

Plan: `split-documents-into-typed-chunks`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-16)

---

## 1. Introduction

### What this phase does

Phase 3 turns parsed documents into **chunks**: small `langchain_core.documents.Document`s that Phase 4 embeds into Chroma. It offers eight strategies, one per teaching goal, all behind one dispatcher and one HTTP endpoint:

| Strategy name (§3.7) | What it does | Course API |
|---|---|---|
| `recursive_paragraph` | splits prose at blank lines first (`"\n\n"` → `"\n"` → `" "` → `""`) | `RecursiveCharacterTextSplitter` — *rag-with-langchain.md §Chunking strategy, §1.3* |
| `recursive_section` | splits markdown at headings; stores the heading in `section` | `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN)` — *rag-with-langchain.md "By language type … Markdown"* |
| `text_image` | `![alt](src)` and inline `<svg>` → `image` chunks; the rest → `text` chunks | stdlib `re` + `RecursiveCharacterTextSplitter` |
| `table_text` | each markdown pipe table / HTML `<table>` → one `table` chunk; header columns in metadata | stdlib `re` + `RecursiveCharacterTextSplitter` |
| `token` | fixed token windows with overlap; `token_count` in metadata | `TokenTextSplitter` + `tiktoken.encoding_for_model()` — *graph-rag-with-langchain.md §1.2, curriculum-reference §2/§4* |
| `code_language` | source files split at `class` / `def` / `function` boundaries | `RecursiveCharacterTextSplitter.from_language(Language.PYTHON / JS …)` — *rag-with-langchain.md* |
| `code_mixed` | fenced code → `code` chunks via `from_language` by fence tag; images → `image`; prose → `text` | stdlib `re` + the two splitters above |
| `semantic` | splits where sentence embeddings change sharply | `langchain_experimental.text_splitter.SemanticChunker` — *rag-with-langchain.md "Semantic splitting"; curriculum-reference §4* |

**Scope guard (grading note 2):** we use only the splitters and methods named in the notes, `split_text()` (*rag-with-langchain.md §1.3 table*), and constructor arguments shown there (`chunk_size`, `chunk_overlap`). The *Exceptions* listed below are the only additions. `MarkdownHeaderTextSplitter`, `HTMLHeaderTextSplitter`, `model_name=` on `TokenTextSplitter`, and every other splitter are **not used**. `encoding_name=` is used only as the opt-in argument added by TASK-M1-P3-13; the default path stays course-default `gpt2`.

| Exception | Why |
|---|---|
| `SemanticChunker(buffer_size=, breakpoint_threshold_type=, breakpoint_threshold_amount=)` | The notes explain *what* a "semantic break" is but show no constructor. These are the class's own knobs for "where the similarity drops sharply". The defaults stay as they are; tests set them so the breakpoints are predictable (see TASK-M1-P3-10). |
| stdlib `re` | Detects image references, inline SVG, tables and code fences. Plain Python; no extra library. |

### Inputs from other phases

| From | What | Used by |
|---|---|---|
| **P0** §3.6 | logger `ai.chunking`, line format `event=chunk.done key=value …` | every wrapper |
| **P0** §3.7 | `Document` exchange shape; chunk metadata keys `content_type`, `strategy`, `chunk_index`, `section`, `language`; Chroma-safe scalar values only | every wrapper |
| **P0** §3.4 | `POST /ai/chunk` `{text, strategy, params?, metadata?}` → `{chunks:[{page_content, metadata}]}` | TASK-M1-P3-12 |
| **P0** P0-03/P0-06 | `.venv`, `AI/pytest.ini` (`pythonpath = .`, marker `live`), `ai/api/app.py:create_app()` | all tests, TASK-M1-P3-12 |
| **P1B** §3.8 | `ai/llm/fakes.py: FakeEmbeddings` (offline) and `ai/llm/client.py: get_embeddings()` (live: `EMBEDDING_MODEL` via `LLM_BASE_URL` + `EMBEDDING_API_KEY`) | TASK-M1-P3-10 |
| **P2** | `list[Document]` whose `page_content` is the **raw markdown text** (image references and `<svg>` kept in place) and whose metadata has `source`, `file_type`, optional `page` and `image_refs` (JSON string) | all wrappers (they read only `page_content`; parent metadata is copied to each chunk) |

Phase 3 never parses files. Tests build `Document`s directly from the mock assets with `Path.read_text(encoding="utf-8")`, so Phase 3 can be built **before Phase 2 is finished**. `read_text` also turns Windows CRLF checkouts (`core.autocrlf=true`) into `\n`.

### Outputs of this phase

| Output | Consumer |
|---|---|
| `ai/chunking/dispatcher.py: chunk(documents, strategy, **params) -> list[Document]` and `chunk_text(text, strategy, metadata=None, **params)` | **P4** `UserDocumentStore` (in-process), P6 |
| Chunk `Document`s: the parent metadata plus §3.7 keys plus the strategy keys below | P4 (ids `f"{doc_id}:v{version}:{chunk_index}"`; `chunk_index` restarts at 0 for **each** input document) |
| `POST /ai/chunk` | manual inspection; backend tools later |
| `ai/chunking/base.py: format_chunks()` | every test prints chunks with it; useful for P4/P6 debugging |

**Metadata added by Phase 3 (contract extension, all Chroma-safe):**

| Key | Type | Set by | Example |
|---|---|---|---|
| `content_type` | str | all | `text` \| `image` \| `table` \| `code` |
| `strategy` | str | all | `code_mixed` |
| `chunk_index` | int | all | `3` |
| `section` | str | all (`""` except `recursive_section`) | `## Boarding Rules` |
| `language` | str | all (`""` except code chunks) | `python`, `js` (the value of LangChain's `Language` enum) |
| `image_src` | str | image chunks | `observatory-dome.svg`, `inline-svg` |
| `image_alt` | str | image chunks | alt text, or the inline SVG's `<title>` |
| `table_format` | str | table chunks | `pipe` \| `html` |
| `table_columns` | str (JSON list) | table chunks | `["Service", "Price (EUR)", "Duration"]` |
| `table_rows` | int | table chunks | `3` (data rows, header excluded) |
| `token_count` | int | `token` chunks | `100` |

**Decision** for P4's default when embedding an uploaded file (open question 3, resolved): `recursive_section` for `md`/`html`/`web`, `recursive_paragraph` for `pdf`/`svg`. P4 owns that choice and passes it to `chunk()`.

### Data-flow diagram

![Phase 3 chunking data flow](../../../assets/phase-3-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **3.1 Foundation** | P3-01 mock assets (already created with this plan, only needs committing) → P3-02 shared helpers + regex patterns | sequential |
| **3.2 Strategies** | P3-03 paragraph · P3-04 section · P3-05 text/image · P3-06 table/text · P3-07 token · P3-08 code language · P3-10 semantic | **all parallel** after P3-02 (each owns its own module + test file). P3-10 also needs P1B's `fakes.py`/`client.py` |
| **3.3 Composite** | P3-09 code mixed | after P3-05 and P3-08 (reuses `image_fields`, `resolve_language`, `split_code`) |
| **3.4 Exposure** | P3-11 dispatcher → P3-12 `POST /ai/chunk` | sequential, after 3.2 + 3.3 |

**Parallelism:** Phase 3 can start as soon as P0-06 is done. It runs in parallel with P1A, P2 and most of P1B; only P3-10 waits for P1B's fakes. Inside the phase, seven dev-agents can work at once in subphase 3.2. They share no files: each task touches only `ai/chunking/<own>.py` and `tests/test-scripts/test_chunk_<own>.py`.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P3-01 | Mock chunking documents and code samples | M1-R08…R13 | AI-17, CORE-02 |
| TASK-M1-P3-02 | Shared chunk helpers and block patterns | M1-R08…R13 | AI-17 |
| TASK-M1-P3-03 | Recursive chunking at paragraphs | M1-R08 | AI-17 ("chunk like markdown"), CORE-02 |
| TASK-M1-P3-04 | Recursive chunking at sections | M1-R08 | AI-17, CORE-02 |
| TASK-M1-P3-05 | Images chunked separately from text | M1-R09 | AI-03 (multi-modal: images, diagrams), AI-17 (images) |
| TASK-M1-P3-06 | Tables chunked separately from text | M1-R10 | AI-03 (multi-modal: tables), AI-17 (tabular data, column headers as metadata) |
| TASK-M1-P3-07 | Token chunking | M1-R11 | AI-17, CORE-02 |
| TASK-M1-P3-08 | Chunking by programming language | M1-R12 | AI-17 |
| TASK-M1-P3-09 | Code snippets separated from text and images | M1-R12 | AI-03, AI-17 |
| TASK-M1-P3-10 | Semantic chunking | M1-R13 | AI-03 (retrieval quality), CORE-02 |
| TASK-M1-P3-11 | Strategy dispatcher | M1-R08…R13 | AI-17 |
| TASK-M1-P3-12 | `POST /ai/chunk` endpoint | M1-R08…R13 | AI-17, BE↔AI isolation (P0 D1/D3) |
| TASK-M1-P3-13 | Optional `encoding_name` for token chunking | M1-R11 | AI-17 (token counts matching the embedding model) |

### Conventions for every task

- **Location** (P0 §3.1): code in `AI-Harness/AI/ai/chunking/`, tests in `AI-Harness/AI/tests/test-scripts/test_chunk_*.py`, mock inputs in `AI/tests/test-assets/p3-chunking/` and `AI/tests/test-scripts/samples/`.
- **Every test prints** each chunk's content and metadata with `print(format_chunks(chunks))`. Run with `-s` to see it. Each test asserts chunk counts, `content_type` and metadata, and checks `is_chroma_safe(metadata)`.
- **Run tests** (PowerShell, from `AI-Harness/`; pytest finds `AI/pytest.ini` from the path, so `pythonpath = .` points at `AI/`):

```powershell
.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_<name>.py -s -v
```

- **Log line** for every wrapper call (logger `ai.chunking`), asserted with `caplog`:

```
2026-12-11 10:58:42,762 | INFO  | ai.chunking | event=chunk.done strategy=<name> input_docs=<n> chunks=<m>
```

- **Verified during planning:** every code and test snippet below was run in a throwaway prototype (langchain-core 1.9.4, langchain-text-splitters 1.2.0, langchain-experimental 0.4.2, tiktoken 0.14.0, Python 3.12). Result: **31 passed, 1 deselected (live)**. The printed outputs shown are the real outputs.
- `langchain-experimental` 0.4.x prints a `DeprecationWarning` ("being sunset"). It is harmless. P0-03 may add `filterwarnings = ignore::DeprecationWarning:langchain_experimental.*` to `AI/pytest.ini`.

---

## 2. Tasks

### TASK-M1-P3-01 — Mock chunking documents and code samples

- **Objective:** commit fictional, distinctive inputs that give each strategy a predictable result.
- **Files (already created with this plan):**

| File | Designed for | Key facts used by assertions |
|---|---|---|
| `AI/tests/test-assets/p3-chunking/sections_handbook.md` | P3-03, P3-04 | H1 + 4 `##` sections × 2 paragraphs. Paragraph lengths are tuned so that at `chunk_size=200` each heading stays with the paragraph **after** it (9 chunks), and at `chunk_size=400` each section is one chunk (5 chunks) |
| `.../images_observatory.md` | P3-05 | 2 markdown image refs (one with a `"title"`), 1 inline `<svg>` with `<title>`, 4 prose blocks |
| `.../observatory-dome.svg` | P3-05 | the diagram referenced by `images_observatory.md` (test asserts it exists) |
| `.../tables_workshop.md` | P3-06 | 2 pipe tables (3 data rows each) between 3 paragraphs |
| `.../prose_lighthouse.md` | P3-07 | 518 gpt2 tokens of prose (gives 7 chunks at 100/20) |
| `.../code_lockers_guide.md` | P3-09 | 1 image, a ```` ```python ```` fence, a ```` ```javascript ```` fence, 4 prose blocks |
| `.../semantic_topics.md` | P3-10 | 3 topics × 5 sentences (coffee brewing, volcano geology, tax filing). Vocabulary is heavy and topic-specific, with no shared content words across topics |
| `AI/tests/test-scripts/samples/sample_inventory.py` | P3-08 | `@dataclass class SeedPacket`, `class GreenhouseInventory` (4 methods), 2 top-level functions |
| `AI/tests/test-scripts/samples/sample_cart.js` | P3-08 | `class MoonberryCart` (3 methods), 2 `function`s, 1 `const` arrow function |

  The `sample_*` names keep pytest from collecting them (pytest only collects `test_*.py`).
- **Tests:** `python -c "import xml.etree.ElementTree as E; E.parse('AI/tests/test-assets/p3-chunking/observatory-dome.svg'); print('svg ok')"` → `svg ok`. The assets are then used by P3-03…P3-10.
- **Do not edit** the asset texts without re-running the affected tests: the chunk counts depend on exact paragraph lengths (sections_handbook) and on the hashed vocabulary (semantic_topics).
- **Dependencies:** P0-01 · **Parallel:** yes
- **Commit:** `test(chunking): add phase-3 mock docs and code samples [TASK-M1-P3-01]`

---

### TASK-M1-P3-02 — Shared chunk helpers and block patterns

- **Objective:** one place that builds §3.7 metadata, logs `event=chunk.done`, prints chunks, and finds image/table/code blocks.
- **Files:** create `AI/ai/chunking/__init__.py`, `AI/ai/chunking/base.py`, `AI/ai/chunking/patterns.py`; test `AI/tests/test-scripts/test_chunk_base.py`.

```python
# AI/ai/chunking/__init__.py
"""Phase 3 chunking strategies. Import the dispatcher from ai.chunking.dispatcher."""
```

```python
# AI/ai/chunking/base.py
"""Helpers shared by every chunking strategy (Phase 0 §3.7 chunk metadata)."""
import json
import logging

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

log = logging.getLogger("ai.chunking")


def make_chunk(parent: Document, content: str, strategy: str, chunk_index: int,
               content_type: str = "text", section: str = "", language: str = "",
               **extra) -> Document:
    metadata = dict(parent.metadata)
    metadata.update(content_type=content_type, strategy=strategy, chunk_index=chunk_index,
                    section=section, language=language, **extra)
    return Document(page_content=content, metadata=metadata)


def split_plain_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_text(text)


def split_segments(text: str, pattern) -> list[tuple[str, str, object]]:
    """Cut text into ("text", str, None) and ("match", str, re.Match) pieces in document order."""
    segments, pos = [], 0
    for match in pattern.finditer(text):
        if text[pos:match.start()].strip():
            segments.append(("text", text[pos:match.start()], None))
        segments.append(("match", match.group(0), match))
        pos = match.end()
    if text[pos:].strip():
        segments.append(("text", text[pos:], None))
    return segments


def log_done(strategy: str, documents: list[Document], chunks: list[Document]) -> list[Document]:
    log.info("event=chunk.done strategy=%s input_docs=%d chunks=%d",
             strategy, len(documents), len(chunks))
    return chunks


def is_chroma_safe(metadata: dict) -> bool:
    return all(isinstance(v, (str, int, float, bool)) for v in metadata.values())


def format_chunks(chunks: list[Document]) -> str:
    lines = []
    for c in chunks:
        m = c.metadata
        lines.append(f"--- chunk {m['chunk_index']} | {m['content_type']} | {len(c.page_content)} chars")
        lines.append(c.page_content)
        lines.append("metadata: " + json.dumps(m, ensure_ascii=False, sort_keys=True))
    return "\n".join(lines)
```

```python
# AI/ai/chunking/patterns.py
"""Regular expressions (stdlib re) that find non-prose blocks in raw markdown."""
import re

HEADING_RE = re.compile(r"^#{1,6} [^\n]+", re.M)

IMAGE_RE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+\"[^\"]*\")?\)"   # ![alt](src "title")
    r"|(?P<svg><svg\b.*?</svg>)",                                   # inline <svg>…</svg>
    re.S | re.I,
)
SVG_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)

TABLE_RE = re.compile(
    r"(?P<pipe>^\|[^\n]*\|[ \t]*\n\|[ \t:|-]+\|[ \t]*\n(?:\|[^\n]*\|[ \t]*(?:\n|\Z))*)"
    r"|(?P<html><table\b.*?</table>)",
    re.M | re.S | re.I,
)
HTML_CELL_RE = re.compile(r"<th\b[^>]*>(.*?)</th>", re.S | re.I)

FENCE_RE = re.compile(r"^```(?P<lang>[\w+#-]*)[ \t]*\n(?P<code>.*?)^```[ \t]*$", re.M | re.S)
```

  Notes: the pipe-table branch uses `[^\n]*` rather than `.*` because `TABLE_RE` is compiled with `re.S` for the HTML branch. A pipe table needs a `|---|` separator line, so a stray line containing `|` in prose is never taken for a table.
- **Tests** (`test_chunk_base.py`):

```python
import re

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe, log_done, make_chunk, split_segments


def test_make_chunk_adds_contract_keys_and_keeps_parent_metadata():
    parent = Document(page_content="x", metadata={"source": "a.md", "file_type": "md"})
    chunk = make_chunk(parent, "hello", "recursive_paragraph", 3)
    print(format_chunks([chunk]))
    assert chunk.metadata == {"source": "a.md", "file_type": "md", "content_type": "text",
                              "strategy": "recursive_paragraph", "chunk_index": 3,
                              "section": "", "language": ""}
    assert parent.metadata == {"source": "a.md", "file_type": "md"}


def test_is_chroma_safe_rejects_none_and_lists():
    assert is_chroma_safe({"a": "x", "b": 1, "c": 0.5, "d": True})
    assert not is_chroma_safe({"a": None})
    assert not is_chroma_safe({"a": ["x"]})


def test_split_segments_keeps_order_and_drops_blank_text():
    segments = split_segments("intro\n[X]\n\n[Y]\noutro", re.compile(r"\[\w\]"))
    print([(kind, text) for kind, text, _ in segments])
    assert [(kind, text) for kind, text, _ in segments] == [
        ("text", "intro\n"), ("match", "[X]"), ("match", "[Y]"), ("text", "\noutro")]


def test_log_done_writes_event_line(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    log_done("token", [Document(page_content="a")], [])
    assert "event=chunk.done strategy=token input_docs=1 chunks=0" in caplog.text
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_base.py -s -v` → `4 passed`. Printed:

```
--- chunk 3 | text | 5 chars
hello
metadata: {"chunk_index": 3, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "a.md", "strategy": "recursive_paragraph"}
[('text', 'intro\n'), ('match', '[X]'), ('match', '[Y]'), ('text', '\noutro')]
```

- **Dependencies:** P0-03, P0-05 · **Parallel:** no (root of 3.2)
- **Commit:** `feat(chunking): add shared chunk helpers and patterns [TASK-M1-P3-02]`

---

### TASK-M1-P3-03 — Recursive chunking at paragraphs (M1-R08)

- **Objective:** `chunk_by_paragraph(documents)` splits prose at blank lines with `RecursiveCharacterTextSplitter`, so no paragraph is cut mid-sentence while it fits in `chunk_size`.
- **Course source:** *rag-with-langchain.md §Chunking strategy ("By characters recursively — tries `"\n\n"` → `"\n"` → `" "` → `""`") and §1.3* (constructor, `split_text` vs `split_documents`). The course defaults of 1000/200 are kept as function defaults.
- **Files:** create `AI/ai/chunking/paragraph.py`; test `AI/tests/test-scripts/test_chunk_paragraph.py`.

```python
# AI/ai/chunking/paragraph.py
"""M1-R08 — recursive chunking at paragraph boundaries ("\n\n" first)."""
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ai.chunking.base import log_done, make_chunk

STRATEGY = "recursive_paragraph"


def chunk_by_paragraph(documents: list[Document], chunk_size: int = 1000,
                       chunk_overlap: int = 200) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i))
    return log_done(STRATEGY, documents, chunks)
```

  Why `split_text` per document rather than `split_documents(documents)`: `chunk_index` must restart at 0 for each source document (P4 chunk ids). Both methods are taught; `make_chunk` copies the parent metadata just as `split_documents` would.
  **Behaviour to know:** the splitter *packs* consecutive paragraphs into one chunk while they fit in `chunk_size`. A heading is just a short paragraph, so it can be packed with either neighbour. The handbook asset is tuned so that at 200 characters each heading lands with the paragraph after it. For guaranteed heading-aware chunks, use `recursive_section`.
- **Tests:**

```python
from pathlib import Path

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.paragraph import chunk_by_paragraph

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_paragraph_chunks_keep_every_paragraph_whole(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    doc = load("sections_handbook.md")
    chunks = chunk_by_paragraph([doc], chunk_size=200, chunk_overlap=0)
    print(format_chunks(chunks))

    assert len(chunks) == 9
    paragraphs = [p.strip() for p in doc.page_content.split("\n\n") if p.strip() and not p.startswith("#")]
    for paragraph in paragraphs:
        assert sum(paragraph in c.page_content for c in chunks) == 1, paragraph
    assert chunks[1].page_content.startswith("## Membership Fees\n\nAdult members pay 48 tidecoins")
    assert chunks[2].page_content.startswith("A member who pays late")
    assert [c.metadata["chunk_index"] for c in chunks] == list(range(9))
    for c in chunks:
        assert c.metadata["strategy"] == "recursive_paragraph"
        assert c.metadata["content_type"] == "text"
        assert c.metadata["source"] == "sections_handbook.md"
        assert len(c.page_content) <= 200
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=recursive_paragraph input_docs=1 chunks=9" in caplog.text


def test_chunk_index_restarts_for_each_document():
    a = Document(page_content="Alpha one.\n\nAlpha two.", metadata={"source": "a.md"})
    b = Document(page_content="Beta one.", metadata={"source": "b.md"})
    chunks = chunk_by_paragraph([a, b], chunk_size=12, chunk_overlap=0)
    print(format_chunks(chunks))
    assert [(c.metadata["source"], c.metadata["chunk_index"]) for c in chunks] == [
        ("a.md", 0), ("a.md", 1), ("b.md", 0)]
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_paragraph.py -s -v` → `2 passed`. Printed (first test, chunks 0–3 of 9):

```
--- chunk 0 | text | 184 chars
# Lumen Bay Ferry Cooperative Handbook

The Lumen Bay Ferry Cooperative runs three island routes from Pier 3 every day. This edition was approved by the member council on 4 March 2026.
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "sections_handbook.md", "strategy": "recursive_paragraph"}
--- chunk 1 | text | 146 chars
## Membership Fees

Adult members pay 48 tidecoins per quarter. Members under 18 or over 70 pay 19 tidecoins per quarter, due on the first Monday.
metadata: {"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "sections_handbook.md", "strategy": "recursive_paragraph"}
--- chunk 2 | text | 189 chars
A member who pays late is charged a flat penalty of 6 tidecoins. After two late quarters in a row the boarding card is paused until the Pier 3 office clears the outstanding balance in full.
metadata: {"chunk_index": 2, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "sections_handbook.md", "strategy": "recursive_paragraph"}
--- chunk 3 | text | 137 chars
## Boarding Rules

Boarding closes exactly 7 minutes before departure. Bicycles board first through the green ramp, then foot passengers.
metadata: {"chunk_index": 3, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "sections_handbook.md", "strategy": "recursive_paragraph"}
… chunks 4–8: Dogs… · ## Lost Property… · To reclaim… · ## Storm Cancellations… · Tickets…
```

  Log: `… | INFO  | ai.chunking | event=chunk.done strategy=recursive_paragraph input_docs=1 chunks=9`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): add recursive paragraph chunking [TASK-M1-P3-03]`

---

### TASK-M1-P3-04 — Recursive chunking at sections (M1-R08)

- **Objective:** `chunk_by_section(documents)` splits markdown at headings and records the heading each chunk belongs to in `section`.
- **Course source:** *rag-with-langchain.md "By language type — `from_language()` … Supported languages include Python, JavaScript, Markdown, HTML"*. `Language.MARKDOWN` separators try `\n#{1,6} ` (headings) first, then code-block ends, horizontal rules, then `\n\n`, `\n`, `" "`, `""`. The heading stays at the **start** of the chunk because the splitter keeps separators by default.
- **Files:** create `AI/ai/chunking/section.py`; test `AI/tests/test-scripts/test_chunk_section.py`.

```python
# AI/ai/chunking/section.py
"""M1-R08 — recursive chunking at markdown section headings."""
from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from ai.chunking.base import log_done, make_chunk
from ai.chunking.patterns import HEADING_RE

STRATEGY = "recursive_section"


def chunk_by_section(documents: list[Document], chunk_size: int = 1000,
                     chunk_overlap: int = 0) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter.from_language(
        Language.MARKDOWN, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = []
    for doc in documents:
        current = ""
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            starts_with = HEADING_RE.match(piece)
            section = starts_with.group(0) if starts_with else current
            headings = HEADING_RE.findall(piece)
            current = headings[-1] if headings else current
            chunks.append(make_chunk(doc, piece, STRATEGY, i, section=section))
    return log_done(STRATEGY, documents, chunks)
```

  `chunk_overlap` defaults to 0 because overlap would push the tail of one section into the head of the next and blur `section`. A section longer than `chunk_size` is sub-split at paragraphs, and its continuation chunks inherit the heading (`current`). Small neighbouring sections are packed together if they fit; the third test shows this.
- **Tests:**

```python
from pathlib import Path

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.section import chunk_by_section

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"
HEADINGS = ["# Lumen Bay Ferry Cooperative Handbook", "## Membership Fees", "## Boarding Rules",
            "## Lost Property", "## Storm Cancellations"]


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_one_chunk_per_section(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=400)
    print(format_chunks(chunks))

    assert len(chunks) == 5
    assert [c.metadata["section"] for c in chunks] == HEADINGS
    for c in chunks:
        assert c.page_content.startswith(c.metadata["section"])
        assert c.metadata["strategy"] == "recursive_section"
        assert is_chroma_safe(c.metadata)
    assert "48 tidecoins" in chunks[1].page_content
    assert "7 minutes" in chunks[2].page_content
    assert "event=chunk.done strategy=recursive_section input_docs=1 chunks=5" in caplog.text


def test_long_section_is_split_and_keeps_its_heading_in_metadata():
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=200)
    print(format_chunks(chunks))
    assert len(chunks) == 9
    assert [c.metadata["section"] for c in chunks] == [HEADINGS[0]] + [h for h in HEADINGS[1:] for _ in (1, 2)]
    assert chunks[2].page_content.startswith("A member who pays late")
    assert chunks[2].metadata["section"] == "## Membership Fees"


def test_small_sections_merge_when_chunk_size_allows():
    chunks = chunk_by_section([load("sections_handbook.md")], chunk_size=600)
    print(format_chunks(chunks))
    assert len(chunks) == 4
    assert chunks[0].metadata["section"] == HEADINGS[0]
    assert "## Membership Fees" in chunks[0].page_content
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_section.py -s -v` → `3 passed`. Printed (first test, 5 chunks; bodies shortened with `…`):

```
--- chunk 0 | text | 184 chars
# Lumen Bay Ferry Cooperative Handbook

The Lumen Bay Ferry Cooperative runs three island routes from Pier 3 every day. …
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "# Lumen Bay Ferry Cooperative Handbook", "source": "sections_handbook.md", "strategy": "recursive_section"}
--- chunk 1 | text | 337 chars
## Membership Fees

Adult members pay 48 tidecoins per quarter. …

A member who pays late is charged a flat penalty of 6 tidecoins. …
metadata: {"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "## Membership Fees", "source": "sections_handbook.md", "strategy": "recursive_section"}
--- chunk 2 | text | 329 chars
## Boarding Rules
…
metadata: {… "section": "## Boarding Rules", …}
--- chunk 3 | text | 331 chars
## Lost Property
…
--- chunk 4 | text | 291 chars
## Storm Cancellations
…
```

  Second test, chunk 2 (continuation keeps its heading):

```
--- chunk 2 | text | 189 chars
A member who pays late is charged a flat penalty of 6 tidecoins. After two late quarters in a row the boarding card is paused until the Pier 3 office clears the outstanding balance in full.
metadata: {"chunk_index": 2, "content_type": "text", "file_type": "md", "language": "", "section": "## Membership Fees", "source": "sections_handbook.md", "strategy": "recursive_section"}
```

  Log: `event=chunk.done strategy=recursive_section input_docs=1 chunks=5`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): add recursive section chunking [TASK-M1-P3-04]`

---

### TASK-M1-P3-05 — Images chunked separately from text (M1-R09)

- **Objective:** `chunk_text_and_images(documents)` turns every markdown image reference and every inline `<svg>` into its own `content_type="image"` chunk carrying `image_src`/`image_alt`, and splits the prose between them into `text` chunks.
- **Course source:** stdlib `re` for detection; `RecursiveCharacterTextSplitter` (via `split_plain_text`) for prose. Image files are **never opened**. The chunk keeps the raw reference, or raw SVG markup, so later phases can render it. Image understanding (OCR/vision) is out of M1 scope.
- **Files:** create `AI/ai/chunking/text_image.py`; test `AI/tests/test-scripts/test_chunk_text_image.py`.

```python
# AI/ai/chunking/text_image.py
"""M1-R09 — image references and inline SVG become image chunks; prose becomes text chunks."""
from langchain_core.documents import Document

from ai.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai.chunking.patterns import IMAGE_RE, SVG_TITLE_RE

STRATEGY = "text_image"


def image_fields(match) -> dict:
    if match.group("svg"):
        title = SVG_TITLE_RE.search(match.group("svg"))
        return {"image_src": "inline-svg", "image_alt": title.group(1).strip() if title else ""}
    return {"image_src": match.group("src"), "image_alt": match.group("alt")}


def chunk_text_and_images(documents: list[Document], chunk_size: int = 1000,
                          chunk_overlap: int = 200) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, IMAGE_RE):
            if kind == "match":
                pieces.append((content.strip(), "image", image_fields(match)))
            else:
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
```

- **Tests:**

```python
from pathlib import Path

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.text_image import chunk_text_and_images

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_images_and_text_become_separate_chunks(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_text_and_images([load("images_observatory.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == [
        "text", "image", "text", "image", "text", "image", "text"]
    images = [c for c in chunks if c.metadata["content_type"] == "image"]
    assert [(c.metadata["image_src"], c.metadata["image_alt"]) for c in images] == [
        ("observatory-dome.svg", "Cross-section of the Halvard dome"),
        ("images/halvard-mount.png", "Telescope mount photo"),
        ("inline-svg", "Star chart of the Kestrel Ridge horizon"),
    ]
    assert (ASSETS / images[0].metadata["image_src"]).exists()
    assert images[2].page_content.startswith("<svg") and images[2].page_content.endswith("</svg>")
    for c in chunks:
        assert c.metadata["strategy"] == "text_image"
        assert is_chroma_safe(c.metadata)
        if c.metadata["content_type"] == "text":
            assert "![" not in c.page_content and "<svg" not in c.page_content
    assert "14 crowns" in chunks[-1].page_content
    assert "event=chunk.done strategy=text_image input_docs=1 chunks=7" in caplog.text


def test_document_without_images_gives_only_text_chunks():
    doc = Document(page_content="Plain prose only.\n\nNo pictures here.", metadata={"source": "plain.md"})
    chunks = chunk_text_and_images([doc])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text"]
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_text_image.py -s -v` → `2 passed`. Printed (first test):

```
--- chunk 0 | text | 214 chars
# Kestrel Ridge Observatory Visitor Guide

Kestrel Ridge Observatory opens to visitors every Thursday night from 21:00. The main dome houses the Halvard 1.2 metre reflector, built in 1987 by the glassworks of Odda.
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "images_observatory.md", "strategy": "text_image"}
--- chunk 1 | image | 58 chars
![Cross-section of the Halvard dome](observatory-dome.svg)
metadata: {"chunk_index": 1, "content_type": "image", "file_type": "md", "image_alt": "Cross-section of the Halvard dome", "image_src": "observatory-dome.svg", "language": "", "section": "", "source": "images_observatory.md", "strategy": "text_image"}
--- chunk 2 | text | 153 chars
The dome rotates on 36 steel wheels and turns a full circle in 4 minutes. Visitors stand on the lower gallery while the slit opens towards the night sky.
metadata: {"chunk_index": 2, "content_type": "text", …}
--- chunk 3 | image | 66 chars
![Telescope mount photo](images/halvard-mount.png "Halvard mount")
metadata: {"chunk_index": 3, "content_type": "image", "file_type": "md", "image_alt": "Telescope mount photo", "image_src": "images/halvard-mount.png", "language": "", "section": "", "source": "images_observatory.md", "strategy": "text_image"}
--- chunk 4 | text | 73 chars
Before the tour, staff show a hand-drawn star chart of the ridge horizon.
metadata: {"chunk_index": 4, "content_type": "text", …}
--- chunk 5 | image | 425 chars
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60" width="120" height="60">
  <title>Star chart of the Kestrel Ridge horizon</title>
  …
</svg>
metadata: {"chunk_index": 5, "content_type": "image", "file_type": "md", "image_alt": "Star chart of the Kestrel Ridge horizon", "image_src": "inline-svg", "language": "", "section": "", "source": "images_observatory.md", "strategy": "text_image"}
--- chunk 6 | text | 118 chars
Tickets cost 14 crowns for adults and 6 crowns for children. Warm clothing is required because the dome is not heated.
metadata: {"chunk_index": 6, "content_type": "text", …}
```

  Log: `event=chunk.done strategy=text_image input_docs=1 chunks=7`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): chunk images separately from text [TASK-M1-P3-05]`

---

### TASK-M1-P3-06 — Tables chunked separately from text (M1-R10)

- **Objective:** `chunk_tables_and_text(documents)` turns each markdown pipe table, and each HTML `<table>`, into exactly one `table` chunk. The header columns go in metadata as a JSON string, plus the data-row count.
- **Course source:** stdlib `re` + `json`; prose via `RecursiveCharacterTextSplitter`. A whole table is kept in one chunk because splitting rows away from their header makes them unreadable (AI-03 multi-modal; AI-17 "column headers as metadata").
- **Files:** create `AI/ai/chunking/table_text.py`; test `AI/tests/test-scripts/test_chunk_table_text.py`.

```python
# AI/ai/chunking/table_text.py
"""M1-R10 — each markdown pipe table or HTML <table> becomes one table chunk."""
import json

from langchain_core.documents import Document

from ai.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai.chunking.patterns import HTML_CELL_RE, TABLE_RE

STRATEGY = "table_text"


def table_fields(match) -> dict:
    if match.group("pipe"):
        lines = match.group("pipe").strip().splitlines()
        columns = [c.strip() for c in lines[0].strip().strip("|").split("|")]
        return {"table_format": "pipe", "table_columns": json.dumps(columns), "table_rows": len(lines) - 2}
    html = match.group("html")
    columns = [c.strip() for c in HTML_CELL_RE.findall(html)]
    rows = html.lower().count("<tr") - (1 if columns else 0)
    return {"table_format": "html", "table_columns": json.dumps(columns), "table_rows": rows}


def chunk_tables_and_text(documents: list[Document], chunk_size: int = 1000,
                          chunk_overlap: int = 200) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, TABLE_RE):
            if kind == "match":
                pieces.append((content.strip(), "table", table_fields(match)))
            else:
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
```

  A very large table stays one chunk even when it is longer than `chunk_size`. That is deliberate in M1; row-group splitting is a later improvement.
- **Tests:**

```python
import json
from pathlib import Path

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.table_text import chunk_tables_and_text

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_each_pipe_table_is_one_chunk(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_tables_and_text([load("tables_workshop.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text", "table", "text"]
    services, parts = chunks[1], chunks[3]
    assert json.loads(services.metadata["table_columns"]) == ["Service", "Price (EUR)", "Duration"]
    assert services.metadata["table_rows"] == 3
    assert "| Full winter service | 89 | 2 days |" in services.page_content
    assert json.loads(parts.metadata["table_columns"]) == ["Part", "Brand", "In stock"]
    assert "| Inner tube 28 inch | Pellow | 0 |" in parts.page_content
    for c in chunks:
        assert is_chroma_safe(c.metadata)
        if c.metadata["content_type"] == "text":
            assert "|---" not in c.page_content
    assert "event=chunk.done strategy=table_text input_docs=1 chunks=5" in caplog.text


def test_html_table_is_one_chunk():
    html = ("Opening hours below.\n\n<table><tr><th>Day</th><th>Hours</th></tr>"
            "<tr><td>Mon</td><td>9-17</td></tr><tr><td>Sat</td><td>10-14</td></tr></table>\n\n"
            "Closed on Sundays.")
    chunks = chunk_tables_and_text([Document(page_content=html, metadata={"source": "hours.html"})])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text"]
    assert chunks[1].metadata["table_format"] == "html"
    assert json.loads(chunks[1].metadata["table_columns"]) == ["Day", "Hours"]
    assert chunks[1].metadata["table_rows"] == 2
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_table_text.py -s -v` → `2 passed`. Printed (first test):

```
--- chunk 0 | text | 166 chars
# Glasswing Bicycle Workshop Service Menu

Glasswing Bicycle Workshop repairs city bikes and cargo bikes on Ferngate Lane. Prices below are valid from 1 January 2027.
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "tables_workshop.md", "strategy": "table_text"}
--- chunk 1 | table | 154 chars
| Service | Price (EUR) | Duration |
|---|---|---|
| Puncture repair | 12 | 20 min |
| Brake tune-up | 27 | 45 min |
| Full winter service | 89 | 2 days |
metadata: {"chunk_index": 1, "content_type": "table", "file_type": "md", "language": "", "section": "", "source": "tables_workshop.md", "strategy": "table_text", "table_columns": "[\"Service\", \"Price (EUR)\", \"Duration\"]", "table_format": "pipe", "table_rows": 3}
--- chunk 2 | text | 90 chars
Cargo bikes pay a 15 percent surcharge on every service because they need the large stand.
metadata: {"chunk_index": 2, "content_type": "text", …}
--- chunk 3 | table | 140 chars
| Part | Brand | In stock |
|---|---|---|
| Chain 9-speed | Ridgeway | 14 |
| Brake pads | Tamsin | 31 |
| Inner tube 28 inch | Pellow | 0 |
metadata: {"chunk_index": 3, "content_type": "table", "file_type": "md", "language": "", "section": "", "source": "tables_workshop.md", "strategy": "table_text", "table_columns": "[\"Part\", \"Brand\", \"In stock\"]", "table_format": "pipe", "table_rows": 3}
--- chunk 4 | text | 112 chars
Parts that show 0 in stock are ordered on Monday and arrive by Thursday. Ask Ines at the counter to reserve one.
metadata: {"chunk_index": 4, "content_type": "text", …}
```

  Log: `event=chunk.done strategy=table_text input_docs=1 chunks=5`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): chunk tables separately from text [TASK-M1-P3-06]`

---

### TASK-M1-P3-07 — Token chunking (M1-R11)

- **Objective:** `chunk_by_tokens(documents)` cuts text into fixed token windows with overlap and stores each chunk's `token_count`.
- **Course source:** *graph-rag-with-langchain.md §1.2* `TokenTextSplitter(chunk_size=100, chunk_overlap=20).split_documents(...)` (used here with the same defaults); *rag-with-langchain.md "By tokens … requires a tokenizer (e.g. tiktoken)"*; *curriculum-reference §2* `tiktoken.encoding_for_model()`. `TokenTextSplitter()` without arguments tokenizes with tiktoken's **`gpt2`** encoding. We count with `tiktoken.encoding_for_model("gpt2")`, the same encoding, so `token_count` matches the window. `encoding_name=`/`model_name=` are not taught and are not used (see Open questions).
- **Files:** create `AI/ai/chunking/tokens.py` (not `token.py`, to avoid confusion with the stdlib `token` module); test `AI/tests/test-scripts/test_chunk_tokens.py`.

```python
# AI/ai/chunking/tokens.py
"""M1-R11 — chunking by tokens with TokenTextSplitter (tiktoken tokenizer)."""
import tiktoken
from langchain_core.documents import Document
from langchain_text_splitters import TokenTextSplitter

from ai.chunking.base import log_done, make_chunk

STRATEGY = "token"
TOKENIZER_MODEL = "gpt2"   # TokenTextSplitter's default tiktoken encoding


def chunk_by_tokens(documents: list[Document], chunk_size: int = 100,
                    chunk_overlap: int = 20) -> list[Document]:
    splitter = TokenTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i, token_count=len(encoding.encode(piece))))
    return log_done(STRATEGY, documents, chunks)
```

  Token windows ignore sentences and words, so chunks start and end mid-sentence (e.g. `" can recognise it in daylight…"`). This is expected and is the point of the demonstration: *rag-with-langchain.md* rates this strategy "Context-aware: No".
  **Offline note:** tiktoken downloads the `gpt2` BPE files on first use and caches them in the OS temp folder. Run the test once with network access, or set `TIKTOKEN_CACHE_DIR` (see Open questions).
- **Tests:**

```python
from pathlib import Path

import tiktoken
from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.tokens import TOKENIZER_MODEL, chunk_by_tokens

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_token_chunks_have_fixed_token_size_and_overlap(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_tokens([load("prose_lighthouse.md")], chunk_size=100, chunk_overlap=20)
    print(format_chunks(chunks))

    assert len(chunks) == 7
    assert [c.metadata["token_count"] for c in chunks] == [100, 100, 100, 100, 100, 100, 38]
    encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
    for first, second in zip(chunks, chunks[1:]):
        assert encoding.encode(first.page_content)[-20:] == encoding.encode(second.page_content)[:20]
    for c in chunks:
        assert c.metadata["strategy"] == "token"
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=token input_docs=1 chunks=7" in caplog.text
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_tokens.py -s -v` → `1 passed`. Printed (chunks 0, 1 and 6 shown):

```
--- chunk 0 | text | 417 chars
# The Keeper's Log of Saltmarrow Lighthouse

Saltmarrow Lighthouse stands on a basalt shelf at the northern tip of Wrenhold Isle. … painted in three red bands so that fishing crews can recognise it in daylight from the Cormorant channel.

The original lamp burned colza
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 100}
--- chunk 1 | text | 449 chars
 can recognise it in daylight from the Cormorant channel.

The original lamp burned colza oil and needed trimming every four hours. … producing the light's signature
metadata: {"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 100}
…
--- chunk 6 | text | 183 chars
 countries. The tower itself opens to the public on the first Sunday of every month, when guides lead groups of twelve up the one hundred and sixty-four steps to the lantern gallery.

metadata: {"chunk_index": 6, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 38}
```

  Log: `event=chunk.done strategy=token input_docs=1 chunks=7`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): add token chunking with tiktoken [TASK-M1-P3-07]`

---

### TASK-M1-P3-08 — Chunking by programming language (M1-R12, part 1)

- **Objective:** `chunk_by_language(documents, language=None)` splits source code with language-aware separators. Python splits at `\nclass `, `\ndef `; JS at `\nfunction `, `\nconst `, `\nclass ` and similar. The language is detected from the `source` suffix or given explicitly.
- **Course source:** *rag-with-langchain.md "By language type — `RecursiveCharacterTextSplitter.from_language()` … keeps class and function definitions together"*; *curriculum-reference §4*.
- **Files:** create `AI/ai/chunking/code_language.py`; test `AI/tests/test-scripts/test_chunk_code_language.py`.

```python
# AI/ai/chunking/code_language.py
"""M1-R12 — source code split with RecursiveCharacterTextSplitter.from_language()."""
from pathlib import PurePath

from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from ai.chunking.base import log_done, make_chunk, split_plain_text

STRATEGY = "code_language"

ALIASES = {
    "python": Language.PYTHON, "py": Language.PYTHON,
    "javascript": Language.JS, "js": Language.JS, "jsx": Language.JS,
    "typescript": Language.TS, "ts": Language.TS,
    "java": Language.JAVA, "go": Language.GO, "rust": Language.RUST, "rs": Language.RUST,
    "cpp": Language.CPP, "c++": Language.CPP, "csharp": Language.CSHARP, "cs": Language.CSHARP,
    "c#": Language.CSHARP, "php": Language.PHP, "ruby": Language.RUBY, "rb": Language.RUBY,
    "html": Language.HTML, "markdown": Language.MARKDOWN, "md": Language.MARKDOWN,
}


def resolve_language(name: str | None) -> Language | None:
    return ALIASES.get((name or "").strip().lower())


def language_from_source(source: str) -> Language | None:
    return resolve_language(PurePath(source).suffix.lstrip("."))


def split_code(code: str, language: Language | None, chunk_size: int, chunk_overlap: int) -> list[str]:
    if language is None:
        return split_plain_text(code, chunk_size, chunk_overlap)
    splitter = RecursiveCharacterTextSplitter.from_language(
        language, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_text(code)


def chunk_by_language(documents: list[Document], language: str | None = None,
                      chunk_size: int = 400, chunk_overlap: int = 0) -> list[Document]:
    chunks = []
    for doc in documents:
        source = str(doc.metadata.get("source", ""))
        lang = resolve_language(language) if language else language_from_source(source)
        if lang is None:
            raise ValueError(f"cannot detect programming language of {source!r}; pass language=")
        for i, piece in enumerate(split_code(doc.page_content, lang, chunk_size, chunk_overlap)):
            chunks.append(make_chunk(doc, piece, STRATEGY, i, content_type="code", language=lang.value))
    return log_done(STRATEGY, documents, chunks)
```

  Behaviour to know: Python methods indented with 4 spaces are **not** `\n\tdef ` separators. A class therefore stays whole while it fits `chunk_size` (400 by default). Small neighbouring definitions are packed together, the same way as paragraphs.
- **Tests:**

```python
from pathlib import Path

import pytest
from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.code_language import chunk_by_language

SAMPLES = Path(__file__).resolve().parent / "samples"


def load(name: str) -> Document:
    path = SAMPLES / name
    return Document(page_content=path.read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": path.suffix.lstrip(".")})


def test_python_file_splits_at_class_and_def(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_by_language([load("sample_inventory.py")], chunk_size=400)
    print(format_chunks(chunks))

    assert len(chunks) == 3
    assert "class SeedPacket:" in chunks[0].page_content
    assert chunks[1].page_content.startswith("class GreenhouseInventory:")
    assert "def total_grams(self):" in chunks[1].page_content
    assert chunks[2].page_content.startswith("def restock_alert(")
    assert "def price_with_vat(" in chunks[2].page_content
    for c in chunks:
        assert (c.metadata["content_type"], c.metadata["language"], c.metadata["strategy"]) == (
            "code", "python", "code_language")
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=code_language input_docs=1 chunks=3" in caplog.text


def test_javascript_file_splits_at_class_and_function():
    chunks = chunk_by_language([load("sample_cart.js")], chunk_size=300)
    print(format_chunks(chunks))
    assert len(chunks) == 4
    assert chunks[1].page_content.startswith("class MoonberryCart {")
    assert chunks[1].page_content.rstrip().endswith("}")
    assert chunks[2].page_content.startswith("function applyMoonberryCoupon(")
    assert "const shippingFee" in chunks[2].page_content
    assert chunks[3].page_content.startswith("function checkoutSummary(")
    assert {c.metadata["language"] for c in chunks} == {"js"}


def test_unknown_language_raises():
    doc = Document(page_content="SELECT 1;", metadata={"source": "query.sql"})
    with pytest.raises(ValueError, match="cannot detect programming language"):
        chunk_by_language([doc])


def test_explicit_language_overrides_file_suffix():
    doc = Document(page_content="def ping():\n    return 'pong'\n", metadata={"source": "snippet.txt"})
    chunks = chunk_by_language([doc], language="python")
    print(format_chunks(chunks))
    assert chunks[0].metadata["language"] == "python"
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_code_language.py -s -v` → `4 passed`. Printed (first test):

```
--- chunk 0 | code | 212 chars
"""Mock source file for Phase 3 language chunking tests. Not a test module."""
from dataclasses import dataclass


@dataclass
class SeedPacket:
    sku: str
    variety: str
    grams: int
    price_crowns: float
metadata: {"chunk_index": 0, "content_type": "code", "file_type": "py", "language": "python", "section": "", "source": "sample_inventory.py", "strategy": "code_language"}
--- chunk 1 | code | 386 chars
class GreenhouseInventory:
    """Stock of seed packets at the Thornfield Greenhouse shop."""

    def __init__(self):
    …
    def total_grams(self):
        return sum(p.grams for p in self.packets.values())
metadata: {"chunk_index": 1, "content_type": "code", "file_type": "py", "language": "python", "section": "", "source": "sample_inventory.py", "strategy": "code_language"}
--- chunk 2 | code | 278 chars
def restock_alert(inventory, minimum_grams=500):
    """Return True when the greenhouse holds less seed than the minimum."""
    return inventory.total_grams() < minimum_grams


def price_with_vat(packet, vat_rate=0.25):
    return round(packet.price_crowns * (1 + vat_rate), 2)
metadata: {"chunk_index": 2, "content_type": "code", "file_type": "py", "language": "python", "section": "", "source": "sample_inventory.py", "strategy": "code_language"}
```

  JS test (300 chars): `// Mock source…` (75) · `class MoonberryCart {…}` (272) · `function applyMoonberryCoupon…const shippingFee…` (193) · `function checkoutSummary…` (121).
  Log: `event=chunk.done strategy=code_language input_docs=1 chunks=3`
- **Dependencies:** P3-02 · **Parallel:** yes (3.2)
- **Commit:** `feat(chunking): add programming-language code chunking [TASK-M1-P3-08]`

---

### TASK-M1-P3-09 — Code snippets separated from text and images (M1-R12, part 2)

- **Objective:** `chunk_code_and_text(documents)` cuts a markdown document into fenced-code, image and prose segments. Code is split with `from_language` according to the fence tag (`code`, `language`); images become `image` chunks; prose becomes `text` chunks. Fence markers are removed.
- **Course source:** the APIs of P3-05 and P3-08 plus stdlib `re`. The fence and image patterns are joined into **one** alternation with the fence first. `finditer` scans left to right, so an image reference *inside* a code block is consumed as code.
- **Files:** create `AI/ai/chunking/code_mixed.py`; test `AI/tests/test-scripts/test_chunk_code_mixed.py`.

```python
# AI/ai/chunking/code_mixed.py
"""M1-R12 — fenced code, images and prose of one markdown document chunked separately."""
import re

from langchain_core.documents import Document

from ai.chunking.base import log_done, make_chunk, split_plain_text, split_segments
from ai.chunking.code_language import resolve_language, split_code
from ai.chunking.patterns import FENCE_RE, IMAGE_RE
from ai.chunking.text_image import image_fields

STRATEGY = "code_mixed"
# Fences come first so an image reference written inside a code block stays code.
MIXED_RE = re.compile(f"{FENCE_RE.pattern}|{IMAGE_RE.pattern}", re.M | re.S | re.I)


def chunk_code_and_text(documents: list[Document], chunk_size: int = 1000, chunk_overlap: int = 200,
                        code_chunk_size: int = 400) -> list[Document]:
    chunks = []
    for doc in documents:
        pieces = []
        for kind, content, match in split_segments(doc.page_content, MIXED_RE):
            if kind == "text":
                pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
            elif match.group("code") is not None:
                tag = match.group("lang")
                lang = resolve_language(tag)
                name = lang.value if lang else tag.lower()
                for code in split_code(match.group("code").strip("\n"), lang, code_chunk_size, 0):
                    pieces.append((code, "code", {"language": name}))
            else:
                pieces.append((content.strip(), "image", image_fields(match)))
        for i, (content, content_type, extra) in enumerate(pieces):
            chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
    return log_done(STRATEGY, documents, chunks)
```

  A fence with an unknown tag (e.g. `sql`) is still a `code` chunk. It is split as plain text and keeps the tag as `language`.
- **Tests:**

```python
from pathlib import Path

from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.code_mixed import chunk_code_and_text

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_code_images_and_text_are_separated(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_code_and_text([load("code_lockers_guide.md")], chunk_size=300, chunk_overlap=0)
    print(format_chunks(chunks))

    assert [c.metadata["content_type"] for c in chunks] == [
        "text", "image", "text", "code", "text", "code", "text"]
    assert chunks[1].metadata["image_src"] == "images/locker-wall.png"
    assert chunks[3].metadata["language"] == "python"
    assert chunks[3].page_content.startswith("def reserve_locker(wall, parcel_size):")
    assert chunks[5].metadata["language"] == "js"
    assert chunks[5].page_content.startswith("function formatPickupCode(")
    for c in chunks:
        assert "```" not in c.page_content
        assert c.metadata["strategy"] == "code_mixed"
        assert is_chroma_safe(c.metadata)
    assert "event=chunk.done strategy=code_mixed input_docs=1 chunks=7" in caplog.text


def test_image_syntax_inside_a_fence_stays_code():
    text = "Intro.\n\n```markdown\n![not an image](x.png)\n```\n\nOutro."
    chunks = chunk_code_and_text([Document(page_content=text, metadata={"source": "m.md"})])
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "code", "text"]
    assert chunks[1].metadata["language"] == "markdown"


def test_unknown_fence_language_is_kept_as_tag():
    text = "```sql\nSELECT name FROM lockers;\n```"
    chunks = chunk_code_and_text([Document(page_content=text, metadata={"source": "q.md"})])
    print(format_chunks(chunks))
    assert (chunks[0].metadata["content_type"], chunks[0].metadata["language"]) == ("code", "sql")
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_code_mixed.py -s -v` → `3 passed`. Printed (first test):

```
--- chunk 0 | text | 187 chars
# Pebble Post Parcel Lockers Integration Guide

Pebble Post runs 240 parcel lockers in Ferngate. This guide shows how a shop reserves a locker and prints the pickup code for the customer.
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "code_lockers_guide.md", "strategy": "code_mixed"}
--- chunk 1 | image | 45 chars
![Locker wall layout](images/locker-wall.png)
metadata: {"chunk_index": 1, "content_type": "image", "file_type": "md", "image_alt": "Locker wall layout", "image_src": "images/locker-wall.png", "language": "", "section": "", "source": "code_lockers_guide.md", "strategy": "code_mixed"}
--- chunk 2 | text | 120 chars
Reserve a locker from the shop server with Python. The function returns the locker number or None when the wall is full.
metadata: {"chunk_index": 2, "content_type": "text", …}
--- chunk 3 | code | 212 chars
def reserve_locker(wall, parcel_size):
    for locker in wall.lockers:
        if locker.is_free and locker.size >= parcel_size:
            locker.is_free = False
            return locker.number
    return None
metadata: {"chunk_index": 3, "content_type": "code", "file_type": "md", "language": "python", "section": "", "source": "code_lockers_guide.md", "strategy": "code_mixed"}
--- chunk 4 | text | 97 chars
Show the pickup code on the shop website with JavaScript. Codes always start with the letters PB.
metadata: {"chunk_index": 4, "content_type": "text", …}
--- chunk 5 | code | 136 chars
function formatPickupCode(lockerNumber, pin) {
  const padded = String(lockerNumber).padStart(3, "0");
  return `PB-${padded}-${pin}`;
}
metadata: {"chunk_index": 5, "content_type": "code", "file_type": "md", "language": "js", "section": "", "source": "code_lockers_guide.md", "strategy": "code_mixed"}
--- chunk 6 | text | 94 chars
A code expires after 72 hours. Expired parcels return to the Pebble Post depot on Quarry Road.
metadata: {"chunk_index": 6, "content_type": "text", …}
```

  Log: `event=chunk.done strategy=code_mixed input_docs=1 chunks=7`
- **Dependencies:** P3-05, P3-08 · **Parallel:** no (3.3)
- **Commit:** `feat(chunking): separate fenced code, images and text [TASK-M1-P3-09]`

---

### TASK-M1-P3-10 — Semantic chunking (M1-R13)

- **Objective:** `chunk_semantic(documents, embeddings=None, …)` splits prose where the embedding distance between neighbouring sentences jumps. It uses `get_embeddings()` live and an injected `FakeEmbeddings` in tests.
- **Course source:** *rag-with-langchain.md "Semantic splitting — `SemanticChunker` … embeds sentences … splits where the embedding similarity drops sharply"*; *curriculum-reference §4 and rubric ("advanced use of curriculum tools")*. Constructor knobs: see the Exceptions table in §1.
- **Files:** create `AI/ai/chunking/semantic.py`; test `AI/tests/test-scripts/test_chunk_semantic.py`.

```python
# AI/ai/chunking/semantic.py
"""M1-R13 — semantic chunking: split where sentence embeddings change sharply."""
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_experimental.text_splitter import SemanticChunker

from ai.chunking.base import log_done, make_chunk
from ai.llm.client import get_embeddings

STRATEGY = "semantic"


def chunk_semantic(documents: list[Document], embeddings: Embeddings | None = None,
                   buffer_size: int = 1, breakpoint_threshold_type: str = "percentile",
                   breakpoint_threshold_amount: float | None = None) -> list[Document]:
    splitter = SemanticChunker(
        embeddings if embeddings is not None else get_embeddings(),
        buffer_size=buffer_size,
        breakpoint_threshold_type=breakpoint_threshold_type,
        breakpoint_threshold_amount=breakpoint_threshold_amount,
    )
    chunks = []
    for doc in documents:
        for i, piece in enumerate(splitter.split_text(doc.page_content.strip())):
            chunks.append(make_chunk(doc, piece, STRATEGY, i))
    return log_done(STRATEGY, documents, chunks)
```

  - `get_embeddings` is imported at module level so the API test can `monkeypatch.setattr("ai.chunking.semantic.get_embeddings", …)`.
  - `.strip()` is required: a trailing newline would become an empty last "sentence" with a zero vector.
  - Live: `get_embeddings()` (P1B) builds `OpenAIEmbeddings` for `EMBEDDING_MODEL` (`text-embedding-3-small`, 1536 dims) from `LLM_BASE_URL` + **`EMBEDDING_API_KEY`**. Keys are model-scoped, with **no fallback** to `LLM_API_KEY`. Every split sends one embedding request per sentence group.

- **Why the offline test is deterministic:**
  1. `SemanticChunker` splits text into sentences with the regex `(?<=[.?!])\s+`, embeds each sentence group, computes the cosine distance between neighbours, and breaks wherever the distance is above a threshold. That threshold is a percentile of all the distances. Nothing in this is random.
  2. `FakeEmbeddings` (P1B, §3.8) is a pure function of the text: a lower-cased bag of words, each word hashed into one of 64 buckets, L2-normalised. Same text gives the same vector, on every run and every machine, **provided the hash is `hashlib.md5`, not Python's salted `hash()`** (contract request C1 below).
  3. The asset makes topic changes the **largest** distances. Every coffee sentence repeats *coffee/beans/grinder/kettle/filter*, every volcano sentence *volcano/lava/crater/basalt*, every tax sentence *tax/return/receipts/filing/salary*. The topics share only function words. The words were also checked for md5 bucket collisions: *income* shared a bucket with *volcano*, so it was replaced by *salary*. Measured neighbour distances (md5 fake, `buffer_size=0`): `0.25 0.40 0.37 0.53 **1.00** 0.40 0.39 0.48 0.60 **0.79** 0.20 0.20 0.26 0.17`. The two topic boundaries are the two largest.
  4. The test passes `buffer_size=0` (compare single sentences) and `breakpoint_threshold_amount=90`. 15 sentences give 14 distances; the 90th percentile falls between the 12th and 13th smallest (≈0.73), so exactly the two boundary distances exceed it. That gives 3 chunks.
  5. With the **defaults** (`buffer_size=1`, 95th percentile), each sentence is blended with its neighbours, the jump spreads over three positions, and only one break survives. The second test pins this (2 chunks) as a teaching point, and it also catches silent changes in the library's defaults.
  6. Robustness check done during planning: with 300 differently salted md5 hashes, the 3-topic split held in 93 % of cases (279/300). With the unsalted md5 contract it always holds. If P1B chooses another tokenizer or hash, re-run the test, and re-tune `semantic_topics.md` only if it fails. The printed distances help with debugging.

- **Tests:**

```python
import os
from pathlib import Path

import pytest
from langchain_core.documents import Document

from ai.chunking.base import format_chunks, is_chroma_safe
from ai.chunking.semantic import chunk_semantic
from ai.llm.fakes import FakeEmbeddings

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p3-chunking"


def load(name: str) -> Document:
    return Document(page_content=(ASSETS / name).read_text(encoding="utf-8"),
                    metadata={"source": name, "file_type": "md"})


def test_semantic_chunks_follow_topic_changes(caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    chunks = chunk_semantic([load("semantic_topics.md")], embeddings=FakeEmbeddings(),
                            buffer_size=0, breakpoint_threshold_amount=90)
    print(format_chunks(chunks))

    assert len(chunks) == 3
    topics = ["coffee", "volcano", "tax"]
    for chunk, topic in zip(chunks, topics):
        words = chunk.page_content.lower()
        assert topic in words
        assert all(other not in words for other in topics if other != topic)
        assert chunk.metadata["strategy"] == "semantic"
        assert is_chroma_safe(chunk.metadata)
    assert "event=chunk.done strategy=semantic input_docs=1 chunks=3" in caplog.text


def test_default_settings_blur_the_boundary_with_fake_embeddings():
    chunks = chunk_semantic([load("semantic_topics.md")], embeddings=FakeEmbeddings())
    print(format_chunks(chunks))
    assert len(chunks) == 2


@pytest.mark.live
@pytest.mark.skipif(not (os.getenv("LLM_BASE_URL") and os.getenv("EMBEDDING_API_KEY")),
                    reason="LLM_BASE_URL or EMBEDDING_API_KEY not set")
def test_semantic_with_real_embeddings():
    chunks = chunk_semantic([load("semantic_topics.md")], buffer_size=0, breakpoint_threshold_amount=90)
    print(format_chunks(chunks))
    assert 2 <= len(chunks) <= 4
    assert chunks[0].page_content.startswith("Coffee beans")
```

  The live test checks the range `2 <= n <= 4` because real embeddings place breaks by meaning, not by our hashed vocabulary. It proves the gateway path works end to end. `AI/ai/config.py` loads `.env`, so the `os.getenv` check sees the values; it never prints them.
- **Run:**

```powershell
.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_semantic.py -s -v           # 2 passed, 1 deselected
.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_semantic.py -s -v -m live   # real embeddings; skipped if key/URL empty
```

  Printed (first test; sentences shortened):

```
--- chunk 0 | text | 342 chars
Coffee beans need a coffee grinder before any coffee brewing. The coffee grinder turns coffee beans into coffee grounds for brewing. … Filter coffee brewing finishes when the coffee drips into the mug.
metadata: {"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
--- chunk 1 | text | 344 chars
Volcano geology studies volcano magma, volcano lava and volcano craters. … Geologists map volcano lava flows to predict the next volcano eruption.
metadata: {"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
--- chunk 2 | text | 348 chars
Tax filing means sending a yearly tax return about your salary to the tax office. … Late tax filing adds a tax penalty to the salary tax bill.
metadata: {"chunk_index": 2, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
```

  Log: `event=chunk.done strategy=semantic input_docs=1 chunks=3`
- **Dependencies:** P3-02, **P1B** (`ai/llm/fakes.py: FakeEmbeddings`, `ai/llm/client.py: get_embeddings`) · **Parallel:** yes (3.2), once P1B's fakes have landed
- **Commit:** `feat(chunking): add semantic chunking [TASK-M1-P3-10]`

---

### TASK-M1-P3-11 — Strategy dispatcher

- **Objective:** one entry point, `chunk(documents, strategy, **params)`, plus `chunk_text(text, strategy, metadata, **params)` for raw text. The registry keys are exactly the §3.7 strategy names.
- **Files:** create `AI/ai/chunking/dispatcher.py`; test `AI/tests/test-scripts/test_chunk_dispatcher.py`.

```python
# AI/ai/chunking/dispatcher.py
"""One entry point: chunk(documents, strategy, **params)."""
from langchain_core.documents import Document

from ai.chunking.code_language import chunk_by_language
from ai.chunking.code_mixed import chunk_code_and_text
from ai.chunking.paragraph import chunk_by_paragraph
from ai.chunking.section import chunk_by_section
from ai.chunking.semantic import chunk_semantic
from ai.chunking.table_text import chunk_tables_and_text
from ai.chunking.text_image import chunk_text_and_images
from ai.chunking.tokens import chunk_by_tokens

STRATEGIES = {
    "recursive_paragraph": chunk_by_paragraph,
    "recursive_section": chunk_by_section,
    "text_image": chunk_text_and_images,
    "table_text": chunk_tables_and_text,
    "token": chunk_by_tokens,
    "code_language": chunk_by_language,
    "code_mixed": chunk_code_and_text,
    "semantic": chunk_semantic,
}


def chunk(documents: list[Document], strategy: str, **params) -> list[Document]:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}; choose one of {sorted(STRATEGIES)}")
    return STRATEGIES[strategy](documents, **params)


def chunk_text(text: str, strategy: str, metadata: dict | None = None, **params) -> list[Document]:
    return chunk([Document(page_content=text, metadata=dict(metadata or {}))], strategy, **params)
```

  Wrong parameter names raise `TypeError` from the wrapper call. The API turns both errors into HTTP 400.
- **Tests:**

```python
import pytest
from langchain_core.documents import Document

from ai.chunking.base import format_chunks
from ai.chunking.dispatcher import STRATEGIES, chunk, chunk_text

CONTRACT_STRATEGIES = {"recursive_paragraph", "recursive_section", "text_image", "table_text",
                       "token", "code_language", "code_mixed", "semantic"}


def test_registry_matches_phase0_contract():
    assert set(STRATEGIES) == CONTRACT_STRATEGIES


def test_chunk_routes_to_the_named_strategy():
    doc = Document(page_content="Intro.\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nOutro.", metadata={"source": "t.md"})
    chunks = chunk([doc], "table_text")
    print(format_chunks(chunks))
    assert [c.metadata["content_type"] for c in chunks] == ["text", "table", "text"]


def test_chunk_text_wraps_raw_text_with_metadata():
    chunks = chunk_text("def ping():\n    return 1\n", "code_language",
                        metadata={"source": "ping.py"}, chunk_size=200)
    print(format_chunks(chunks))
    assert chunks[0].metadata["source"] == "ping.py"
    assert chunks[0].metadata["language"] == "python"


def test_unknown_strategy_raises():
    with pytest.raises(ValueError, match="unknown strategy 'sentences'"):
        chunk([], "sentences")
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_dispatcher.py -s -v` → `4 passed`. Printed (second test):

```
--- chunk 0 | text | 6 chars
Intro.
metadata: {"chunk_index": 0, "content_type": "text", "language": "", "section": "", "source": "t.md", "strategy": "table_text"}
--- chunk 1 | table | 29 chars
| A | B |
|---|---|
| 1 | 2 |
metadata: {"chunk_index": 1, "content_type": "table", "language": "", "section": "", "source": "t.md", "strategy": "table_text", "table_columns": "[\"A\", \"B\"]", "table_format": "pipe", "table_rows": 1}
--- chunk 2 | text | 6 chars
Outro.
metadata: {"chunk_index": 2, "content_type": "text", "language": "", "section": "", "source": "t.md", "strategy": "table_text"}
```

  Log: `event=chunk.done strategy=table_text input_docs=1 chunks=3`
- **Dependencies:** P3-03 … P3-10 · **Parallel:** no (3.4)
- **Commit:** `feat(chunking): add chunk strategy dispatcher [TASK-M1-P3-11]`

---

### TASK-M1-P3-12 — `POST /ai/chunk` endpoint

- **Objective:** expose the dispatcher over HTTP exactly as P0 §3.4 defines it: `{text, strategy, params?, metadata?}` → `{chunks:[{page_content, metadata}]}`.
- **Files:** create `AI/ai/api/routes_chunk.py`; modify `AI/ai/api/app.py` (include the router); test `AI/tests/test-scripts/test_routes_chunk.py`.

```python
# AI/ai/api/routes_chunk.py
"""POST /ai/chunk — chunk raw text with one named strategy (Phase 0 §3.4)."""
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ai.chunking.dispatcher import chunk_text

router = APIRouter(prefix="/ai", tags=["chunking"])

Strategy = Literal["recursive_paragraph", "recursive_section", "text_image", "table_text",
                   "token", "code_language", "code_mixed", "semantic"]


class ChunkRequest(BaseModel):
    text: str
    strategy: Strategy
    params: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ChunkOut(BaseModel):
    page_content: str
    metadata: dict[str, Any]


class ChunkResponse(BaseModel):
    chunks: list[ChunkOut]


@router.post("/chunk", response_model=ChunkResponse)
def post_chunk(req: ChunkRequest) -> ChunkResponse:
    try:
        chunks = chunk_text(req.text, req.strategy, req.metadata, **req.params)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ChunkResponse(chunks=[ChunkOut(page_content=c.page_content, metadata=c.metadata) for c in chunks])
```

```python
# AI/ai/api/app.py — inside create_app(), after the health route (P0-06)
    from ai.api.routes_chunk import router as chunk_router
    app.include_router(chunk_router)
```

  The endpoint is a plain `def`, so FastAPI runs it in a worker thread; the blocking embedding calls of `semantic` don't stall the event loop. An unknown `strategy` is rejected by the `Literal` type → **422**. A bad `params` key → `TypeError` → **400**. `metadata` accepts only Chroma-safe scalars.
- **Tests:**

```python
import pytest
from fastapi.testclient import TestClient

from ai.api.app import create_app
from ai.llm.fakes import FakeEmbeddings


@pytest.fixture
def client():
    # Built in the fixture (setup phase): create_app() calls setup_logging(force=True), which
    # would remove caplog's handler if it ran inside the test body.
    return TestClient(create_app())


def test_post_chunk_returns_chunks_with_metadata(client, caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    body = {"text": "Intro.\n\n![Dome](dome.svg)\n\nOutro.", "strategy": "text_image",
            "metadata": {"source": "dome.md", "file_type": "md"}}
    r = client.post("/ai/chunk", json=body)
    print(r.json())
    assert r.status_code == 200
    chunks = r.json()["chunks"]
    assert [c["metadata"]["content_type"] for c in chunks] == ["text", "image", "text"]
    assert chunks[1]["metadata"]["image_src"] == "dome.svg"
    assert chunks[1]["metadata"]["source"] == "dome.md"
    assert "event=chunk.done strategy=text_image input_docs=1 chunks=3" in caplog.text


def test_post_chunk_passes_params(client):
    r = client.post("/ai/chunk", json={"text": "one two three four five six", "strategy": "token",
                                       "params": {"chunk_size": 3, "chunk_overlap": 0}})
    print(r.json())
    assert [c["metadata"]["token_count"] for c in r.json()["chunks"]] == [3, 3]


def test_post_chunk_semantic_uses_get_embeddings(client, monkeypatch):
    monkeypatch.setattr("ai.chunking.semantic.get_embeddings", lambda: FakeEmbeddings())
    r = client.post("/ai/chunk", json={"text": "Coffee beans. Coffee grinder.", "strategy": "semantic"})
    print(r.json())
    assert r.status_code == 200
    assert len(r.json()["chunks"]) == 1


def test_unknown_strategy_is_422_and_bad_param_is_400(client):
    assert client.post("/ai/chunk", json={"text": "x", "strategy": "sentences"}).status_code == 422
    r = client.post("/ai/chunk", json={"text": "x", "strategy": "token", "params": {"size": 3}})
    print(r.json())
    assert r.status_code == 400
```

- **Run:** `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_routes_chunk.py -s -v` → `4 passed`. Printed (first test):

```
{'chunks': [{'page_content': 'Intro.', 'metadata': {'source': 'dome.md', 'file_type': 'md', 'content_type': 'text', 'strategy': 'text_image', 'chunk_index': 0, 'section': '', 'language': ''}}, {'page_content': '![Dome](dome.svg)', 'metadata': {'source': 'dome.md', 'file_type': 'md', 'content_type': 'image', 'strategy': 'text_image', 'chunk_index': 1, 'section': '', 'language': '', 'image_src': 'dome.svg', 'image_alt': 'Dome'}}, {'page_content': 'Outro.', 'metadata': {'source': 'dome.md', 'file_type': 'md', 'content_type': 'text', 'strategy': 'text_image', 'chunk_index': 2, 'section': '', 'language': ''}}]}
```

  Log (stderr):

```
2026-12-11 10:58:42,762 | INFO  | ai.chunking | event=chunk.done strategy=text_image input_docs=1 chunks=3
```

  Manual check, with the AI service running (`cd AI; ..\.venv\Scripts\python run_ai.py`):

```powershell
$body = @{ text = (Get-Content -Raw AI\tests\test-assets\p3-chunking\tables_workshop.md); strategy = "table_text" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8002/ai/chunk -ContentType "application/json" -Body $body |
  Select-Object -ExpandProperty chunks | ForEach-Object { $_.metadata.content_type }
# text, table, text, table, text
```

- **Dependencies:** P3-11, P0-06 · **Parallel:** no (3.4)
- **Commit:** `feat(api): add POST /ai/chunk endpoint [TASK-M1-P3-12]`

---

### TASK-M1-P3-13 — Optional `encoding_name` for token chunking (M1-R11)

- **Objective:** let callers count tokens with the embedding model's tokenizer instead of the `gpt2` default, without changing default behaviour.
- **Files:** modify `AI/ai_service/chunking/tokens.py` and `AI/tests/test-scripts/test_chunk_tokens.py`.
- **Change:** `chunk_by_tokens(documents, chunk_size=100, chunk_overlap=20, encoding_name=None)`. `None` keeps the course-default path (`gpt2`). A name such as `cl100k_base` is passed to `TokenTextSplitter(encoding_name=…)` and `token_count` is counted with `tiktoken.get_encoding(encoding_name)`, so splitter and counter agree. The dispatcher and `POST /ai/chunk` pass it through `params`; an unknown name raises `ValueError`.
- **Measured:** on `prose_lighthouse.md` at 100/20, `cl100k_base` gives 7 chunks, `token_count` `[100, 100, 100, 100, 100, 100, 36]` (gpt2: last chunk 38).
- **Tests:** cl100k_base counts and 20-token overlap; invalid encoding raises `ValueError`; dispatcher passes `encoding_name`. Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_tokens.py -s -v` → `4 passed`.
- **Dependencies:** P3-07 · **Parallel:** no
- **Commit:** `feat(chunking): add optional encoding_name to token chunking [TASK-M1-P3-13]`

---

## 3. Contract extensions and requests to other phases

| # | To | Request |
|---|---|---|
| C1 | **P1B** `FakeEmbeddings` | Pin the algorithm: `words = re.findall(r"[a-z0-9]+", text.lower())`; bucket `int(hashlib.md5(w.encode("utf-8")).hexdigest(), 16) % 64`; add 1.0 per word; L2-normalise (zero vector stays zero). **Never use built-in `hash()`**: it is salted per process (`PYTHONHASHSEED`), which would make P3-10 flaky. Also a constructor with no required arguments: `FakeEmbeddings()`. |
| C2 | **P1B** `get_embeddings()` | Callable with no arguments (an optional override argument is fine) and returns a LangChain `Embeddings`. Live: `OpenAIEmbeddings(model=EMBEDDING_MODEL, base_url=LLM_BASE_URL, api_key=EMBEDDING_API_KEY)`, with no fallback to `LLM_API_KEY`. |
| C3 | **P0 §3.7** | Add the Phase 3 metadata keys: `image_src`, `image_alt`, `table_format`, `table_columns` (JSON string), `table_rows`, `token_count`. `language` holds LangChain `Language` values (`python`, `js`, `ts` …), not file suffixes. |
| C4 | **P4** | Call `ai.chunking.dispatcher.chunk(docs, strategy)` in-process. `chunk_index` restarts per input document. Chunks carry the parent's metadata, so P4 only adds `doc_id`, `version`, `owner_type`, `owner_id`. |
| C5 | **all FastAPI tests** | Build `TestClient(create_app())` in a **fixture**, not in the test body, when the test uses `caplog`: `setup_logging(force=True)` removes pytest's capture handler. |
| C6 | **P0-03** (optional) | `AI/pytest.ini`: `filterwarnings = ignore::DeprecationWarning:langchain_experimental.*` (the package prints a "being sunset" notice). |

## 4. Open questions

1. **Token encoding.** The course shows `TokenTextSplitter(chunk_size, chunk_overlap)`, whose default tokenizer is `gpt2`. The chat and embedding models use `cl100k_base`/`o200k_base`, so counts differ by about 10 %. Switching needs the untaught `encoding_name=` argument. **Resolved:** the default stays `gpt2`; TASK-M1-P3-13 adds an optional `encoding_name` (e.g. `cl100k_base`, the tokenizer of `text-embedding-3-small`) on `chunk_by_tokens`, also reachable through `params` on `POST /ai/chunk`.
2. **Offline tiktoken.** The first use downloads the BPE files. Should P0 add `TIKTOKEN_CACHE_DIR=AI/data/tiktoken` (git-ignored) to `.env.example` and a warm-up step to the setup instructions, so later test runs are fully offline? **Resolved:** adopted. `TIKTOKEN_CACHE_DIR=AI/data/tiktoken` is in `.env.example` (git-ignored via `AI/data/`) and set by `config.py`; run the tests once online to fill the cache, then they run offline.
3. **Default strategy per file type for P4.** **Resolved:** adopt the recommendation in §1 Outputs: `recursive_section` for `md`/`html`/`web`, `recursive_paragraph` for `pdf`/`svg`. P4 applies it by `file_type` and passes the strategy to `chunk()` (reconciled in the Phase 4 plan, TASK-M1-P4-15: `STRATEGY_BY_FILE_TYPE`, fallback `recursive_section`).
4. **Large tables.** M1 keeps a table whole even when it is longer than `chunk_size`. Row-group splitting with a repeated header is a later improvement. **Resolved:** keep a whole table as one chunk in M1, as `chunk_tables_and_text` already does.

## 5. Phase 3 done when

- [x] `.\.venv\Scripts\python -m pytest AI\tests\test-scripts -k "chunk" -s` → **34 passed** (31 planned + 3 for `encoding_name`; the live test is deselected), and every test prints each chunk's content and metadata.
- [x] Each strategy run logs one `event=chunk.done strategy=… input_docs=… chunks=…` line on logger `ai.chunking`.
- [x] `set(STRATEGIES)` equals the eight §3.7 strategy names; every chunk's metadata passes `is_chroma_safe`.
- [x] `POST /ai/chunk` returns 200 with chunks, 422 for an unknown strategy, 400 for bad params.
- [x] `-m live` semantic test passes with the course gateway, or skips cleanly when `LLM_BASE_URL`/`EMBEDDING_API_KEY` is empty. No key values appear in code, logs or docs.
- [x] No untaught splitter is imported: `Select-String -Path AI\ai\chunking\*.py -Pattern "MarkdownHeaderTextSplitter|HTMLHeaderTextSplitter|model_name"` returns nothing; `encoding_name` appears only in `tokens.py` (TASK-M1-P3-13).
- [x] 13 task commits, one per task, subjects as listed, each ≤ 72 characters.

**Status: Done (2026-12-26).** Reports: [Phase3_Overall_report.md](../../../reports/Phase3_Overall_report.md). The live semantic test skips cleanly without `EMBEDDING_API_KEY` and was not run against the gateway.
