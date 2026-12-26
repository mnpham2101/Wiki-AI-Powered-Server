# What Happens to a PDF File — From Upload to Answer

## 1. Introduction

This document follows a PDF file after a user uploads it: how the frontend, the backend and the AI harness handle it, which phase does each step, and what the data looks like after each phase. Phases that are not built yet are listed with their title only.

---

## 2. High-Level Design

### 2.1 System view: frontend, backend and AI

![PDF (`.pdf`): from upload to answer](../assets/fileflow-system-pdf.svg)

Three programs take part. The **frontend** (React) is what the user touches. The **backend** (FastAPI, port 8001) owns users, files and the database, and is the only service the frontend calls. The **AI service** (FastAPI, port 8002) owns parsing, chunking, embedding, search and the models. The backend never imports AI code; it calls the AI service over HTTP, and the AI service calls the backend only to read stored files.

**Work process** (numbers match the diagram):

| Step | From → To | Call | What happens | Status |
|------|-----------|------|--------------|--------|
| 1 | Frontend → Backend | `POST /api/files` (multipart) | The user picks `report.pdf` in MaterialsTab. The request carries `X-User-Id` | ✅ Phase 1A |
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

![Inside the AI harness for PDF (`.pdf`)](../assets/fileflow-ai-pdf.svg)

The diagram has two lanes that share one vector store.

**Ingest lane (runs once, when the user approves the file).**
1. **Fetch.** The AI service downloads the stored file from the backend and writes it to a temporary file with the same name, so the parser can set `source` to the file name.
2. **Parse (Phase 2).** `parse_pdf` reads the PDF with `PyPDFLoader(mode="page")` and returns **one `Document` per page**, each with its `page` number.
3. **Chunk (Phase 3).** `recursive_paragraph` (chosen for `pdf`) runs once per page; chunks never cross a page.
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
| 2 | Parse the file into `Document`s | ✅ Done | [Phase2_2_PDF_Parser_report.md](Phase2_2_PDF_Parser_report.md) · [Phase2_Overall_report.md](Phase2_Overall_report.md) |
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

`parse_pdf(path)` ([pdf_parser.py](../../AI/ai_service/parsers/pdf_parser.py)) runs these steps:

1. `require_file` raises `ParseError` if the file is missing.
2. `PyPDFLoader(path, mode="page").load()` extracts the text of every page. **This is the main API call**; `pypdf` does the extraction underneath. Library errors (`PdfReadError`, `OSError`, `ValueError`, `NotImplementedError`) become `ParseError` naming the file.
3. Each page is rebuilt as a clean `Document`: the text stays in `page_content`, and the metadata is replaced with `source` (file name), `file_type="pdf"` and `page` (0-based).
4. `event=parse.done … documents=N` is logged.

**Result for `quarterly-safety-report.pdf`:** 3 `Document`s with 169, 130 and 108 characters, `page` = 0, 1, 2. Nothing is split, cleaned or interpreted. Details: [Phase2_2_PDF_Parser_report.md](Phase2_2_PDF_Parser_report.md).

### Phase 3 — Chunking ✅

The strategy is `recursive_paragraph` (Phase 4 chooses it for `pdf`). `chunk_by_paragraph` ([paragraph.py](../../AI/ai_service/chunking/paragraph.py)) runs these steps:

1. A `RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)` is built once.
2. For **each page `Document`** the code calls `splitter.split_text(page_content)`. **This is the main API call.** The splitter cuts at blank lines, then lines, then spaces, and packs pieces while they fit in `chunk_size`.
3. `make_chunk` copies that page's metadata (`source`, `file_type`, `page`) into every chunk and adds `content_type`, `strategy`, `chunk_index`, `section` and `language`.
4. `event=chunk.done … input_docs=N chunks=M` is logged.

**Result for `quarterly-safety-report.pdf`:** 3 chunks, one per page.

| `page` | `chunk_index` | Length | `section` | Starts with |
|--------|---------------|--------|-----------|-------------|
| 0 | 0 | 169 | `""` | `Skylark Fleet Quarterly Safety Report` |
| 1 | 0 | 130 | `""` | `Section 2 - Battery Findings` |
| 2 | 0 | 108 | `""` | `Section 3 - Audit Plan` |

Two facts follow from chunking per page. **Chunks never cross a page,** so a paragraph that runs over a page break is cut there. And **`chunk_index` restarts at 0 on every page** (all three chunks above have index 0). Phase 4 (decision E5) renumbers chunks 0..n-1 across the whole document, so the stored ids `doc_id:vN:index` stay unique. Details: [Phase3_Overall_report.md](Phase3_Overall_report.md) · [Phase3_2_Paragraph_report.md](Phase3_2_Paragraph_report.md) · [Phase3_2_Section_report.md](Phase3_2_Section_report.md).

**Strategy by file type (resolved).** Phase 4 (`EmbeddingService` in [service.py](../../AI/ai_service/vectorstore/service.py)) chooses the Phase 3 strategy from the `file_type` that the parser sets: `recursive_section` for `md`, `html` and `web`, `recursive_paragraph` for `pdf` and `svg`, and `recursive_section` for anything else. `EmbeddingService(strategy=...)` can override it for every file, and the embed request can set `chunk_size` and `chunk_overlap` (otherwise the strategy defaults apply).

### Phase 4 — Embedding and Chroma storage

*Implemented. Report: T.B.D.* Plan: [phase-4-chroma-vector-store.md](../planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md). `POST /api/files/{doc_id}/approve-embedding` calls the AI service (`POST /ai/documents/embed`). The service fetches the stored file through the backend, parses it, chunks it with the strategy chosen for its file type, embeds the chunks and replaces any earlier version of the document in the owner's Chroma collection `user_<id>`; it then reads the chunks back and logs their ids and versions. The embed request may carry optional `chunk_size` and `chunk_overlap`; without them the strategy defaults apply (`recursive_section` 1000/0, `recursive_paragraph` 1000/200). The backend route does not pass them yet. With the default sizes each page of the three-page test report becomes one chunk. The Approve button in the frontend (Phase 6) is still missing.

### Phase 5 — Retrieval (dense and sparse)

*To be implemented and reported later.* Plan: [phase-5-retrieval-dense-sparse.md](../planning/AI_lvl2/milestone_1/phase-5-retrieval-dense-sparse.md). Report: T.B.D.

### Phase 6 — RAG answer and the two use cases

*To be implemented and reported later.* Plan: [phase-6-integration-use-cases.md](../planning/AI_lvl2/milestone_1/phase-6-integration-use-cases.md). Report: T.B.D.

---

## 4. What to Keep in Mind for PDF Files

- **Scanned PDFs give empty pages.** `pypdf` reads only a text layer; there is no OCR. An all-empty result has no chunks, and Phase 4 refuses it with an `EmptyDocumentError` (the embed route answers 422).
- **Layout is flattened.** Tables and columns become plain text lines; the `table_text` and `text_image` strategies look for markdown syntax and would find nothing in PDF text.
- **Line breaks.** `pypdf` often ends every printed line with a line break, so the text has fewer clean blank-line paragraph breaks than markdown. The splitter falls back to single newlines and spaces.
- **`section` stays empty** because extracted PDF text has no markdown headings.

---

## 5. References

| Topic | Document |
|-------|----------|
| Upload and storage | [Phase1A_Overall_report.md](Phase1A_Overall_report.md) · [Phase1A3_Files_report.md](Phase1A3_Files_report.md) |
| LLM connection, keys, backend proxy | [Phase1B_Overall_report.md](Phase1B_Overall_report.md) |
| Parsing | [Phase2_2_PDF_Parser_report.md](Phase2_2_PDF_Parser_report.md) · [Phase2_Overall_report.md](Phase2_Overall_report.md) |
| Chunking | [Phase3_Overall_report.md](Phase3_Overall_report.md) (all strategies and tools) · [Exposure report](Phase3_4_Exposure_report.md) (`POST /ai/chunk`) |
| Embedding and Chroma storage | T.B.D (Phase 4 report) |
| Retrieval (dense and sparse) | T.B.D (Phase 5 report) |
| RAG answer, UC-1 and UC-2 | T.B.D (Phase 6 report) |
| Other file types | [FileFlow_Markdown.md](FileFlow_Markdown.md) · [FileFlow_PDF.md](FileFlow_PDF.md) · [FileFlow_HTML_Web.md](FileFlow_HTML_Web.md) · [FileFlow_SVG.md](FileFlow_SVG.md) |
