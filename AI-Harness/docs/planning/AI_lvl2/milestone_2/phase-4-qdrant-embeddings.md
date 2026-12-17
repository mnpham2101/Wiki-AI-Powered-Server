# Phase 4 — Embeddings & Vector Database: Chroma → Qdrant (Milestone 2)

> Gap-analysis sections: §1.5 Embedding as Vectors · §1.6 Vector Database Storage & Retrieval · §2.1 #1 (Chroma adapter), #9 (`OpenAIEmbeddings`), #10 (numpy/scipy) · M1 source plans: [phase-4-chroma-vector-store.md](../milestone_1/phase-4-chroma-vector-store.md), [phase-0 §2 D6–D8, §3.2, §3.4, §3.7](../milestone_1/phase-0-architecture-environment.md) · Capstone reference: `backend-backup/app/vectorstore/` (`embedder.py`, `embedding_tool.py`, `indexer.py`, `providers.py`, `qdrant_store.py`, `search.py`, `settings.py`, `store.py`, `__main__.py`), `backend-backup/app/rag/ports.py`, `backend-backup/tests/vectorstore/`

## 1. Introduction

### What this phase changes and why

Milestone 1 stores approved chunks in **Chroma**. It uses one collection per user (`user_<id>`) plus a shared `core_kb`. Vectors are computed *inside* Chroma by `OpenAIEmbeddingFunction` during `collection.add()` and `collection.query()`. This is simple and matches the course, but it has gaps:

- Embedding is tied to the store. There is no batching, no retry on gateway 429s and no query cache.
- A question is embedded once per collection, so twice per question.
- The design conflicts with the Level-2 requirement of a **single Qdrant collection** with payload filtering ([overall reqs, *Vector Database Architecture*](../../../requirements/1.%20requirements_overall_lvl2.md); AI-20).

The capstone solved the first set of problems with an `Embedder` protocol, OpenAI/Gemini/local adapters, batching, exponential backoff and a query cache. It also added a Qdrant store with payload indexes, deterministic point ids and an indexer with a report. However, the capstone used **one collection per workspace** (`ws_<id>`). Its API could delete only a whole workspace (`feature_limitation.md`, phase 4 row). Its indexer deleted the old points *before* embedding the new ones.

Phase 4 moves M1 to the capstone's embedding and Qdrant design. It keeps what M1 already does better:

1. **Embedder port** (D3). Adapters are the course gateway (the default, D5), Gemini (optional), local sentence-transformers (optional) and a fake for tests. All remote adapters share batching, exponential backoff, a token-limit check, a dimension check and a bounded query-embedding cache. `OpenAIEmbeddings` stays usable on the LangChain route.
2. **VectorIndex port** (D3). There are two adapters:
   - `QdrantIndex`, the default. It runs in local mode (`QdrantClient(path=AI/data/qdrant)`) with **one collection `harness_chunks`** (D4). Payload indexes cover `owner_type`, `owner_id`, `doc_id` and `version`. Every read goes through a required isolation scope.
   - `ChromaIndex`, the kept M1 adapter. It is selectable by config and fed the same precomputed vectors.
3. **Indexer.** It replaces the store step of M1's `EmbeddingService` and works in this order: embed everything first, upsert the new version with deterministic ids, then filter-delete what is no longer current, then verify. M1's per-document replace and delete are kept and made failure-safe.
4. **Operations.** An indexer CLI (`index`, `search`, `stats`, `delete`, `reindex`, `migrate`) moves existing M1 Chroma data into Qdrant and re-embeds when the embedding model changes.

**Why not Pinecone.** The user's brief said "Pinecone to use Qdrant", but neither M1 nor the capstone ever adopted Pinecone. M1 uses Chroma, so the migration is **Chroma → Qdrant**. Gap §2.1 #2 recommends a Pinecone adapter. It is not adopted in M2 because it needs a cloud account and the D5 keys do not cover it. The VectorIndex port keeps it possible later (§4).

### Inputs

| From | What Phase 4 uses |
|---|---|
| P1 (M2) | Settings and provider auto-detect (which embedding provider is active, and its keys), the ports module where `Embedder` and `VectorIndex` Protocols are declared, and the DI container that injects one `Embedder` and one `VectorIndex` per AI process |
| P3 (M2) | Typed chunks (`langchain_core.documents.Document` with the §3.7 metadata plus P3's chunk-type key) and the "approved" signal from the chunk-review gate |
| M1 P4 | `EmbeddingService` (fetch → parse → chunk), `BackendClient`, the AI routes `/ai/documents/embed`, `DELETE /ai/documents/{doc_id}` and `/ai/collections*`, `UserDocumentStore` / `CoreKBStore` (reused inside `ChromaIndex`), and the existing `AI/data/chroma` data |
| M1 P0 | Chunk id `{doc_id}:v{version}:{chunk_index}`, the §3.7 metadata keys, `EMBEDDING_API_KEY` / `LLM_BASE_URL` / `EMBEDDING_MODEL`, the log format, and the `FakeEmbeddings` md5 hashing (§3.8) |

### Outputs

| Output | Used by |
|---|---|
| `Embedder` adapters: `GatewayEmbedder`, `GeminiEmbedder`, `LocalEmbedder`, `FakeEmbedder`, `LangChainEmbedder`, plus the `as_langchain(embedder)` bridge | P5 (query embedding, LangChain retriever), P6 (ragas embeddings), CLI |
| `VectorIndex` adapters: `QdrantIndex` (default) and `ChromaIndex` (kept), with `upsert(records)`, `delete(filters)`, `search(vector, k, scope, filters=None)`, `iter_chunks(scope, filters=None)`, `count(filters)`, `stats()` and `ping()` (README contract C3). The indexer bumps a per-owner revision after every upsert and filter-delete, so P5 can invalidate its BM25 cache | P5 (dense leg, BM25 corpus via `iter_chunks`), P6 (citations by `chunk_id`) |
| `Indexer.index_document(...)` → `IndexReport` | `EmbeddingService`, so the backend approve route (P1A/P3 contract) gets the report |
| Indexer CLI `python -m ai.vectorstore …` | operators, migration from M1, model switch |
| `/ai/documents/embed`, `DELETE /ai/documents/{doc_id}`, `/ai/collections*` and `/ai/health` on Qdrant | backend, P6 integration tests |

### What stays unchanged from M1

- **Process boundaries (D1).** Only the AI service touches embeddings and vectors. The backend still calls `POST /ai/documents/embed` from `approve-embedding` and still owns `documents.status` in SQLite (D2).
- **The approval gate.** Nothing is embedded before the owner approves, and core documents are embedded only after curator acceptance (M1 X1/X8).
- **Data identity.** The chunk id string, the §3.7 metadata keys and value types, the `owner_type` / `owner_id` semantics (`core` uses `owner_id=""`) and the D8 rule are unchanged. Under D8, a new version replaces the old one in the index, with no side-by-side versions.
- **The Knowledge Isolation Principle.** A query for user A sees only core plus A's own chunks. Only the mechanism changes, from choosing collections to a required filter.
- **Offline tests (D7).** Tests use the fakes, and live embedding tests stay behind `@pytest.mark.live`.

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | Embedding abstraction | Chroma's `OpenAIEmbeddingFunction` inside each collection, plus LangChain `OpenAIEmbeddings` from P1B factories (two separate code paths) | **`Embedder` port**: `model_id`, `dim`, `embed_documents(texts)`, `embed_query(text)` (LangChain-compatible names), injected by P1's DI | One embedding code path for indexing, querying, Qdrant, Chroma and ragas. The store no longer decides which model is used. Tests inject `FakeEmbedder`, which keeps M1's md5 hashing, so offline vectors match M1's fakes | §1.5 · `vectorstore/embedder.py::Embedder` (only `dim` + `embed`), `rag/ports.py::QueryEmbedder` | AI-21 (decouple embedding from chat) |
| 2 | Default provider | `OpenAIEmbeddingFunction(api_key=EMBEDDING_API_KEY, api_base=LLM_BASE_URL)` | **`GatewayEmbedder`**: OpenAI SDK `client.embeddings.create` with `base_url=LLM_BASE_URL` and the model-scoped `EMBEDDING_API_KEY`, model `text-embedding-3-small` (1536) | Kept from M1: the verified gateway setup. The capstone's `OpenAIEmbedder` builds `OpenAI(api_key=…)` without `base_url`, so it cannot reach the course gateway. Its key-prefix heuristics (`sk-`/`openai`) are replaced by P1's provider detection | §1.5 MATCH row · `embedder.py::OpenAIEmbedder`, `settings.py::_normalize_openai_key` | AI-21 |
| 3 | Gemini provider | none | **`GeminiEmbedder`** (optional, `gemini-embedding-001`, 3072), selected by env or auto-detect | Same capability as the capstone, plus one fix: errors raise `EmbeddingError`. The capstone **silently returned `FakeEmbedder` hash vectors** on any Gemini error (asserted by `test_gemini_embedder_falls_back_when_model_is_unavailable`). That writes meaningless vectors into the index without any warning | §1.5 BEYOND · `embedder.py::GeminiEmbedder` | AI-21 |
| 4 | Offline provider | none (no key → no embeddings) | **`LocalEmbedder`** (optional extra `sentence-transformers`, `all-MiniLM-L6-v2`, 384, normalised) | The system runs with no API key and no data leaving the machine. In the capstone, `LocalEmbedder` existed but `providers.get_embedder()` never returned it (no key → `EmbeddingError`). M2 wires it into auto-detect | §1.5 BEYOND · `embedder.py::LocalEmbedder`, `embedding_tool.py` (`provider="local"`) | AI-21 (self-hosted option) |
| 5 | LangChain route | `OpenAIEmbeddings` used directly by P1B/P5 | **`LangChainEmbedder`** wraps any LangChain `Embeddings` (incl. `OpenAIEmbeddings`) as an `Embedder`, and `as_langchain(embedder)` exposes any `Embedder` to LangChain | Keeps the course class demonstrable (gap §2.1 #9). The capstone dropped it. P5's LangChain retriever and P6's ragas get the *same* vectors as the index | §1.5 GAP row, §2.1 #9 | — |
| 6 | Batching, backoff, input checks | One embedding request per `add()` (the whole document). No retry, so a 429 fails the approval | Batches of `EMBEDDING_BATCH_SIZE` (64), order restored by `index`. Exponential backoff (1-2-4-8 s, 4 retries, with jitter) on 429 / 5xx / connection errors, with an injectable sleep. Empty texts and texts over 8191 tokens are rejected **with tiktoken** | Large PDFs no longer exceed request limits, and transient gateway limits no longer fail the approval. In the capstone, backoff ran **only when a client was injected (tests)**: with a real key, `OpenAIEmbedder` delegated to `EmbeddingTool.embed_batch`, which has no retry. M2 applies one backoff policy to every remote adapter. Token counting is kept from M1 (tiktoken) instead of the capstone's char/4 `estimate_tokens` | §1.5 BEYOND · `embedder.py::_is_retryable`, `_embed_batch`, `MAX_INPUT_TOKENS` | AI-21 |
| 7 | Query-embedding cache | none, and M1 embeds every question twice (once per collection) | Bounded LRU (`QUERY_EMBED_CACHE_SIZE`, default 1024) in `embed_query` only, keyed by `(model_id, text)` | Repeated questions cost no API call. The capstone's `_query_cache` was an **unbounded** dict keyed by text only, so a model switch could return stale vectors and memory grew without limit | §1.5 BEYOND · `embedder.py` `_query_cache` | AI-21 (cache; Redis → M3) |
| 8 | Dimension and model guard | Implicit: the Chroma collection takes the dimension of the first add | The dimension comes from the active adapter (gateway 1536, Gemini 3072, local 384, fake 64). Each point stores `embedding_model` in its payload. On start-up `QdrantIndex` compares the collection's vector size **and** a sample point's `embedding_model` with the active `Embedder`. On mismatch it refuses reads and writes and names the `reindex` command | A model switch can never mix vector spaces. The capstone checked size only (`_check_dim`), so two different 1536-dim models would mix silently. Its `EMBEDDING_DIM` defaulted to 3072 even for OpenAI (1536), which caused a mismatch unless the env was set by hand | `settings.py` (`DEFAULT_EMBEDDING_DIM=3072`), `qdrant_store.py::_check_dim` · feature_limitation "re-index on model change" | AI-21 (re-index on model switch) |
| 9 | Vector engine | Chroma `PersistentClient(AI/data/chroma)` | **Qdrant local mode** `QdrantClient(path=AI/data/qdrant)`, cosine distance. One client per AI process, held by the DI container behind a lock | Indexed payload filtering, exact `count` by filter, filter delete, paged `scroll` for BM25, and a configuration-only path to Qdrant server (AI-20) because callers depend on the port. The capstone opened a thread-local `QdrantClient(path=…)` per thread, which conflicts with the local folder lock. M2 keeps the capstone's single-instance rule (`providers.get_store` `lru_cache`) and applies it consistently | §1.6 BEYOND · `qdrant_store.py::QdrantStore`, `providers.py::get_store` | AI-20 (local mode now; server mode → M3) |
| 10 | Collection topology | `user_<id>` per user + `core_kb` (D6) | **One collection `harness_chunks`** for core and all users | Meets the Level-2 single-collection rule. One HNSW graph instead of one per user. User and core scores come from the same index, so they are directly comparable. No collection-name rules (M1 had to forbid user ids ending in `_`/`-`). Adding or removing a user creates or drops nothing. The capstone's `ws_<id>` per workspace had the same many-small-indexes problem | §1.6 · `qdrant_store.py::collection_name` (`ws_`) | AI-20, overall "Vector Database Architecture" |
| 11 | Payload schema and indexes | Chroma metadata, unindexed `where` scans | Payload = §3.7 metadata + `chunk_id`, `text`, `embedding_model`. Payload indexes: `owner_type`, `owner_id`, `doc_id`, `content_type` (P3's chunk-type key, README contract C2; keyword) and `version` (integer). Value types stay §3.7-compatible (no `None`, lists as JSON strings) so `ChromaIndex` accepts the same payload | Filters stay fast as the collection grows. One payload contract serves both adapters. The capstone indexed `doc_id`, `chunk_type`, `process_id`, `requirement_ids`, but had no `owner_*` or `version` | `store.py::FILTER_KEYS`, `qdrant_store.py::ensure_workspace` | AI-20 (payload indexes on `owner_type`, `owner_id`) |
| 12 | Isolation at query time | P5 picks two collections, queries each, merges the lists in Python | `search(vector, k, scope, filters)`, where **`scope` is required**. `scope_filter(user_id)` = `should[owner_type=core, must[owner_type=user, owner_id=<user>]]`, plus whitelisted `must` filters (`doc_id`, chunk type). One `query_points` call. `iter_chunks(scope)` uses the same filter for BM25 | One search instead of two, one embedding instead of two, one ranking. Isolation is enforced in one function that is unit-tested against a fake index, and the port has no unscoped search method. Unknown filter keys raise (kept from the capstone's `_to_filter`) | §1.6, §1.8 PARTIAL · `qdrant_store.py::search`, `_to_filter` | Knowledge Isolation Principle, AI-23.6, CORE-08 |
| 13 | Point identity | String id `{doc_id}:v{version}:{chunk_index}` per collection | Qdrant id = **UUIDv5**(project namespace, `{owner_type}:{owner_id}:{chunk_id}`). The readable M1 `chunk_id` stays in the payload | Qdrant accepts only uint or UUID ids, and uuid5 is deterministic, so re-upserting overwrites instead of duplicating (capstone `test_reupsert_replaces_not_duplicates`). The owner prefix is **new and required**: under M1 X1 a curator-accepted document is embedded as `core` with the *same* `doc_id`, and in one collection the user copy and the core copy would otherwise share point ids and overwrite each other | `qdrant_store.py::point_id`, `_POINT_NAMESPACE` | AI-16 (M1 D8 simplification) |
| 14 | Replace a document (UC-2) | Delete `where doc_id`, **then** add v2 (D8). If embedding fails, the document has 0 chunks | Embed all v2 chunks **first**. Upsert the v2 points. Filter-delete `owner + doc_id AND NOT has_id(v2 ids)`. Verify `count == len(v2)` and `versions == {N}` | No window where the document is missing, and no partially indexed versions: an embedding failure deletes nothing, and v1 keeps answering. Re-approving the same version removes surplus `chunk_index` points. The capstone `index_chunks` deleted first, kept going after failed batches and left a partial document | `indexer.py::index_chunks` (delete-then-embed) | AI-16 (D8), BE-14 (simplified) |
| 15 | Delete a document / a user | `DELETE /ai/documents/{doc_id}` → `where`-delete in the owner's collection. User removal → drop `user_<id>` | Same route → `FilterSelector` delete on `owner_type + owner_id + doc_id`, after an exact `count` that is returned. User removal → filter delete `owner_type=user, owner_id=<id>` | Kept from M1: per-document delete and replace, which the capstone's API lacked. It could delete only a whole workspace (`DELETE /api/workspaces/{id}`, feature_limitation). The owner is always part of the filter, so a user-copy delete can never remove the core copy with the same `doc_id` | `qdrant_store.py::delete_document`, `api/routes_workspaces.py` | AI-16, CORE-08 |
| 16 | Indexing service | `EmbeddingService.embed_document` does fetch → parse → chunk → `store.replace_document` → `verify` and returns `{collection, doc_id, version, chunk_count}` | `EmbeddingService` keeps fetch/parse/chunk and delegates storage to **`Indexer.index_document(owner, doc_id, version, chunks)`** → `IndexReport` (`chunks_in`, `points_written`, `replaced_points`, `failed_batches`, `elapsed_seconds`, `ok`). The response adds `report` and keeps the M1 keys | The backend can store a precise failure reason in `documents.status="failed"`. The work is measurable for logs and P6 evaluation, and the steps are testable with fakes. The M1 response shape is unchanged for existing callers | `indexer.py::IndexReport`, `index_chunks` | AI-21, CORE-02 |
| 17 | Chroma | The only store | **`ChromaIndex`** behind `VectorIndex`, selected with `VECTOR_BACKEND=chroma` (default `qdrant`). It wraps `UserDocumentStore` / `CoreKBStore`, receives **precomputed** embeddings from the `Embedder` (no embedding function), and implements `search(scope)` as two collection queries with one query vector | Course Chroma APIs stay demonstrable (gap §2.1 #1). Both adapters pass one shared contract test suite (upsert, replace, delete, isolation, iteration), which proves the port is truly swappable | §1.6 GAP rows, §2.1 #1 | AI-20 (M1 local option) |
| 18 | Migrating M1 data | n/a | CLI `migrate --from chroma`. It reads each `user_*` / `core_kb` collection with `get(include=[documents, metadatas, embeddings])`, checks that `owner_type`/`owner_id` in the metadata match the collection name, and upserts into `harness_chunks`. **Copy mode** reuses the vectors when the model matches (M1 used `text-embedding-3-small`, the M2 default, so no API calls are needed). **Re-embed mode** otherwise. The run is idempotent (deterministic ids), has a `--dry-run`, and prints per-collection counts before and after | No re-upload or re-approval is needed. The run is safe to repeat. The Chroma folder is left intact as a fallback (`VECTOR_BACKEND=chroma`) | — (capstone had no migration) | AI-21 (re-index migration script) |
| 19 | Indexer CLI | none (step-by-step tests only) | `python -m ai.vectorstore` with `index <file> --owner-type --owner-id`, `search "q" --user`, `stats`, `delete --doc-id`, `reindex` (re-embed every point's stored `text` with the active model into a fresh `harness_chunks`) and `migrate`. `--fake` uses `FakeEmbedder` and a separate folder `AI/data/qdrant_fake` | Operators can inspect and repair the index without the UI. A model switch is one command. Fake and real vectors never share a folder (kept from the capstone's `--fake` → `_fake` rule). `--workspace` is replaced by owner arguments that match the single-collection model | `vectorstore/__main__.py`, `tests/vectorstore/test_cli.py` | AI-21 |
| 20 | AI routes and health | `GET /ai/collections` lists Chroma collections. `GET /ai/collections/{name}/items?doc_id=` | Same paths. `collections` returns `harness_chunks` with counts per `owner_type`. `items` accepts `owner_type`/`owner_id`/`doc_id` and scrolls by filter. `/ai/health` adds `vector_backend`, `embedding_model`, `dim`, `points` and never raises | Existing callers and P6 log assertions keep working. Health reports a model/dimension mismatch before the first failed approval. The capstone `providers.health` counted workspaces | `providers.py::health` | AI-20, CORE-02 |

## 3. Data paths — M1 vs M2

### (a) Approve → embed → store

![Approve, embed and store: Chroma per-user collections vs Qdrant harness_chunks](../../../assets/phase-4-embed-store.svg)

- **Unchanged:** the frontend, the backend route and the AI contract `POST /ai/documents/embed`. `EmbeddingService` still fetches, parses and chunks; the chunks now come from P3.
- **New:** the storage step goes to the `Indexer`, which calls the `Embedder` port explicitly (batches of 64, backoff, token and dimension checks) instead of letting Chroma embed inside `add()`.
- **Changed:** points go to the one collection `harness_chunks` with owner and version in the payload and payload indexes. In M1 they went to `user_<id>` or `core_kb`.
- **Kept:** `ChromaIndex` stays selectable and receives the same precomputed vectors.

### (b) Replace and delete

![Replace and delete: Chroma delete-then-add vs Qdrant embed, upsert, then filter-delete](../../../assets/phase-4-replace-delete.svg)

- **Reordered:** M1 deletes v1 and then embeds v2, so a gateway failure leaves the document empty. M2 embeds first, upserts v2 next to v1 and only then removes the points that are not in the new id set.
- **Changed:** deletes are filter deletes that always include the owner (`owner_type`, `owner_id`, `doc_id`), so a user copy and a core copy with the same `doc_id` stay separate.
- **Changed:** removing a user is a filter delete on `owner_id`. In M1 it dropped a collection.
- **Kept from M1 (D8):** old versions are not kept in the index (AI-16.3 is a Milestone 3 step).

### (c) Query-time vector search with the isolation filter

![Query-time search: two Chroma collections vs one filtered Qdrant query](../../../assets/phase-4-query-search.svg)

- **Changed:** M1 queries `user_<id>` and `core_kb` separately (two embeddings, two searches, then a merge in Python). M2 embeds once, through the LRU cache, and runs one `query_points` with the scope filter `core OR (user AND owner_id)`.
- **Changed:** isolation moves from "which collections are opened" to a **required** `scope` argument on the port, with whitelisted extra filters.
- **New:** P5's BM25 corpus is read with `iter_chunks(scope)` (Qdrant `scroll` with the same filter). Fusion and reranking stay in Phase 5.

## 4. Dependencies, risks and open questions

### Depends on

- **P1.** Settings, provider auto-detect and the DI container. This plan proposes these settings for P1 to own: `VECTOR_BACKEND`, `QDRANT_PATH`, `QDRANT_COLLECTION`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_MAX_RETRIES`, `QUERY_EMBED_CACHE_SIZE`, `LOCAL_EMBEDDING_MODEL`. P1 also declares the `Embedder` and `VectorIndex` Protocols in its ports module.
- **P3.** Typed chunks and the review-gate approval. P4 needs the name of P3's chunk-type metadata key to index it.
- **P5 depends on P4.** It uses `search(vector, k, scope, filters)`, `iter_chunks(scope, filters)` and `Embedder.embed_query`.
- **P6 depends on P4.** It uses the payload's `chunk_id` for citations and `as_langchain(embedder)` for ragas.
- **P2.** No dependency.

### Risks

- **Local-mode folder lock.** Qdrant local mode allows one process per folder. The AI service must run with one uvicorn worker. The CLI cannot open `AI/data/qdrant` while the service runs: it must either detect the lock and tell the operator to stop the service, or call the AI routes instead. Server mode (AI-20) removes this limit in Milestone 3.
- **Replace is not atomic.** Local Qdrant has no multi-operation transactions. If the process dies between upsert and stale-delete, v1 and v2 points coexist. The next approve or `reindex` fixes this (deterministic ids), and the verify step reports it as `versions == {1, 2}`. P5 could additionally filter on the `documents` table's current version, but that is not planned.
- **`has_id` in local mode.** The stale-delete relies on `must_not: HasIdCondition`. Confirm with a real local-mode test early. The fallback is to delete `version != N`, then delete surplus `chunk_index` points.
- **Point-id collision between user and core copies.** If the owner prefix in the uuid5 name is dropped, curator acceptance silently overwrites the uploader's private points. This needs a dedicated test.
- **Dimension and model drift.** A change of provider by auto-detect (for example, a Gemini key added to `.env`) would switch the model. The start-up guard blocks this, but the AI service then refuses requests until `reindex` runs. Auto-detect for *embeddings* should therefore prefer the configured model over whichever key is present.
- **Local adapter weight.** `sentence-transformers` pulls in torch (large download), so it stays an optional extra and is not in the default requirements.
- **Chunking changes in P3.** Migrated M1 chunks keep M1's `recursive_section` boundaries until each document is re-approved, so retrieval quality is mixed during the transition.

### Open questions for the user

1. **Migration source.** Is copying M1 Chroma vectors as they are enough, or should `migrate` re-ingest every `embedded` document through P3's new parsers and chunkers? The second option means re-reading files via the backend; it gives better chunks but costs more calls.
2. **Rebuild strategy for `reindex`.** Should `reindex` drop and rebuild `harness_chunks` in place (simple, with downtime), or build a side collection and swap? A swap needs aliases or a configurable collection name. The proposal is drop-and-rebuild with a backup copy of the folder.
3. **Chroma's future.** Should `ChromaIndex` stay a full write and read adapter, or be read-only after migration (only a course demo)?
4. **Auto-detect precedence for embeddings.** Confirm the order: gateway (if `EMBEDDING_API_KEY` is set), then Gemini, then local. Should a missing key ever fall back to local automatically, given that this changes the vector space?
5. **Cache size.** Is 1024 query vectors per process acceptable? That is about 6 MB at 1536 dimensions.

### Notes

- **numpy/scipy (gap §2.1 #10).** The capstone has no numpy/scipy cosine utilities (§1.5 GAP rows), so P4 does not add any. M1's `FakeEmbeddings` and the Qdrant cosine distance cover the need. A `scipy.spatial.distance.cosine` demo, if wanted, belongs with P6 evaluation.
- **LangChain store wrappers.** `Chroma.from_documents()` and `vector_store.as_retriever()` (§1.6 GAP rows) are demonstrated through P5's LangChain retriever adapter over the `VectorIndex` port, not here.

### Milestone 3 next steps

- **Qdrant server mode** (HTTP or gRPC) with the same `harness_chunks` schema, replication, snapshots and quantization (AI-20).
- **Core-knowledge versioning:** keep old versions side by side, with `canonical_id` and `is_active` in the payload (AI-16.1–16.4).
- **Redis query-embedding cache** shared across instances (AI-21, BE-11), and Celery or background indexing for large documents.
- **Optional Pinecone adapter** behind `VectorIndex` (gap §2.1 #2).
- **Out of scope:** Graph RAG/Neo4j, HF transformers/datasets, LangSmith and matplotlib/TSNE embedding plots remain out of scope (D6).
