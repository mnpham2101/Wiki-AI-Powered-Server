# Phase 5 — Hybrid retrieval & reranking (Milestone 2)
> Gap-analysis sections: §1.8 Retriever · M1 source plans: [phase-5](../milestone_1/phase-5-retrieval-dense-sparse.md), [phase-0 §3.3, §3.4, §3.9 X2 and X14](../milestone_1/phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6), [phase-6](../milestone_1/phase-6-integration-use-cases.md) (`/api/ask` with `strategy`) · Capstone reference: `backend-backup/app/rag/` (`ports.py`, `models.py`, `tokenizer.py`, `bm25.py`, `fusion.py`, `rerank.py`, `filters.py`, `retriever.py`, `langchain_adapter.py`, `_demo.py`, `__main__.py`), `backend-backup/app/vectorstore/search.py` and `qdrant_store.py`, `backend-backup/tests/rag/`

## 1. Introduction

**What this phase changes and why**

- **M1 runs one retrieval method per call.** The caller picks dense or sparse (default dense, Phase 0 X2), and the method searches two Chroma collections, `user_<id>` and `core_kb`. M1's own test cases show that each method misses one kind of question:
  - sparse returns nothing for a paraphrase that shares no word with the text (case P1);
  - dense matches on meaning and can miss a rare code such as `ZX-4471` (case S1).
- **M2 adopts the capstone's hybrid pipeline.**
  - Dense and BM25 search run in parallel.
  - Reciprocal Rank Fusion (RRF) merges their two ranked lists.
  - A reranker reorders the shortlist, and the top-k are returned.
  - The search runs over P3's single Qdrant collection `harness_chunks`. One server-built isolation filter covers both methods.
- **Two §1.8 rows are closed:**
  - the LangChain `BaseRetriever` adapter (BEYOND), so that P6's LCEL chain runs on the hybrid retriever;
  - the course's `as_retriever(search_type="mmr" | "similarity_score_threshold")`, built as a demonstration adapter that cannot leave out the isolation filter.
- **Where M1 is already better than the capstone, M2 keeps M1:**
  - **Isolation.** A user sees their own chunks plus core. The capstone could only isolate whole workspaces.
  - **Privacy.** The query text is never logged.
  - **Input checks.** Input is validated strictly.
  - **Comparable scores.** One BM25 index covers user + core, so the IDF is shared.

**Inputs**

| From | What Phase 5 uses |
|---|---|
| M2 P1 | `AI/ai/ports.py` Protocols `Retriever`, `Reranker`, `Embedder`, `VectorIndex`; the `AIDeps` bundle and `build_default_deps()`; settings `from_env`; the fakes `FakeEmbedder`, `FakeVectorIndex` and `FakeReranker` |
| M2 P3 | `Embedder.embed(texts)` with its query cache; `VectorIndex.search(vector, k, scope, filters=None)` plus the payload-only scan `iter_chunks(scope, filters=None)` (README contract C3); payload keys `owner_type`, `owner_id`, `doc_id`, `version` with their payload indexes; an indexer hook that fires on upsert and on filter-delete; the retained Chroma adapter |
| M2 P4 | Typed-chunk payload keys: `content_type` (README contract C2), `heading_path` / `section`, `caption`, the table header, the diagram source |
| M2 P2 | The async route style. Nothing else. |
| M1 P5 | The mock corpus `AI/tests/test-assets/p5-retrieval/` (alice, bob, core, `queries.json`) and the strategy semantics of `dense` and `sparse` |

**Outputs**

| Output | Used by |
|---|---|
| `HybridRetriever`, which implements `Retriever.retrieve(user_id, query, k, *, strategy="hybrid", filters=None) -> list[RetrievedChunk]` and `retrieve_with_trace(...)`, wired in `AIDeps.retriever` | P6 manual engine, P6 evaluation |
| `RetrievedChunk(content, metadata, score, sources)` and `RetrievalTrace(dense, sparse, fused, results)` | P6, `/ai/retrieve` |
| `POST /ai/retrieve` with `{user_id, query, strategy, k, filters?, owner_scope?, debug?}` → `{results, trace?}` | the backend `AIClient.retrieve` for P1's MCP `workspace_search`; manual debugging |
| `HarnessRetriever(BaseRetriever)` and `course_vector_retriever(...)` | P6 LCEL engine; course demonstrations |
| Rerankers `LexicalReranker`, `CrossEncoderReranker`, `NoopReranker`, chosen by `RERANKER` | `AIDeps.reranker` |
| The CLI `python -m ai.retrieval … --explain [--demo]`, plus the log events `retrieve.done`, `retrieve.bm25_built`, `retrieve.rerank_fallback`, `retrieve.isolation_violation` | developers, P6 debugging |

**What stays unchanged from M1**

- **Package and logging:** the package `AI/ai/retrieval/` and the logger `ai.retrieval`. The query text is never logged.
- **Validation:** `user_id` is checked against the Phase 0 pattern. The identity comes only from the backend's `X-User-Id`, never from a request body.
- **Limits:** `k` is 1–20, default 4. An empty query raises `ValueError`.
- **Strategies:** `dense` and `sparse` remain selectable and keep their M1 meaning: one method only, with no fusion and no rerank.
- **Sparse rules:** a chunk that shares no token with the query is never a hit (the overlap rule). Ties break on `chunk_id`.
- **Endpoint:** the path `/ai/retrieve` stays, and so does the `{"results": [{content, metadata, score}]}` shape. All changes to it are additive.
- **Test data:** the mock corpus and its isolation cases are reused.

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | Retriever port and wiring | Module function `retrieve(user_id, query, strategy="dense", k=4, *, where, client, embedding_function)`. The Chroma client and the embedding function are passed in per call or built inside the function. | `HybridRetriever` implements P1's `Retriever` Protocol: `retrieve(user_id, query, k, *, strategy="hybrid", filters=None)` plus `retrieve_with_trace`. `build_default_deps()` builds it once from the injected `Embedder`, `VectorIndex`, `Reranker` and `RetrievalConfig`. M1's `retrieve()` stays as a thin wrapper over `AIDeps.retriever`. | Callers no longer know about Chroma or embedding functions. Swapping Qdrant for Chroma, or one reranker for another, is a settings change. Tests inject `FakeVectorIndex` and `FakeEmbedder` instead of seeding a temporary Chroma folder. | §1.8 BEYOND (full hybrid retriever); `rag/ports.py` (`Retriever`, `VectorIndex`, `QueryEmbedder`), `rag/retriever.py::build_retriever`, `api/defaults.py::LazyRetriever` | AI-03, CORE-01 (prep) |
| 2 | Dense search | Two `collection.query(query_texts, n_results=k, where)` calls, one each on `user_<id>` and `core_kb`. Score = `1 − distance`. The two lists are merged by score. | One `Embedder.embed([query])` call (P3, cached), then one `VectorIndex.search(vector, k=candidates, scope, filters)` on `harness_chunks` with the scope filter. The score is Qdrant's cosine similarity. | One HNSW search instead of two searches plus a merge, and a single score space. Repeated queries reuse the cached embedding. The same code runs unchanged on the retained Chroma adapter. | §1.8 PARTIAL (`index.query(filter)` ≈ `store.search`); `vectorstore/search.py::search_text`, `vectorstore/qdrant_store.py::QdrantStore.search` (`query_points`) | Overall "Vector Database Architecture", AI-03 |
| 3 | Isolation enforcement | Scope = the collections that are opened (`scope_collections`). `tag()` overwrites the owner fields from the collection the hit came from. | The server builds the scope filter `owner_type=core OR (owner_type=user AND owner_id=<id>)` and ANDs it into **both** searches (dense `search` and the BM25 corpus scan). Callers can only narrow it with `owner_scope` = `all`, `user` or `core`, which P1's `workspace_search` and P6's evaluation use. `owner_type` and `owner_id` are rejected as caller filters. A post-check drops any hit outside the scope and logs `event=retrieve.isolation_violation` at ERROR. | The principle and the isolation tests are kept from M1. One enforcement point now protects a single shared collection, and the post-check catches an adapter that translates the filter wrongly. The capstone isolated whole workspaces and had no "own documents + core" scope. | §1.8; `vectorstore/qdrant_store.py::collection_name` (one collection per workspace) | Knowledge Isolation Principle, AI-23.6 |
| 4 | Where the BM25 corpus comes from | Every sparse call reads both collections with `collection.get(where)` and rebuilds BM25. | Corpus = the Qdrant payload, read by a payload-only scan (no vectors) under the same scope filter (see the cache details below the table). Two other sources were rejected: SQLite, which the backend owns and which would need a second copy of the chunk text; and P4's canonical Markdown, which includes chunks that are not yet approved and would need its own isolation logic. | No rebuild per query, as in M1, and no full scroll per query, as in the capstone. The vector store stays the single source of truth, so BM25 never sees text that dense search cannot. One index over user + core keeps M1's shared IDF. | §1.8 PARTIAL; `rag/bm25.py::Bm25Cache` (`_signature`, `invalidate`), `vectorstore/qdrant_store.py::iter_chunks` (`scroll`) | AI-03, CORE-09 (latency) |
| 5 | BM25 scoring | `BM25Retriever.from_documents(preprocess_func=tokenize)`, with scores read from the private attribute `retriever.vectorizer`. The default rank_bm25 IDF goes negative on tiny scopes (M1 measured −0.549). Overlap rule. | `Bm25Index` over a `BM25Okapi` subclass with IDF `ln(1 + (N − n + 0.5)/(n + 0.5))`, `k1=1.5`, `b=0.75`. The overlap rule and the `chunk_id` tie-break are kept. M1's `BM25Retriever` path stays as a selectable course adapter (`SPARSE_BACKEND=langchain`). | A new user with three chunks still ranks correctly. Scores are never negative, so negative matches need no special case. The code no longer depends on a private attribute. | §1.8 PARTIAL ("rank-bm25 (BM25Okapi) with custom IDF floor"); `rag/bm25.py::_PositiveIdfBm25`, `Bm25Index` | AI-03 |
| 6 | Text indexed by BM25 | The chunk's `page_content` only. | `indexed_text(payload)`: heading path or section, chunk text, caption, table header, diagram source and requirement-style IDs, taken from P4's typed-chunk payload. | A question that names a section, a figure caption or a table column finds the chunk even when the body text does not repeat it. | `rag/bm25.py::indexed_text` | AI-03 (retrieving tables and diagrams) |
| 7 | Tokenizer | `[a-z0-9]+(?:-[a-z0-9]+)*`, lower-cased. Hyphenated codes such as `ZX-4471` stay whole. | One `tokenize(text, parts=True)` for chunks, queries and the lexical reranker. It joins tokens across `-`, `_` and `.`, so `ZX-4471`, `SRS_BSW_00003` and `5.2.1` each stay one token. It also emits the parts of `-` and `_` identifiers and drops a sentence-final period. | Exact-ID queries match exactly, and partial IDs such as `4471` still match. It combines M1's hyphen rule with the capstone's underscore and dot rule; the capstone's tokenizer alone splits `ZX-4471`. | `rag/tokenizer.py::tokenize` | AI-03 |
| 8 | Fusion | None (hybrid was deferred in M1 §6). | `rrf({"dense": ids, "sparse": ids}, k=60)`: each chunk scores the sum of `1/(k + rank)`. A duplicate counts once, at its best rank. Ties break on `chunk_id`. Each fused hit records its `sources`. | Cosine and BM25 scores never need normalising. A chunk found by both searches moves up. It is deterministic and testable with plain lists. | §1.8 BEYOND ("vector + BM25 → Reciprocal Rank Fusion"); `rag/fusion.py::rrf` | AI-03, CORE-02 |
| 9 | Running the two searches | One search per call. | Both searches run concurrently: dense waits on the network for the embedding, BM25 is CPU-bound. Sync callers use a small thread pool; P2's async routes use `asyncio.to_thread`. If one search fails (for example, the embedding provider is down), the other's results are returned and the trace and log carry `degraded=dense`. | Hybrid latency is about that of the slower search instead of their sum. A provider outage falls back to keyword search instead of failing the question. The capstone ran the two searches one after the other and failed as a whole. | `rag/retriever.py::HybridRetriever.retrieve_with_trace` (sequential) | AI-03, CORE-09 |
| 10 | Lexical reranker | None. | `LexicalReranker` reads the top `RERANK_TOP_N=30` fused hits. Score = coverage of the query terms (stopwords removed) + the share of ID-like query tokens found + 0.5 if the whole query appears as a phrase. Ties keep the fused order (stable sort). It is the default for `hybrid`. | Chunks that contain the exact code or phrase asked for move up. It needs no model and no download and is deterministic offline. Known limitation: its score replaces the RRF score (see §4 risk 1). | §1.8 BEYOND ("lexical reranker"); `rag/rerank.py::LexicalReranker`, `NoopReranker` | AI-03 (names the lexical default as the gap), CORE-02 |
| 11 | Cross-encoder reranker | None. | `CrossEncoderReranker`: sentence-transformers `CrossEncoder`, model from `RERANKER_MODEL` (default `BAAI/bge-reranker-base`). It is imported lazily, and tests can inject a model. Selected with `RERANKER=cross-encoder`. If the package or the model is missing, it falls back to lexical and logs `event=retrieve.rerank_fallback` at WARNING. `RERANKER=none` keeps the fused order. | Semantic relevance on the shortlist fixes the lexical limitation (`feature_limitation.md` row 3) without making a model of about 1 GB a default dependency. It shares the optional `sentence-transformers` install with P3's local embedder. | §1.8 BEYOND ("Cross-encoder reranker option"); `rag/rerank.py::CrossEncoderReranker`, `rag/retriever.py::_resolve_reranker` | AI-03 ("upgrade default reranker to cross-encoder") |
| 12 | Metadata filters | The raw Chroma `where` dict is passed through, with any operator allowed (a malformed one gives 400). It is applied inside each collection. | Only whitelisted keys: `doc_id`, `version`, `chunk_type` (M1 `content_type`), `file_type`, `source`, `language`, `section`. Scalar → `FieldCondition(MatchValue)`, list → `MatchAny`. The filters are ANDed (`must`) with the scope filter, which is itself a `should` of the core branch and the user branch. The same filter spec is evaluated in memory on BM25 hits. Unknown keys and owner keys → 400. The Chroma adapter translates the same spec into `where`. The HTTP field becomes `filters`; `where` is accepted as an alias. | No operator injection. The filtered keys use P3's payload indexes. Dense and BM25 apply identical rules. | §1.8 (`index.query(filter={...})`); `rag/filters.py` (`FILTER_KEYS`, `matches`), `vectorstore/qdrant_store.py::_to_filter` | AI-23.6, AI-16.4 (groundwork for a version filter) |
| 13 | Strategy values and default | `dense` or `sparse`, default `dense` (X2). `hybrid` → 422. | `dense`, `sparse` and `hybrid` on `/ai/retrieve`, `/ai/rag/query` and `/api/ask`. The default becomes `hybrid`. `dense` and `sparse` each run one search with no fusion and no rerank, exactly as in M1. | Hybrid finds both the rare code (case S1) and the paraphrase that shares no word (case P2). The single searches stay available for course demonstrations and for A/B comparison on P6's evaluation set. | §1.8; `rag/__main__.py` (`--mode hybrid, vector, bm25`), `rag/retriever.py` (`retrieve_vector`, `retrieve_bm25`) | AI-03 |
| 14 | Candidate widths and limits | `k` 1–20, default 4. Dense asks each collection for `k`. | `RetrievalConfig` from P1 settings: `RETRIEVAL_CANDIDATES=30` per search, `RERANK_TOP_N=30`, `RRF_K=60`, `RERANKER`, `RERANKER_MODEL`, `BM25_CACHE_SCOPES`. `k` 1–20 and the default 4 are kept. | The API contract is kept from M1. The widths can be tuned on P6's evaluation set without code changes. | `rag/models.py::RetrievalConfig` (`candidates`, `rerank_top_n`, `rrf_k`, `default_k`) | AI-03, CORE-02 |
| 15 | Result model | `RetrievedChunk(content, metadata, score)` with `to_dict()`. Score = cosine or BM25. | The same fields plus `sources` (`dense`, `sparse` or both). The metadata is the full payload, including `chunk_id`, `owner_type`, `owner_id`, `doc_id`, `version`, `heading_path` and `chunk_type`. The meaning of `score` is documented per strategy: reranker score for `hybrid`, RRF score with `RERANKER=none`, cosine or BM25 for the single searches. | P6's code and the `/ai/retrieve` contract stay valid (the change is additive). `sources` shows which search found each chunk. The capstone's names `vector` and `bm25` become `dense` and `sparse`, to match the strategy names. | `rag/models.py::RetrievedChunk` (`chunk`, `score`, `sources`) | AI-08 (citations need `doc_id` and `version`) |
| 16 | LangChain retriever adapter | None. P6's LCEL chain calls `retrieve()` directly. | `HarnessRetriever(BaseRetriever)` with the fields `retriever`, `user_id`, `strategy`, `k` and `filters` (pydantic v2 `model_config`). It returns `Document`s whose metadata is the full payload plus `score` and `sources`. `user_id` is fixed at construction; no per-call override exists. | P6's `{"context": retriever, "question": RunnablePassthrough()}` chain runs on the hybrid retriever. Citations keep `doc_id` and `version`; the capstone adapter kept only source, heading, `chunk_id` and score. `.invoke`, `.batch` and LangChain callbacks work. | §1.8 BEYOND ("LangChain BaseRetriever adapter"), §1.11 LCEL MATCH; `rag/langchain_adapter.py::LangChainHybridRetriever`, `rag/langchain_chain.py` | AI-03, AI-10 (groundwork for the LangChain adapter) |
| 17 | Course `as_retriever` search types | Deferred: it needed `langchain-chroma`, which is not in M1's dependencies. | A demonstration factory, `course_vector_retriever(user_id, search_type, **kw)`. It builds `QdrantVectorStore(client=<P3's shared client>, collection_name="harness_chunks", embedding=OpenAIEmbeddings)` and calls `.as_retriever(search_type="similarity", "mmr" or "similarity_score_threshold", search_kwargs={k, fetch_k, lambda_mult or score_threshold, filter=<scope filter>})`. Only this factory builds it, so the scope filter is always present. It is not on the default path. | Closes the §1.8 GAP row with the taught API, and isolation stays enforced. MMR adds the course's diversity option, which can be compared against RRF on P6's evaluation set. | §1.8 GAP (`vector_store.as_retriever(search_type=…)`); not in the capstone | AI-03 |
| 18 | Debug output and logs | One line: `event=retrieve.done strategy user k results user_hits core_hits top top_score`. No query text. | `RetrievalTrace(dense, sparse, fused, results)` is returned by `/ai/retrieve` when `debug=true`, with `chunk_id`, rank, score and sources for each stage. `event=retrieve.done` gains `dense= sparse= fused= reranker= bm25_cache=hit/miss degraded= ms=`. A new event `retrieve.bm25_built scope= chunks= ms=`. A CLI: `python -m ai.retrieval "<q>" --user alice --strategy hybrid --explain [--demo]`, with an in-memory demo corpus. | Explains offline why each chunk ranked where it did. Kept from M1: the query text never appears in logs. The capstone logged the first 50 characters of the query and `print`ed chunk lists in `routes_query`. | `rag/retriever.py::RetrievalTrace`, `rag/__main__.py` (`--explain`, `--demo`), `rag/_demo.py::demo_index` | AI-23.5, CORE-02 |
| 19 | Tests | The M1 corpus (alice, bob, core; `ZX-4471`, `QV-9032`, `SM-12`) seeded into a temporary Chroma with `FakeEmbeddingFunction`. Exact BM25 scores. An isolation matrix over the 2 strategies. | The same corpus is seeded through P3's indexer into `QdrantClient(":memory:")`, and also run against `FakeVectorIndex`. The capstone's unit tests are ported (fusion, rerank, tokenizer, BM25, retriever, CLI). New hybrid cases: S1 and P1 both reach the top-k, with the capstone's concept-based fake embedder for the paraphrase. The isolation matrix covers 3 strategies × 2 users × 3 `owner_scope` values. The exact BM25 numbers are re-baselined for the positive IDF. A live test is marked `@pytest.mark.live`. | Deterministic and offline. Isolation is tested on the real filter translation (Qdrant in-memory) as well as on fakes. | `tests/rag/*` (`conftest.py::FakeEmbedder`, `FakeIndex`; `test_retriever.py::test_workspaces_are_isolated`) | AI-04 (regression base), AI-23.6 |

**BM25 cache (row 4).** M2 keeps the parsed corpus in memory instead of reading it from Qdrant on every query:

- **Tokens per owner.** Chunk text is tokenised once per owner. The core corpus is tokenised once and shared by all users.
- **One index per query scope.** A `Bm25Index` is built for each query scope (user X ∪ core). The indexes sit in an LRU cache keyed by (core revision, user revision).
- **Revisions.** P3's indexer bumps an owner's revision on every upsert and filter-delete. The bump invalidates every cached index that includes that owner.
- **Safety check.** The capstone's signature (count, `doc_id` set, `chunk_id` set) runs as a periodic check, in case an invalidation is missed.

## 3. Data paths — M1 vs M2

![Phase 5 query to retrieval: Milestone 1 dense OR sparse versus Milestone 2 dense and BM25 in parallel, RRF, reranker and top-k with the isolation filter](../../../assets/phase-5-query-retrieval.svg)

- **Choice → combination.** M1 runs dense **or** sparse, chosen by `strategy`. M2's default `hybrid` runs both searches in parallel, fuses them with RRF (ranks only) and reranks the top 30. The single searches remain as `dense` and `sparse`.
- **Isolation.** In M1, isolation means opening only `user_<id>` and `core_kb`. In M2, it is one server-built filter on the single `harness_chunks` collection, applied to both searches and checked again on the results.
- **New stages.** Embedding goes through P3's `Embedder` port with a query cache. Dense search goes through `VectorIndex.search`. BM25 reads from a cache instead of rebuilding.
- **Output.** The results gain `sources` and, on request, a per-stage `RetrievalTrace`. A failed search degrades the answer to the other search instead of failing it.

![Phase 5 BM25 corpus: Milestone 1 rebuilt from Chroma on every call versus Milestone 2 cached per owner scope from the Qdrant payload and invalidated by the indexer](../../../assets/phase-5-bm25-corpus.svg)

- **Rebuild → cache.** M1 reads every in-scope chunk and rebuilds BM25 on each sparse call. M2 builds the index once per scope (user X ∪ core) and reuses it until P3's indexer changes a document of that user or of core.
- **Source.** The corpus is still read from the vector store, now as a payload-only scan under the same isolation filter as dense search. Another user's chunks therefore never enter any BM25 index.
- **IDF.** M2 uses a positive IDF, and filters run after scoring but before the top-30 cut. A filter therefore never changes the IDF, and one cached index serves every filter. In M1 the `where` filter shrank the corpus first, and the IDF changed with it.

## 4. Dependencies, risks and open questions

**Depends on**

- **P1:** `ports.py` (`Retriever`, `Reranker`, `Embedder`, `VectorIndex`), `AIDeps` and `build_default_deps()`, settings `from_env`, and the port fakes.
- **P3:** the `Embedder` and `VectorIndex` adapters (Qdrant and the retained Chroma adapter), the payload indexes on the owner and document keys, and the indexer hook.
- **P4:** the names of the typed-chunk payload keys.
- **P2:** async only.
- **Consumers:**
  - P6 uses `AIDeps.retriever`, `HarnessRetriever`, `RetrievedChunk.to_dict()` (now with `sources`) and the strategy default.
  - P1's MCP `workspace_search` uses `POST /ai/retrieve` with `owner_scope`.

**Assumptions about other phases' interfaces**

- **A1. P3 `VectorIndex` and filters:**
  - **Resolved (README contract C3):** the payload-only scan is P3's `iter_chunks(scope, filters=None)`, and dense search is `search(vector, k, scope, filters=None)`.
  - `scope` is the required owner scope, and `filters` holds the whitelisted, backend-neutral metadata conditions. Each adapter translates them. The Qdrant translation is the one in row 12.
- **A2. P3 invalidation hook:** P3's indexer bumps a per-owner revision after each upsert and filter-delete, with the `(owner_type, owner_id)` that changed. This is confirmed in P3's outputs table.
- **A3. P4 payload key names (resolved, README contract C2):** the chunk-type key is M1's `content_type`, which gains the value `diagram`. Where this plan writes `chunk_type`, read `content_type`. The filter whitelist still accepts `chunk_type` as an alias, because the capstone used that name.
- **A4. P3 embedding call:** P3's `Embedder` has no separate query method. Dense search calls `embed([query])`, and P3's cache makes repeated queries free.

**Risks**

1. **The lexical reranker overrides fusion.** Its score replaces the RRF score. A chunk that only dense search found (a paraphrase with no shared words) scores 0 and can fall out of the top-k. This is the limitation that `feature_limitation.md` row 3 and AI-03 describe.
   - Mitigation: a hybrid test asserts that case P2 stays in the top-k; the cross-encoder option; open question 2.
2. **BM25 memory.** Each active user's index repeats the core statistics.
   - Mitigation: an LRU bounded by `BM25_CACHE_SCOPES`, with shared token lists per owner.
   - At this scale (tens of users, thousands of chunks) the cost is small. Native sparse vectors are the Milestone 3 answer.
3. **Missed invalidation.** Invalidation happens in-process. This is safe only while the indexer and the retriever share one process, which Qdrant local mode already forces through its folder lock.
   - The periodic signature check is the safety net.
   - Moving the indexer to a worker (Celery, Milestone 3) would need revisions stored in Qdrant or SQLite.
4. **Shared Qdrant client.** The parallel searches and a cache-miss scan share P1's single local-mode client.
   - P3's adapter must serialise calls if the client is not thread-safe.
   - The capstone's pattern of one client per thread on a single path is not ported, because it conflicts with the folder lock.
5. **Score meaning changes for P6.** Under `hybrid`, `score` is a reranker score, so a fixed cosine threshold for "weak evidence" (M1 open question 2) no longer applies. P6's grounding policy must use per-strategy thresholds or none.
6. **Cross-encoder cost.**
   - It needs a one-time online download of about 1 GB.
   - CPU latency for 30 pairs is an estimated few hundred milliseconds.
   - `bge-reranker-base` is English-centred. A multilingual model (for example `BAAI/bge-reranker-v2-m3`) is heavier.
7. **M1 test baselines change.** The positive IDF and the filter-after-scoring rule change M1's exact BM25 numbers, for example 1.472 and −0.549. The tests are re-baselined, and the plan records the reason.
8. **Bypassing isolation via `as_retriever`.** An `as_retriever` built outside `course_vector_retriever` would have no scope filter.
   - Mitigation: it stays out of `AIDeps`, and a test asserts that the filter is present.
9. **Capstone side effects not ported.** The capstone's `clean_text_noise` rewrote `chunk.text` in place during retrieval. M2 does not port this: cleaning noise is P4's job at ingest, and retrieval never mutates payloads.

**Open questions for the user**

1. **Default reranker.** Should it be `lexical`, for capstone parity and deterministic offline behaviour, or `cross-encoder`, as AI-03 asks? If cross-encoder: which model (English `bge-reranker-base` or multilingual `bge-reranker-v2-m3`), and is the one-time download acceptable?
2. **Blending.** Should the lexical reranker blend its score with the normalised RRF score instead of replacing it, so that dense-only paraphrase hits are not pushed out?
3. **Default strategy.** Should `/api/ask` default to `hybrid`, superseding Phase 0 X2? And should the UI show a strategy selector, or keep it API-only?
4. **Dependency for the `as_retriever` demo.** May the project add `langchain-qdrant` for it? Or should MMR and score-threshold be demonstrated only on the Chroma adapter, with `langchain-chroma`?
5. **Degraded mode.** Is returning the other search's results when one search fails acceptable, or should `hybrid` fail outright?
6. **Trace in the UI.** Should the backend expose the debug trace (for example `/api/retrieve?debug=true`) to curators or admins in the UI? P1 already adds `AIClient.retrieve` for `workspace_search`; showing the trace is a separate decision.

**Milestone 3 next steps**

- AI-03 question-type routing and multi-query retrieval for comparative questions.
- LangGraph nodes `retrieve`, `check_evidence` and `rerank` (AI-01). They wrap the same `Retriever` and `Reranker` ports.
- Qdrant native sparse vectors and the server-side hybrid Query API. These would replace the in-memory BM25 cache and its invalidation logic.
- AI-16.4 version-aware retrieval: `is_active`, `canonical_id` and a version selector on top of row 12's filter whitelist.
- A hosted reranker (for example Cohere Rerank) behind the `Reranker` port.
- PostgreSQL RLS as an additional isolation layer (BE-05).
