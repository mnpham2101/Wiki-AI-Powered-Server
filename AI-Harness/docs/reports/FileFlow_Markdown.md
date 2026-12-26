# What Happens to a Markdown File — From Upload to Answer

## 1. Introduction

This document follows a Markdown file after a user uploads it: how the frontend, the backend and the AI harness handle it, which phase does each step, and what the data looks like after each phase. Phases that are not built yet are listed with their title only.

---

## 2. High-Level Design

### 2.1 System view: frontend, backend and AI

![Markdown (`.md`): from upload to answer](../assets/fileflow-system-markdown.svg)

Three programs take part. The **frontend** (React) is what the user touches. The **backend** (FastAPI, port 8001) owns users, files and the database, and is the only service the frontend calls. The **AI service** (FastAPI, port 8002) owns parsing, chunking, embedding, search and the models. The backend never imports AI code; it calls the AI service over HTTP, and the AI service calls the backend only to read stored files.

**Work process** (numbers match the diagram):

| Step | From → To | Call | What happens | Status |
|------|-----------|------|--------------|--------|
| 1 | Frontend → Backend | `POST /api/files` (multipart) | The user picks `policy.md` in MaterialsTab. The request carries `X-User-Id` | ✅ Phase 1A |
| 2 | Backend → Frontend | `DocumentOut` | The backend checks the extension and size, saves the file under `Knowledge/User-Workspace/<user>/uploads/`, writes a `documents` row (`version 1`, `status uploaded`) and returns `doc_id` | ✅ Phase 1A |
| 3 | Frontend → Backend | `POST /api/files/{doc_id}/approve-embedding` | The user clicks **Approve for embedding** | ✅ Phase 4 (route) · ⏳ Phase 6 (button) |
| 4 | Backend → AI | `POST /ai/documents/embed` | `ai_client.embed_document()` sends `{owner_type, owner_id, doc_id, version, filename}`. No file bytes travel here | ✅ Phase 4 |
| 5 | AI → Backend | `GET /api/files/{doc_id}/content` | The AI service fetches the stored bytes, sending the owner's `X-User-Id` | ✅ Phase 4 (route from Phase 1A) |
| 6 | inside AI | parse → chunk → embed → store | See the AI harness diagram below | parse ✅ P2 · chunk ✅ P3 · embed, store ✅ P4 |
| 7 | AI → Backend | `{collection, doc_id, version, chunk_count}` | The AI service reports the result | ✅ Phase 4 |
| 8 | Backend → Frontend | `status = embedded` | The backend updates the document status and answers the click | ✅ Phase 4 |
| 9 | Frontend → Backend | `POST /api/ask` | The user types a question in the prompt panel | ⏳ Phase 6 |
| 10 | Backend → AI | `POST /ai/rag/query` | `ai_client` forwards `{user_id, question, strategy, k}` | ⏳ Phase 6 |
| 11 | AI → Backend | `{answer, sources}` | Inside AI: embed the question, search Chroma, build the prompt, call the chat model | ⏳ Phases 5 and 6 |
| 12 | Backend → Frontend | answer with sources | The panel shows the answer and the source list | ⏳ Phase 6 |

Plain chat (`POST /api/chat` → `POST /ai/chat`, Phase 1B) already works, but it does not use any uploaded file.

### 2.2 Inside the AI harness

![Inside the AI harness for Markdown (`.md`)](../assets/fileflow-ai-markdown.svg)

The diagram has two lanes that share one vector store.

**Ingest lane (runs once, when the user approves the file).**
1. **Fetch.** The AI service downloads the stored file from the backend and writes it to a temporary file with the same name, so the parser can set `source` to the file name.
2. **Parse (Phase 2).** `parse_markdown` reads the file and returns **one** `Document` whose text is the raw markdown. Headings, tables, code fences and image links stay in the text; image references and inline SVG text are recorded in metadata.
3. **Chunk (Phase 3).** `recursive_section` (chosen for `md`) cuts the text at headings and stores each chunk's heading in `section`.
4. **Embed.** Every chunk is sent to the embedding model `text-embedding-3-small`, which returns a list of 1536 numbers. This call needs `EMBEDDING_API_KEY`.
5. **Store.** The chunk text, its vector and its metadata are added to Chroma, in the collection `user_<user_id>` (or `core_kb` for a document a curator accepted). Re-approving a replaced file deletes the old version's chunks first.

**Ask lane (runs for every question).**
1. **Embed the question.** The question goes to the **same** embedding model with the **same** key. Vectors from different models cannot be compared, so this must match the ingest step.
2. **Similarity search (Phase 5).** Chroma returns the chunks whose vectors are closest to the question's vector (dense search), or the best keyword matches (sparse BM25 search). Only the user's own collection and `core_kb` are searched.
3. **Build the prompt (Phase 6).** The top chunks are numbered `[D1]` (user document) or `[K1]` (core knowledge) and placed in the prompt with the question.
4. **Answer.** The chat model `gpt-4o-mini` writes the answer from those chunks only, using `LLM_API_KEY`. The reply carries `answer` and `sources[]`.

**The two API keys.**

| Key | Model | Used in | Not used in |
|-----|-------|---------|-------------|
| `EMBEDDING_API_KEY` | `text-embedding-3-small` | embedding the chunks (ingest), embedding the question (ask), and the `semantic` chunking strategy | writing the answer |
| `LLM_API_KEY` | `gpt-4o-mini` | writing the answer, and `POST /ai/chat` | any embedding |

The course gateway issues keys per model, so the chat key is refused on `/embeddings`. There is no fallback from one key to the other. Fetch, parse and chunk need no key.

---

## 3. Detail Design

### Phases involved

| Phase | Role for this file type | Status | Report |
|-------|--------------------------|--------|--------|
| 1A | Upload, storage, versioning, file content route | ✅ Done | [Phase1A_Overall_report.md](Phase1A_Overall_report.md) · [Phase1A3_Files_report.md](Phase1A3_Files_report.md) |
| 1B | LLM client, the two keys, backend proxy pattern | ✅ Done | [Phase1B_Overall_report.md](Phase1B_Overall_report.md) |
| 2 | Parse the file into `Document`s | ✅ Done | [Phase2_2_Markdown_Parser_report.md](Phase2_2_Markdown_Parser_report.md) · [Phase2_Overall_report.md](Phase2_Overall_report.md) |
| 3 | Cut the `Document`s into chunks | ✅ Done | [Phase3_Overall_report.md](Phase3_Overall_report.md) · [Phase3_2_Section_report.md](Phase3_2_Section_report.md) |
| 4 | Embed the chunks and store them in Chroma | ✅ Implemented | Report T.B.D · plan: [phase-4-chroma-vector-store.md](../planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md) |
| 5 | Retrieve chunks for a question | ⏳ Not yet | T.B.D |
| 6 | Build the answer and run the two use cases | ⏳ Not yet | T.B.D |

Legend: ✅ implemented (a report link is given where the report exists; the Phase 4 report is T.B.D) · ⏳ not implemented yet.

### Phase 1A — Upload and storage (backend) ✅

The backend receives the file at `POST /api/files`, and only the owner can see it afterwards.

1. **Authenticate.** `X-User-Id` must name a known user. A `viewer` cannot upload (403).
2. **Validate.** The extension must be one of `.md .txt .pdf .html .svg`; a bad name gives 400, a file over `MAX_UPLOAD_SIZE_MB` gives 413, and a duplicate name gives 409.
3. **Store.** The file is saved to `Knowledge/User-Workspace/<user_id>/uploads/<filename>`. A SQLite `documents` row records `doc_id`, `version=1` and `status=uploaded`; the action is logged as `event=file.uploaded`.
4. **Replace.** `PUT /api/files/{doc_id}` keeps the same extension, moves the old file to `archive/v<N>/`, raises `version`, and resets `status` to `uploaded`.
5. **Serve.** `GET /api/files/{doc_id}/content` returns the raw bytes to the owner. Phase 4 uses it so the AI service can read the file.

Details: [Phase1A3_Files_report.md](Phase1A3_Files_report.md). Nothing in Phase 1A reads the file's text.

### Phase 1B — AI connection and keys ✅

Phase 1B gives the AI service its connection to the models and gives the backend a safe way to call the AI service.

- `get_chat_model()` uses `LLM_API_KEY` and `CHAT_MODEL`; `get_embeddings()` and `get_chroma_embedding_function()` use `EMBEDDING_API_KEY` and `EMBEDDING_MODEL`. All use `LLM_BASE_URL`, the course gateway.
- The backend never imports AI code. `AIClient` posts to the AI service over HTTP, and `POST /api/chat` is the working example. Phase 4 added `embed_document` to the same client; Phase 6 will add `ask`.
- Offline fakes (`FakeEmbeddings`, `FakeChatModel`) let every later test run without a key.

Details: [Phase1B_Overall_report.md](Phase1B_Overall_report.md) · [Phase1B1_LLM_Connection_report.md](Phase1B1_LLM_Connection_report.md) · [Phase1B3_Backend_Proxy_report.md](Phase1B3_Backend_Proxy_report.md).

### Phase 2 — Parsing ✅

`parse_markdown(path)` ([markdown_parser.py](../../AI/ai_service/parsers/markdown_parser.py)) runs these steps:

1. `require_file` raises `ParseError` if the file is missing.
2. `path.read_text(encoding="utf-8")` reads it. A file that is not valid UTF-8 raises `ParseError`.
3. The standard-library `re` module collects facts: `IMAGE_RE` finds every `![alt](path)`, `SVG_BLOCK_RE` finds every inline `<svg>…</svg>` and reduces it to its text, and `H1_RE` takes the first `# ` heading as `title`.
4. One `Document` is built. `page_content` is the **raw file, unchanged**. Metadata is `source`, `file_type="md"`, `page=0`, `title`, `image_refs` (JSON string), `image_count`, `inline_svgs` (JSON string) and `inline_svg_count`.
5. `event=parse.done … documents=1` is logged.

**Result for `drone-maintenance-guide.md`:** 1 `Document`, 1409 characters, `title = "Skylark HX-42 Drone Maintenance Guide"`, `image_count = 2`, `inline_svg_count = 1`. A 40-page markdown file is still one `Document`. Details: [Phase2_2_Markdown_Parser_report.md](Phase2_2_Markdown_Parser_report.md).

### Phase 3 — Chunking ✅

The strategy is `recursive_section` (Phase 4 chooses it for `md`). `chunk_by_section` ([section.py](../../AI/ai_service/chunking/section.py)) runs these steps:

1. It builds `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN, chunk_size=1000, chunk_overlap=0)`. **This is the main API call.** Its first separators are headings, so each section starts a new chunk.
2. It calls `splitter.split_text(page_content)` on the single `Document`. Small sections can be packed together while they fit in 1000 characters, and a long section is cut further at paragraphs.
3. For each piece it sets `section`: the heading the piece starts with, or the last heading seen when the piece is a continuation.
4. `make_chunk` copies the parent's metadata and adds `content_type`, `strategy`, `chunk_index`, `section` and `language`.
5. `event=chunk.done strategy=recursive_section input_docs=1 chunks=N` is logged.

**Result for `drone-maintenance-guide.md`:** 2 chunks.

| `chunk_index` | Length | `section` | Starts with |
|---------------|--------|-----------|-------------|
| 0 | 765 | `# Skylark HX-42 Drone Maintenance Guide` | `# Skylark HX-42 Drone Maintenance Guide` |
| 1 | 641 | `## Status Badge` | `## Status Badge` (then the inline `<svg>`) |

Every chunk repeats the whole file's metadata (`title`, `image_refs`, `inline_svgs`, …) plus the chunk keys. Images, tables and code stay inside the chunk text; to cut them into their own chunks, the `text_image`, `table_text` or `code_mixed` strategy is needed, and one call runs one strategy. Details: [Phase3_Overall_report.md](Phase3_Overall_report.md) · [Phase3_2_Section_report.md](Phase3_2_Section_report.md) · [Phase3_2_Paragraph_report.md](Phase3_2_Paragraph_report.md) · [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md) · [Phase3_2_Table_Text_report.md](Phase3_2_Table_Text_report.md) · [Phase3_3_Composite_Code_Mixed_report.md](Phase3_3_Composite_Code_Mixed_report.md).

**Strategy by file type (resolved).** Phase 4 (`EmbeddingService` in [service.py](../../AI/ai_service/vectorstore/service.py)) chooses the Phase 3 strategy from the `file_type` that the parser sets: `recursive_section` for `md`, `html` and `web`, `recursive_paragraph` for `pdf` and `svg`, and `recursive_section` for anything else. `EmbeddingService(strategy=...)` can override it for every file, and the embed request can set `chunk_size` and `chunk_overlap` (otherwise the strategy defaults apply).

### Phase 4 — Embedding and Chroma storage

*Implemented. Report: T.B.D.* Plan: [phase-4-chroma-vector-store.md](../planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md). `POST /api/files/{doc_id}/approve-embedding` calls the AI service (`POST /ai/documents/embed`). The service fetches the stored file through the backend, parses it, chunks it with the strategy chosen for its file type, embeds the chunks and replaces any earlier version of the document in the owner's Chroma collection `user_<id>`; it then reads the chunks back and logs their ids and versions. The embed request may carry optional `chunk_size` and `chunk_overlap`; without them the strategy defaults apply (`recursive_section` 1000/0, `recursive_paragraph` 1000/200). The backend route does not pass them yet. With the default sizes a short file such as the test greenhouse policy becomes one chunk. The Approve button in the frontend (Phase 6) is still missing.

### Phase 5 — Retrieval (dense and sparse)

*To be implemented and reported later.* Plan: [phase-5-retrieval-dense-sparse.md](../planning/AI_lvl2/milestone_1/phase-5-retrieval-dense-sparse.md). Report: T.B.D.

### Phase 6 — RAG answer and the two use cases

*To be implemented and reported later.* Plan: [phase-6-integration-use-cases.md](../planning/AI_lvl2/milestone_1/phase-6-integration-use-cases.md). Report: T.B.D.

---

## 4. What to Keep in Mind for Markdown Files

- **Images are references only.** There is no OCR or vision model, so a photograph's content is never read. The alt text and path are kept.
- **Headings inside code fences** can be taken as headings by the section logic (a `# comment` line). See the [Section report](Phase3_2_Section_report.md).
- **Merged sections get one label.** When small sections share a chunk, `section` names only the first heading.
- **The `.txt` extension is accepted by upload,** but the Phase 2 registry has no parser for it (it would raise `UnsupportedFormatError`), so plain text is not covered by this document.

---

## 5. References

| Topic | Document |
|-------|----------|
| Upload and storage | [Phase1A_Overall_report.md](Phase1A_Overall_report.md) · [Phase1A3_Files_report.md](Phase1A3_Files_report.md) |
| LLM connection, keys, backend proxy | [Phase1B_Overall_report.md](Phase1B_Overall_report.md) |
| Parsing | [Phase2_2_Markdown_Parser_report.md](Phase2_2_Markdown_Parser_report.md) · [Phase2_Overall_report.md](Phase2_Overall_report.md) |
| Chunking | [Phase3_Overall_report.md](Phase3_Overall_report.md) (all strategies and tools) · [Exposure report](Phase3_4_Exposure_report.md) (`POST /ai/chunk`) |
| Embedding and Chroma storage | T.B.D (Phase 4 report) |
| Retrieval (dense and sparse) | T.B.D (Phase 5 report) |
| RAG answer, UC-1 and UC-2 | T.B.D (Phase 6 report) |
| Other file types | [FileFlow_Markdown.md](FileFlow_Markdown.md) · [FileFlow_PDF.md](FileFlow_PDF.md) · [FileFlow_HTML_Web.md](FileFlow_HTML_Web.md) · [FileFlow_SVG.md](FileFlow_SVG.md) |
