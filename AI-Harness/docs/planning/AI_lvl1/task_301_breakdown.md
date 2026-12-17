# TASK-301 Breakdown — AI Backend & Vector Database Integration

**Task list entry:** Build the AI backend and integrate the vector database
(Khoa Bui Trong, 15/09–17/09/2026, deliverable: *Vector DB Integration*).
Part of Phase 3, see [phase3_plan.md](phase3_plan.md) for the plan, the
branch/ownership rules and the contracts between TASK-301 … TASK-304.

# Introduction

## What TASK-301 is

TASK-301 is the **storage and embedding layer of the RAG system**. It sits
between the chunker (TASK-201-a) and the retrieval pipeline (TASK-302):

```
raw file → parsers (201/202) → Chunk[] (201-a) → [ TASK-301: embed → store in Qdrant ] → search (302) → API (303)
```

It takes `Chunk` records, turns each `Chunk.embedding_text` into a vector,
stores the vector plus the chunk's metadata **per workspace**, and exposes a
small `VectorStore` interface that TASK-302 (hybrid retrieval) and TASK-303
(API endpoints) call.

## Why it exists

The platform must answer questions about private ASPICE and AUTOSAR documents
with citations. A language model cannot read those documents on its own, so
the system first finds the few relevant passages and hands them to the model
(see *Theory* below). Finding "relevant by meaning" needs every chunk turned
into a vector and kept in a database that can answer "which stored vectors are
closest to this one, inside this workspace?". TASK-301 is that database and
the code that fills it.

## What it delivers

- `index_chunks(workspace_id, chunks, embedder, store) -> IndexReport`: embed
  and store a chunked document, idempotently.
- The `Embedder` and `VectorStore` protocols, a Qdrant implementation of
  `VectorStore`, an OpenAI implementation of `Embedder`, and a fake embedder
  for tests.
- Per-workspace isolation, payload filters and a plain vector `search`, plus
  `iter_chunks` for the BM25 side of TASK-302.
- `get_embedder()` / `get_store()` providers for TASK-303 to inject, and a CLI
  to index and search without the API.

## What it does not do

BM25, fusion and reranking (TASK-302), HTTP endpoints (TASK-303, TASK-402),
prompts (TASK-304), parsing and chunking (TASK-201/201-a/202), latency and
stability benchmarking (TASK-305). Nothing in this file is implemented yet.

# Concept

![Ingest and query flows: upload endpoint, parsers, chunker, embedder, Qdrant, hybrid RAG, PromptRegistry, LLM, cited answer](../../assets/phase3-rag-pipeline.svg)

The diagram shows two flows that share one Qdrant database. TASK-301 owns the
**Embedder** and the **Qdrant box**; everything else it touches belongs to
other tasks.

## Where TASK-301 sits

- **Ingest flow (`POST /api/upload`).** A file passes through the parsers
  (201/202) and the chunker (201-a) and arrives as `Chunk[]`. TASK-301 embeds
  each chunk's `embedding_text` (heading path + text), then upserts vector and
  payload into the workspace's collection. The endpoint that triggers this
  is TASK-303.
- **The shared Qdrant box.** One database, written by the ingest flow and read
  by the query flow. Each workspace is a separate collection, so a query in
  workspace A never sees workspace B.
- **Seam to TASK-201-a.** The only type TASK-301 imports from ingestion is
  `Chunk` (`app.chunking.Chunk`). Its ids are `doc_id` (the document) and
  `chunk_id` (`<doc_id>:<index:04d>`); ownership fields (`workspace_id`,
  `process_id`, `source_filename`, `source_format`) come from TASK-202. The
  whole `Chunk` is stored as payload and rebuilt on search.
- **Seam to TASK-302.** The query flow calls `VectorStore.search` (dense
  vectors, filters) and `VectorStore.iter_chunks` (all chunk texts of a
  workspace, so TASK-302 can build a BM25 index). TASK-302 declares its own
  ports (`VectorIndex`, `QueryEmbedder`) and does not import this package until
  integration; TASK-301 only has to satisfy them structurally.

# Theory

This section explains the ideas for a teammate who has not used them before.

## What RAG is and why the project needs it

**Retrieval-Augmented Generation (RAG)** means: before asking a language model
(LLM) a question, *retrieve* relevant passages from your own documents, put
them in the prompt as evidence, and let the model *generate* an answer from
that evidence. Without it the project would hit four problems:

- **Knowledge cutoff.** An LLM only knows what was in its training data. New
  AUTOSAR releases and the team's own project documents are not in it.
- **Hallucination.** Asked about something it does not know, an LLM often
  produces a fluent, confident and wrong answer. Supplying the source text
  and instructing the model to answer only from it greatly reduces this.
- **Private documents.** ASPICE work products, requirement specs and design
  documents are confidential. RAG keeps them in our own database and sends
  only the few relevant passages per question, instead of training a model on
  them or pasting whole files.
- **Citations.** An assessor needs to know *where* a statement came from.
  Because each retrieved chunk carries its document, heading path and section,
  the answer can cite `[1]`, `[2]` and the UI (TASK-404) can show the source.

The database work in TASK-301 is the "retrieve" half of that loop.

## Embeddings and vector similarity

An **embedding model** turns a piece of text into a list of numbers, a
**vector**, such that texts with similar meaning get vectors that point in
similar directions. "The software unit shall log errors" and "errors must be
recorded by the SW unit" land close together; "the tyre pressure" lands far
away. The number of values in the list is the **dimension** (3072 for
`text-embedding-3-small`; 384 to 1024 for common local models). Every vector
in one collection must have the same dimension.

To compare two vectors, use **cosine similarity**: the cosine of the angle
between them. It is 1.0 for identical direction, about 0 for unrelated and
negative for opposite. It ignores vector length, so only meaning direction
matters. Search then means: embed the question with the *same* model, and
return the stored vectors with the highest cosine score. Consequences that
shape the design:

- Documents and questions must use the same model and dimension, so the model
  name and dimension are configuration and are checked against the collection.
- A vector summarises the text it was given, so chunks must be small and
  focused (TASK-201-a) and `embedding_text` includes the heading path to add
  context to short fragments.
- Similarity is by meaning, so exact identifiers such as `SWS_Dem_00123` can be
  missed. That is why TASK-302 adds keyword (BM25) search next to this.

## What a vector database is

A **vector database** stores vectors together with metadata and answers
*nearest-neighbour* queries fast. Comparing the query with every stored vector
is exact but slow on large collections; vector databases use an **approximate
nearest neighbour (ANN)** index that trades a small loss of recall for a large
gain in speed. On top of that they provide what a plain index does not:
persistence, updates and deletes, and filtering by metadata.

## What Qdrant is

Qdrant is an open-source vector database written in Rust, with a Python
client (`qdrant-client`). Vocabulary used in this task:

| Qdrant term | Meaning | Used for |
| --- | --- | --- |
| Collection | A named set of points with the same vector size and distance metric. | One per workspace, `ws_<workspace_id>`. |
| Point | One record: an `id`, one or more vectors and a payload. | One per `Chunk`. |
| Payload | Arbitrary JSON stored with the point. | The full `Chunk` (heading path, type, requirement ids, source file). |
| Payload filter | A condition on payload fields applied *during* search. | Restrict to a `doc_id`, `chunk_type`, `process_id` or `requirement_ids`. |
| Payload index | An index on a payload field to make filters fast. | `doc_id`, `chunk_type`, `process_id`, `requirement_ids`. |
| HNSW | Hierarchical Navigable Small World graph, Qdrant's ANN index. | Default; no tuning in this task. |
| Named dense and sparse vectors | A point can carry several vectors, including sparse (keyword-weight) ones. | Not used by 301, but keeps a native hybrid search open for TASK-302. |
| Embedded (local) mode | `QdrantClient(path=...)` runs the engine inside the Python process, storing to a folder; `:memory:` keeps it in RAM. | Development, tests and the single-machine deployment. |
| Server mode | `QdrantClient(url=...)` talks to a separate Qdrant service (Docker). | If the platform later needs several backend processes. |

**Why it fits this project.** It supports metadata filtering natively
(workspace and process scoping, requirement lookups), runs embedded with no
service to operate (the README calls the tool offline-friendly), has an
in-memory mode for fast tests, offers sparse vectors for hybrid search, and
moves to server mode without changing the client API. The task list already
names Qdrant.

## Comparison of similar options

| Option | Local / offline use | Metadata filtering | Hybrid search | Ops burden | Fit here |
| --- | --- | --- | --- | --- | --- |
| **Qdrant** | Yes, embedded folder or memory; server optional | Rich payload filters with indexes | Dense and sparse vectors | Low embedded, moderate as server | **Chosen**: matches every requirement, one dependency |
| FAISS | Yes, library in-process | None; filtering and ids must be built by hand | No (dense only) | Lowest, but persistence and metadata are our code | README/WBS choice; weak for filters and per-workspace management |
| Chroma | Yes, embedded or server | Basic `where` filters | Limited | Low | Reasonable alternative; teammates already have a branch; less mature filtering and hybrid story |
| Milvus | Lite mode exists; full deployment is a cluster | Yes | Yes, dense and sparse | High (several services) | Over-scaled for one team's documents |
| Weaviate | Embedded option exists, mostly server | Yes | Built-in BM25 hybrid | Moderate to high | Capable but heavier, with its own schema and modules |
| pgvector | Needs PostgreSQL | Full SQL | Possible with full-text search | Moderate (a database to run) | Good if Postgres already existed; it does not, so it adds a service |
| Pinecone | No, managed cloud only | Yes | Yes | None to run, but a paid external service | Rejected: private documents must stay local |
| Elasticsearch / OpenSearch | Server only | Yes | Strong BM25 plus vectors | High (JVM cluster) | Overkill; better for TASK-302-style keyword search at scale |

## Embedding model choices

| | OpenAI `text-embedding-3-small` | Local model (for example `bge-small/base`, `e5-base`) |
| --- | --- | --- |
| Where it runs | OpenAI API | In-process via `sentence-transformers` |
| Dimension | 3072 (can be shortened) | 384 to 1024 depending on model |
| Needs | API key, network, per-token cost | One-time model download, CPU or GPU |
| Privacy | Chunk text is sent to a third party | Text never leaves the machine |
| Setup and speed | No install, fast batched calls | Heavy dependency, slower on CPU |
| Quality | Strong general English | Comparable for English, tunable, some are multilingual |

**Trade-off.** OpenAI is the shortest path and matches the WBS and the LLM
provider already in use, but it needs connectivity and sends document text out.
A local model is offline and private but adds a large dependency and a
download. Because vectors from different models are not comparable, switching
models means re-indexing every workspace, which is why the model name and
dimension are stored and checked, not assumed.

# Key concepts

| Term | Meaning here |
| --- | --- |
| Workspace | A user's document set, one Qdrant collection. Never mixed with another. |
| `doc_id` / `chunk_id` | Document identity and `<doc_id>:<index:04d>` chunk identity from `Chunk`. |
| `embedding_text` | `[heading path]` plus chunk text: the string that is embedded. |
| Point id | UUIDv5 of `chunk_id`, unique inside its workspace collection; same chunk in gives the same point. |
| Payload | The full `Chunk` stored with the vector; search rebuilds a `Chunk` from it. |
| `ScoredChunk` | A search hit: `Chunk` plus cosine `score` (higher is better). |
| Idempotent index | Re-indexing a document replaces its points; no duplicates, no stale chunks. |
| `iter_chunks` | Streams every chunk of a workspace so TASK-302 can build BM25. |

# Design decisions

## The three open decisions, resolved

1. **Qdrant vs FAISS: Qdrant, embedded mode.** The task list says Qdrant;
   WBS.md, README.md and `requirements.txt` say FAISS. Qdrant provides what
   TASK-302 needs and FAISS lacks: payload filters (workspace, document, chunk
   type, requirement ids), deletion by filter, persistence with metadata and
   sparse vectors. Embedded mode keeps the offline-friendly deployment with
   no service to run. Subtask 0 corrects WBS.md and README.md. The store sits
   behind `VectorStore`, so FAISS remains possible and this is reversible.
2. **Embedding model: OpenAI `text-embedding-3-small` as the default, local
   model as an opt-in `Embedder`.** The default needs no download, matches the
   WBS and the LLM provider, and 3072 dimensions is known up front. The
   local `bge`/`e5` embedder is added behind the same protocol only when
   offline use is required; it is not part of the first delivery. Model name
   and dimension come from config and are stored on the collection; opening a
   collection with a different model raises instead of mixing vectors.
3. **Isolation: one collection per workspace.** It mirrors the README's
   per-workspace index, makes `delete_workspace` a single collection drop and
   removes any chance that a missing filter leaks data across workspaces. The
   cost is more collections; with the small number of workspaces expected this
   is acceptable. A single collection with a `workspace_id` filter would be
   the fallback if the count grows.

## Other decisions

- **Interfaces first.** `Embedder` and `VectorStore` are protocols matching
  the contract in [phase3_plan.md](phase3_plan.md); Qdrant and OpenAI are
  implementations. Tests use a fake embedder and in-memory Qdrant, so no test
  needs network or an API key.
- **`VectorStore` interface.** `ensure_workspace`, `upsert`, `search`,
  `iter_chunks`, `delete_document`, `delete_workspace`, `count`, exactly as in
  the plan. **`iter_chunks(workspace_id, filters=None) -> Iterator[Chunk]`** is
  the addition to the original design: TASK-302 needs the text of every chunk
  in a workspace to build its BM25 index, and a vector search cannot provide
  that. It streams (Qdrant scroll) in pages instead of loading everything, and
  accepts the same filters as `search`.
- **Filter keys.** `doc_id`, `chunk_type`, `process_id`, `requirement_ids`, as
  fixed by the plan; an unknown key raises rather than being ignored.
- **Deterministic point IDs.** UUIDv5 of `chunk_id` within the workspace's
  collection, so re-ingesting overwrites rather than duplicates.
- **The chunk is the payload.** Every `Chunk` field (heading path, type,
  requirement ids, SVG path, `related_chunk_ids`, ownership tags) is stored,
  so retrieval returns what the citation UI needs without a second lookup.
- **Nothing silent.** Dimension mismatch, empty input, an over-long
  `embedding_text` and failed batches raise explicit errors.
- **Owns only its paths.** `backend/app/vectorstore/` and
  `backend/tests/vectorstore/`; only `requirements.txt` and its own
  `tasklist.md` row are shared (see the plan).

**Risk: teammates' branches.** `task301_qrant-vector-database`,
`TASK-301_AI-backend-and-chromadb` and `AI_DEV` on `origin` already contain
FAISS or Chroma `vector_store.py` and `rag_engine.py`, and
`task201_api-upload-file-endpoint` contains `app/main.py`, `config.py`. They
are not merged into `main`. This task neither depends on nor edits them;
naming, `config.py` and dependencies must be reconciled before anything is
merged to `main`, and the Qdrant decision communicated to those authors.

Package: `backend/app/vectorstore/` (new; imports only `app.chunking.Chunk`).

# Subtasks

Each subtask = one objective = one commit (`Task-ID: TASK-301`), tests
alongside. Status marks stay `[ ]` until the code is implemented and its tests
pass.

## ✅ [x] Subtask 0 — Decisions, dependencies and config

**Objective:** settle the open decisions and make the choice reproducible.

- [x] Record the three decisions above (already written here) and correct
  WBS.md and README.md where they say FAISS (separate `docs` commit first).
- [x] Add `qdrant-client` to `requirements.txt`; confirm the pinned `openai`
  (1.14.1) supports the embeddings call used; install locally.
- [x] Add settings in `app/vectorstore/settings.py` (not `app/config.py`, owned by TASK-303): `OPENAI_API_KEY`,
  `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `VECTOR_DB_PATH` (default
  `backend/data/vector_db/`), read from the environment.
- [x] `backend/data/vector_db/` is already ignored by `backend/.gitignore`.
- [x] The README.md and WBS.md FAISS corrections were made in a separate `docs`
  commit ("Replace FAISS with Qdrant in README and WBS").

## ✅ [x] Subtask 1 — Embedding client

**Objective:** turn text into vectors reliably and in batches.

- [x] `Embedder` protocol: `dim: int`, `embed(texts) -> list[list[float]]`.
- [x] `OpenAIEmbedder` (`embedder.py`): batches (for example 96 texts per
  request), exponential-backoff retry on rate limit and 5xx, keeps input
  order, skips nothing silently.
- [x] `FakeEmbedder`: deterministic hash-based vectors of fixed dimension for
  tests.
- [x] Guard: reject an `embedding_text` above the model's token limit instead
  of truncating.

## ✅ [x] Subtask 2 — Vector store interface and Qdrant implementation

**Objective:** create, write to, read from and delete a workspace's collection.

- [x] `VectorStore` protocol and `ScoredChunk` (`store.py`) as in the plan,
  including `iter_chunks`.
- [x] `QdrantStore` (`qdrant_store.py`): collection `ws_<workspace_id>` with
  the README's `[A-Za-z0-9_-]` rule (ids outside it are rejected, not
  rewritten, so two workspaces cannot collide); cosine distance;
  dimension checked against `Embedder.dim`; local `path=` or `:memory:`.
- [x] Payload indexes on `doc_id`, `chunk_type`, `process_id`,
  `requirement_ids`.
- [x] `iter_chunks` via paged scroll; `delete_document` by `doc_id` filter;
  `delete_workspace` drops the collection; `count`.

## ✅ [x] Subtask 3 — Indexing service (Chunk[] to store)

**Objective:** one call that indexes a chunked document.

- [x] `index_chunks(workspace_id, chunks, embedder, store) -> IndexReport`
  (`indexer.py`): embed `embedding_text`, upsert with payload from
  `dataclasses.asdict(chunk)`, in batches.
- [x] Chunks without a `doc_id` are rejected (bare Markdown has none).
- [x] Idempotent re-ingest: delete the points of the same `doc_id` first, then
  insert, so a changed document leaves no stale chunks.
- [x] `IndexReport`: chunks in, points written, elapsed time, failed batches.

## ✅ [x] Subtask 4 — Search primitive

**Objective:** the plain vector search that TASK-302 builds on.

- [x] `store.search(workspace_id, vector, k, filters=None) ->
  list[ScoredChunk]`; `ScoredChunk` = score plus a `Chunk` rebuilt from the
  payload.
- [x] Filters translated to Qdrant conditions; list fields such as
  `requirement_ids` match on membership.
- [x] `search_text(workspace_id, query, k, embedder, store, filters=None)`
  convenience (`search.py`) that embeds, then searches.
- [x] Vector search only; BM25 and reranking belong to TASK-302.

## ✅ [x] Subtask 5 — Backend wiring

**Objective:** expose the store and embedder to the rest of the backend.

- [x] `get_embedder()` and `get_store()` (`providers.py`, exported by
  `app.vectorstore`): cached singletons read from the environment, plus
  `reset_providers()`, for TASK-303 to inject.
- [x] Do **not** create `app/main.py` here (`run.py` points to `app.main:app`
  which is missing); TASK-303 owns it.
- [x] `health()` helper (never raises): store reachable, workspace count; TASK-303
  may surface it in `/api/health`.

## ✅ [x] Subtask 6 — CLI and smoke test

**Objective:** prove end to end, without the API, that indexing and search work.

- [x] `python -m app.vectorstore index <markdown> --workspace demo`: chunk,
  embed, store, print the `IndexReport`.
- [x] `python -m app.vectorstore search "query" --workspace demo -k 4`: print
  ranked chunks with score and heading path.
- [x] `--fake` flag uses `FakeEmbedder` (no API key); it defaults `--db` to a
  separate `_fake` folder. Without `--fake` and without a key the CLI exits 1.

## ✅ [x] Subtask 7 — Tests

**Objective:** verify behaviour without network access.

- [x] Unit tests in `backend/tests/vectorstore/` with `FakeEmbedder` and
  `:memory:` Qdrant: upsert then search returns the same chunk; re-ingest
  leaves no duplicates; two workspaces never see each other's data; dimension
  mismatch raises; filters narrow results; `iter_chunks` yields every chunk
  once; batch and retry logic.
- [x] One opt-in integration test with `OpenAIEmbedder`, skipped without
  `OPENAI_API_KEY`.
- [x] `python -m pytest backend/tests/vectorstore` passes and the full backend
  suite still passes.

# Out of scope

- BM25, hybrid fusion, reranking (TASK-302).
- Upload and query HTTP endpoints, `app/main.py` (TASK-303, TASK-402).
- Prompts and citations formatting (TASK-304).
- Latency and stability benchmarking (TASK-305; the CLI can supply its
  harness).
- Local embedding model implementation, unless required later.
- Tuning chunk sizes or `k` (needs the question set from TASK-405).

# Suggested order and commits

0 (docs first) → 1 ‖ 2 → 3 → 4 → 5 → 6 → 7, with each subtask's tests in its
own commit or the same commit. Per
[.claude/commit-template.md](../../.claude/commit-template.md): document changes
first, then one subtask per commit, all with `Task-ID: TASK-301`.
