# TASK-301 Breakdown — AI Backend & Vector Database Integration

**Task list entry:** Build the AI backend and integrate the vector database
(Khoa Bui Trong, 15/09–17/09/2026, deliverable: *Vector DB Integration*).

## What TASK-301 is

The **storage and embedding layer** of the RAG system. It sits between the
chunker (TASK-201-a, done) and the retrieval pipeline (TASK-302):

```
PDF → Markdown (201) → Chunk[] (201-a) → [ TASK-301: embed → vector store ] → search (302) → API (303)
```

It takes `Chunk` records, turns `Chunk.embedding_text` into vectors, stores
vectors plus chunk metadata **per workspace**, and exposes a small
`VectorStore` interface that TASK-302 (Vector + BM25 + Rerank) and TASK-303
(API endpoints) call. It does **not** do BM25, reranking, prompting or HTTP
query endpoints.

## Open decisions (resolve in Subtask 0 before coding)

1. **Qdrant vs FAISS.** The task list says *Qdrant*; WBS.md, README.md and
   `requirements.txt` say *FAISS* + OpenAI `text-embedding-3-small`. Qdrant
   fits TASK-302 better: payload filters (workspace, doc, chunk_type), and
   sparse vectors for hybrid search, which FAISS lacks. TASK-305 ("local
   Vector DB stability and latency") also assumes a server-style DB.
   *Recommendation: Qdrant (local embedded mode, `path=` storage), with the
   store behind an interface so FAISS remains possible.*
2. **Embedding model.** OpenAI `text-embedding-3-small` (1536-d, needs API
   key and network) vs a local model. The README calls the tool
   "offline-friendly", so keep the embedder pluggable; default to OpenAI per
   the WBS.
3. **Isolation model.** One Qdrant collection per workspace (mirrors the
   README's per-workspace index) vs one collection with a `workspace_id`
   payload filter. *Recommendation: one collection per workspace.*

## Design decisions

- **Interfaces first.** `Embedder` and `VectorStore` are protocols; Qdrant
  and OpenAI are implementations. Tests use a fake embedder, so no test needs
  network or an API key.
- **Deterministic point IDs.** ID = UUIDv5 of `chunk_id`
  (`<document_id>:<index:04d>`), so re-ingesting a document overwrites rather
  than duplicates.
- **The chunk is the payload.** Every `Chunk` field (heading path, type,
  requirement IDs, SVG path, `related_chunk_ids`…) is stored as payload, so
  retrieval returns everything the UI needs for citations without a second
  lookup.
- **Nothing silent.** Dimension mismatch, empty input and failed batches
  raise explicit errors.

Package: `backend/app/vectorstore/` (new; independent of `chunking` except
for the `Chunk` type).

## Subtask 0 — Decisions and dependencies

**Objective:** settle the open decisions and make the choice reproducible.

- Record the three decisions above in this file (and correct WBS.md/README
  if Qdrant is chosen).
- Add dependencies to `requirements.txt` (`qdrant-client`; `openai` is
  already pinned at 1.14.1 — check it supports the embeddings call used).
- Add settings in a `config.py`: `OPENAI_API_KEY`, `EMBEDDING_MODEL`,
  `EMBEDDING_DIM`, `VECTOR_DB_PATH` (default `backend/data/vector_db/`).

## Subtask 1 — Embedding client

**Objective:** turn text into vectors reliably and in batches.

- `Embedder` protocol: `embed(texts: list[str]) -> list[list[float]]`,
  `dim: int`.
- `OpenAIEmbedder` (`embedder.py`): batches (e.g. 96 texts/request), retries
  with exponential backoff on rate-limit/5xx, and skips nothing silently.
- `FakeEmbedder` (tests): deterministic hash-based vectors of fixed
  dimension.
- Guard: reject a chunk whose `embedding_text` exceeds the model's token
  limit rather than truncating silently.

## Subtask 2 — Vector store interface and Qdrant implementation

**Objective:** create, write to and delete from a workspace's collection.

- `VectorStore` protocol (`store.py`): `ensure_workspace`, `upsert`,
  `search`, `delete_document`, `delete_workspace`, `count`.
- `QdrantStore`: collection name `ws_<sanitized workspace_id>` (reuse the
  README's `[A-Za-z0-9_-]` sanitisation to prevent path traversal); cosine
  distance; collection dimension checked against `Embedder.dim`.
- Payload indexes on `doc_id`, `chunk_type`, `requirement_ids` so TASK-302
  can filter.

## Subtask 3 — Indexing service (Chunk[] → store)

**Objective:** one call that indexes a chunked document.

- `index_chunks(workspace_id, chunks, embedder, store) -> IndexReport`
  (`indexer.py`): embed `embedding_text`, upsert with payload =
  `dataclasses.asdict(chunk)`, batch upserts.
- Idempotent re-ingest: delete points of the same `doc_id` first, then
  insert, so a changed document leaves no stale chunks.
- `IndexReport`: chunks in, points written, elapsed time, failed batches.

## Subtask 4 — Search primitive

**Objective:** the plain vector search that TASK-302 builds on.

- `store.search(workspace_id, query_vector, k, filters=None) ->
  list[ScoredChunk]`; `ScoredChunk` = score + rehydrated `Chunk`.
- `search_text(workspace_id, query, k)` convenience: embeds then searches.
- Only vector search here; BM25 and reranking belong to TASK-302.

## Subtask 5 — Backend wiring (AI backend skeleton)

**Objective:** make the backend app actually start and hold the AI
components.

- `run.py` points to `app.main:app`, but **`app/main.py` does not exist in
  the repo** — confirm with TASK-201 / Nghia (TASK-303) whether the FastAPI
  app lives elsewhere, and avoid a merge conflict.
- Provide `get_embedder()` / `get_store()` dependencies (singleton, read from
  config) for TASK-303 to inject.
- Optional `/api/health` extension: report vector DB reachable + collection
  count.

## Subtask 6 — CLI and smoke test

**Objective:** prove end to end, without the API, that ingestion works.

- `python -m app.vectorstore index <markdown> --workspace demo` → chunk →
  embed → store, printing the `IndexReport`.
- `python -m app.vectorstore search "query" --workspace demo -k 4` to eyeball
  results.

## Subtask 7 — Tests

**Objective:** verify behaviour without network access.

- Unit tests (`backend/tests/vectorstore/`) with `FakeEmbedder` and an
  in-memory Qdrant (`:memory:`): upsert then search returns the same chunk;
  re-ingest leaves no duplicates; two workspaces never see each other's
  data; dimension mismatch raises; batch/retry logic.
- One opt-in integration test (skipped without `OPENAI_API_KEY`).

## Out of scope

- BM25, hybrid fusion, reranking (TASK-302).
- Query/Upload HTTP endpoints (TASK-303, TASK-402).
- Prompts (TASK-304); latency/stability benchmarking (TASK-305, though
  Subtask 6's CLI supplies its harness).
- Tuning chunk sizes or `k` — needs the question set from TASK-405.

## Suggested order and commits

Subtask 0 (docs) → 1 → 2 → 3 → 4 → 7 (tests alongside each) → 5 → 6. Per
[.claude/commit-template.md](../.claude/commit-template.md), commit one
subtask per commit, docs first, all with `Task-ID: TASK-301`.
