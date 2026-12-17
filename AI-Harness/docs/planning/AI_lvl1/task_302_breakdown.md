# TASK-302 Breakdown — Hybrid RAG Pipeline (Vector + BM25 + Rerank)

**Task list entry:** Build the Hybrid RAG pipeline: Vector + BM25 + Rerank
(see [tasklist.md](tasklist.md)). Part of Phase 3; plan, contracts and
ownership are in [phase3_plan.md](phase3_plan.md). Nothing in this document is
implemented yet; it is the specification the subtasks below will deliver.

# Introduction

## What TASK-302 is

TASK-302 is the **retrieval layer** of the RAG system: given a question, it
returns the few chunks of a workspace that are most likely to contain the
answer. It sits between the store (TASK-301) and the query API (TASK-303):

```
Chunk[] in Qdrant (301) → [ TASK-302: embed query → vector ‖ BM25 → fuse → rerank ] → top-k RetrievedChunk → API (303) → prompt (304)
```

It exposes one call, `Retriever.retrieve(workspace_id, query, k, filters)`,
and one factory, `build_retriever(store, embedder, ...)`.

## Why

The LLM only sees what retrieval hands it, so the answer cannot be better than
the retrieved chunks (see *Theory*). ASPICE and AUTOSAR text is hard for a
single retriever: questions mix natural language ("how is the watchdog
supervised?") with exact identifiers (`[SRS_BSW_00003]`, `SWS_Os_00012`,
`5.2.1`). Embeddings capture meaning but blur identifiers; keyword search
captures identifiers but misses paraphrase. Combining both, then reordering
the shortlist with a more precise model, covers both failure modes.

## What it delivers

- `app.rag` package: `RetrievedChunk`, `Retriever`, `build_retriever`, and the
  ports `VectorIndex` and `QueryEmbedder`.
- A per-workspace BM25 index built from the store, with a tokenizer that keeps
  requirement IDs intact.
- Reciprocal Rank Fusion of the vector and BM25 rankings.
- A `Reranker` protocol with a dependency-free lexical fallback and an
  optional cross-encoder implementation.
- A CLI to query a workspace and inspect each stage, and offline unit tests.

## What it does not do

Embedding and storing chunks (TASK-301), prompts (TASK-304), the HTTP query
endpoint and LLM call (TASK-303), and measuring retrieval quality on a question
set (TASK-405). See *Out of scope*.

# Concept

![Ingest and query flows: upload endpoint, parsers, chunker, embedder, Qdrant, hybrid RAG, PromptRegistry, LLM, cited answer](../../assets/phase3-rag-pipeline.svg)

The diagram is shared by all four Phase 3 tasks. TASK-302 is the green
**Hybrid RAG pipeline** box on the query flow. Five stages, each with one job:

## 1. Embed the query

The question is turned into a vector by the same embedding model that indexed
the chunks (TASK-301's `Embedder`, seen here through the `QueryEmbedder` port:
only `embed`). Using a different model would put query and chunks in unrelated
spaces and make similarity meaningless.

## 2. Vector search

`VectorIndex.search(workspace_id, vector, k=candidates, filters)` returns the
nearest chunks by cosine similarity, best first. This finds paraphrases and
related wording. It is asked for more results than the final `k`
(default 20-30), because fusion and reranking need a wider pool to choose from.

## 3. BM25 search

In parallel, a lexical index over the workspace's chunk texts scores the same
query by exact term overlap. The index is built from
`VectorIndex.iter_chunks(workspace_id, filters)`, so it always describes what
is actually stored, and it is cached per workspace (see *Design decisions*).
This finds `SRS_BSW_00003` when the embedding did not.

## 4. Fuse

Two ranked lists become one with Reciprocal Rank Fusion (RRF). RRF uses ranks
only, so the cosine scores and BM25 scores, which live on different scales,
never need normalising. A chunk found by both lists rises; each result
remembers which retrievers found it (`sources`: `"vector"`, `"bm25"`).

## 5. Rerank

The fused top-N (default 20-30) is re-scored by a `Reranker` that reads query
and chunk together and returns the final top-k. The default is lexical and has
no dependencies; a cross-encoder can be plugged in.

## Seams

- **In, from 301.** Only the structural `VectorStore` methods `search` and
  `iter_chunks`, plus `Embedder.embed`. 302 declares them as `VectorIndex` and
  `QueryEmbedder` in its own package and does not import `app.vectorstore`
  until the integration wave; tests use in-memory fakes. Hits arrive as
  objects with `.chunk` (a `Chunk`) and `.score`.
- **Out, to 303.** `Retriever.retrieve(...) -> list[RetrievedChunk]`, each with
  the `Chunk` (its `doc_id`, `chunk_id`, `heading_path`, `chunk_type`,
  `requirement_ids`, `source_filename`...), the final `score` and `sources`.
  303 maps these to the `sources` array of `POST /api/query` that the citation
  UI reads.
- **Out, to 304 (via 303).** 303 converts each `RetrievedChunk` into a
  `ContextItem` (label, source, location, `chunk_type`, text). 302 does not
  know about prompts or `ContextItem`.

# Theory

## RAG and why retrieval decides answer quality

A language model does not know a project's documents and cannot be re-trained
on each upload. **Retrieval-Augmented Generation** splits the work: a
retriever finds the relevant passages, and the model is prompted to answer
*from those passages*, citing them. Two consequences:

- If the right passage is not retrieved, the model either says it does not
  know or, worse, invents an answer. No prompt fixes a missing chunk.
- If irrelevant passages fill the prompt, they dilute it and cost tokens.

So the retriever is judged on one thing: is the evidence in the top-k? That is
what this task optimises.

## Dense (embedding) retrieval

An embedding model maps text to a vector so that similar *meaning* gives a
nearby vector. The query vector is compared to every chunk vector (cosine
similarity, via an approximate nearest-neighbour index such as Qdrant's HNSW).
Strengths: paraphrase and synonyms ("shall monitor" vs "must supervise"),
questions phrased differently from the source, cross-lingual matches.

Weakness: **exact identifiers and rare terms.** A token like `SRS_BSW_00003`
is meaningless to the model's vocabulary, split into sub-words, and ends up
near any other requirement ID. A question naming one requirement may return
its neighbours instead. The same happens with version numbers, register names
and dotted section numbers.

## Sparse retrieval and BM25

Sparse retrieval represents text as the **words it contains** and scores by
overlap. The classic function is **BM25** (Okapi BM25). For a query with terms
`t`, the score of a document `D` is the sum over terms of:

```
IDF(t) * ( tf(t,D) * (k1 + 1) ) / ( tf(t,D) + k1 * (1 - b + b * |D| / avgdl) )
```

Intuition for each part:

- **Term frequency (`tf`).** A chunk that mentions the term more often is more
  likely to be about it, but with **diminishing returns**: `k1` (typically
  1.2-2.0) controls saturation, so the 10th occurrence adds little.
- **Inverse document frequency (`IDF`).** A term found in few chunks (a
  specific requirement ID) is strong evidence; a term found in most chunks
  ("shall", "the") is almost none. Rare terms dominate the score.
- **Length normalisation (`b`).** A long chunk contains any word by chance more
  often. `|D| / avgdl` compares the chunk with the average length, and
  `b` in [0, 1] sets how strongly to penalise length (`b=0.75` typical,
  `b=0` none).

For AUTOSAR this is the exact-match safety net: `[SRS_BSW_00003]`,
`SWS_Os_00012`, `ECU`, `BswM`, `NvM` are precisely the rare, decisive terms
BM25 rewards and embeddings blur. Its weakness is the mirror image: it cannot
match "supervise" to "monitor" or handle a reworded question.

## Hybrid search

Run both and combine. The two retrievers fail on different queries, so their
union has higher recall than either. The question is how to merge lists whose
scores are not comparable.

## Score fusion and Reciprocal Rank Fusion

Merging by score requires normalising (min-max, z-score) two distributions
that shift with every query; it is fragile. **Reciprocal Rank Fusion** ignores
scores and uses only rank. A document's fused score is the sum, over the
rankings that contain it, of

```
RRF(d) = Σ  1 / (k + rank_r(d))          k = 60 (constant), rank starts at 1
```

`k` damps the advantage of the very top ranks; 60 is the value from the
original paper and works well without tuning.

**Worked example.** Vector ranking: A, B, C. BM25 ranking: C, A, D
(B absent from BM25, D absent from vector).

| Doc | Vector rank | BM25 rank | RRF score | Fused rank |
| --- | --- | --- | --- | --- |
| A | 1 | 2 | 1/61 + 1/62 = 0.01639 + 0.01613 = 0.03252 | 1 |
| C | 3 | 1 | 1/63 + 1/61 = 0.01587 + 0.01639 = 0.03226 | 2 |
| B | 2 | - | 1/62 = 0.01613 | 3 |
| D | - | 3 | 1/63 = 0.01587 | 4 |

A, found by both, wins although it was first in only one list. C, first in
BM25 and third in vector, beats B, which only one retriever found. That is the
point of fusion: agreement outranks a single strong vote.

## Reranking: cross-encoders versus bi-encoders

The embedding model used for vector search is a **bi-encoder**: query and
chunk are encoded *separately*, so chunk vectors are precomputed and search is
fast, but the two texts never interact inside the model. A **cross-encoder**
reads query and chunk *together* in one pass and outputs a relevance score.
It sees word-level interactions ("not", numbers, negation, which requirement
is being asked about), so it is markedly more accurate, but nothing can be
precomputed: cost is one model pass per (query, chunk) pair.

Hence the two-stage design: the cheap retrievers narrow thousands of chunks to
a shortlist, and the expensive reranker orders only the **top-N** (20-30).
Reranking everything would be too slow; reranking too few caps the recall the
first stage achieved.

## Libraries compared

**Lexical / sparse retrieval**

| Option | What it is | Pros | Cons | Fit here |
| --- | --- | --- | --- | --- |
| `rank_bm25` | Pure-Python BM25 (`BM25Okapi`) | Tiny, simple, in-memory, no server | Scores all documents per query (slow beyond ~100k chunks); unmaintained; no persistence | Chosen for now: workspaces are small, index is rebuilt from the store |
| `bm25s` | NumPy/SciPy sparse-matrix BM25 | Much faster, can save to disk | Extra dependencies; younger API | Upgrade path if `rank_bm25` is too slow |
| Qdrant sparse vectors (BM42 / SPLADE) | Sparse vectors stored in Qdrant next to dense ones; BM42 is an attention-weighted BM25 variant, SPLADE a learned sparse model | One store, server-side hybrid query, persistent | Needs a sparse encoder model (download); changes 301's schema; SPLADE handles unseen IDs less predictably than plain BM25 | Future option; needs a 301 change, so not now |
| Elasticsearch / OpenSearch | Full-text search server | Mature BM25, analyzers, scale | A second service to run, sync and secure; overkill for an offline-friendly tool | Rejected |

**Rerankers**

| Option | What it is | Pros | Cons | Fit here |
| --- | --- | --- | --- | --- |
| bge-reranker via `sentence-transformers` (`CrossEncoder`) | Open cross-encoder (`BAAI/bge-reranker-base`, `-large`) | Accurate, local, free | Model download, torch dependency, slower on CPU | Optional implementation behind the protocol |
| FlashRank | Small ONNX rerankers, CPU-friendly | Very light, fast, no torch | Smaller models, slightly lower quality | Good lightweight optional choice |
| Cohere Rerank | Hosted API | Strong quality, one HTTP call | API key, network, cost, sends document text to a third party | Opt-in only; conflicts with offline use |
| LLM-as-reranker | Prompt an LLM to score or order the candidates | No extra model, flexible | Slowest and costliest, non-deterministic, prompt-sensitive | Not by default |

## Metadata filtering

Chunks carry `doc_id`, `chunk_type`, `process_id`, `requirement_ids`
(the filter keys 301 supports). Filtering narrows candidates *before* scoring
("only tables", "only this document", "only chunks mentioning SRS_BSW_00003").
Both retrievers must honour the **same** filter: the vector side by passing it
to `search`, the BM25 side by building/reading the index over
`iter_chunks(workspace_id, filters)`. Otherwise fusion would mix filtered and
unfiltered results.

## Tuning top-k and top-N

Three numbers, all in `RetrievalConfig`:

- `candidates` (per retriever, e.g. 30): how wide the first stage casts.
- `rerank_top_n` (e.g. 20-30): how many fused results the reranker reads.
- `k` (default 5, from the caller): how many chunks reach the prompt.

Larger `candidates`/`top_n` raise recall and latency; larger `k` adds context
but also noise and prompt cost. Defaults are starting points to be tuned on the
question set from TASK-405.

## How retrieval is evaluated

Build a set of questions, each labelled with the chunk(s) that answer it.
Then measure:

- **recall@k**: the share of questions whose correct chunk is in the top-k. The
  main metric, because the LLM can use the evidence only if it is there.
- **MRR** (mean reciprocal rank): the mean of `1 / rank` of the first correct
  chunk; rewards putting it at position 1 rather than 5.

Compare vector-only, BM25-only, hybrid and hybrid + rerank on the same set to
show each stage earns its cost. The question set and the report belong to
TASK-405; this task only makes each stage separately callable so the
comparison is possible.

# Key concepts

| Term | Meaning here |
| --- | --- |
| Dense retrieval | Vector search on embeddings; matches meaning. |
| Sparse retrieval | Term-overlap search; matches exact words and IDs. |
| BM25 | Sparse scoring: term frequency (saturating, `k1`) x IDF, normalised by length (`b`). |
| RRF | Rank-based fusion: `Σ 1/(k+rank)`, `k=60`. |
| Bi-encoder | Encodes query and chunk separately; fast, precomputable. |
| Cross-encoder | Reads query and chunk together; accurate, run on the shortlist only. |
| Candidates / top-N / k | First-stage width / rerank width / results returned. |
| Port | A `typing.Protocol` 302 declares for what it needs (`VectorIndex`, `QueryEmbedder`). |
| `RetrievedChunk` | A `Chunk` plus final `score` and `sources` (`"vector"`, `"bm25"`). |

# Design decisions

- **Ports, not imports.** `VectorIndex` (`search`, `iter_chunks`) and
  `QueryEmbedder` (`embed`) are declared in `app.rag`; 301's `VectorStore`
  and `Embedder` satisfy them structurally. Tests use fakes; no network,
  API key or model download is ever needed.
- **BM25 built from the store, per workspace, cached.** The index is built
  from `VectorIndex.iter_chunks(workspace_id)` on first use and kept in a
  per-workspace cache. It is invalidated and rebuilt when the workspace's
  chunk count or its set of `doc_id`s changes (re-ingest, delete). The store
  stays the single source of truth; no BM25 files to keep in sync. Filtered
  queries filter the cached chunks in memory by the same keys as the store.
- **RRF as the default fusion, `k=60`.** No score normalisation and no weights
  to tune. Weighted RRF or score fusion can be added behind the same function
  signature if TASK-405 shows a need.
- **`Reranker` protocol with a fallback.** `rerank(query, candidates, top_k)`.
  The default `LexicalReranker` scores query-term coverage and phrase/ID
  matches, has no dependencies and is deterministic. An optional
  `CrossEncoderReranker` (`sentence-transformers`) is imported lazily and is
  never required by the tests or the default config. If it fails to load,
  `build_retriever` falls back to the lexical one with a logged warning.
  `reranker=None` means the default; a no-op reranker keeps the fused order.
- **Tokenisation keeps identifiers intact.** The BM25 tokenizer lowercases
  and splits on whitespace and punctuation but keeps whole: requirement IDs
  (`SRS_BSW_00003`, `SWS_Os_00012`, with or without brackets), dotted section
  numbers (`5.2.1`) and version-like numbers. Underscore-joined identifiers
  are not split. Optionally it also emits the sub-parts (`srs`, `bsw`) so a
  partial query still matches. The same tokenizer runs on query and chunks.
  What to index per chunk: `text` plus the `heading_path` and
  `requirement_ids`, so a chunk is findable by its section title or its ID
  even if the ID is not in the visible text.
- **Chunk types handled by type.** `table` chunks are indexed on their full
  Markdown text so cell values and header names match; `diagram` chunks are
  indexed on caption and PlantUML text (participant and message names);
  `text` chunks on text. Ranking treats all types alike; `chunk_type` is
  exposed as a filter and preserved in the result so 304 can format each kind.
- **Deterministic ordering.** Ties break on `chunk_id`, so results are stable
  across runs and testable.
- **Nothing silent.** Unknown workspace, empty query or `k < 1` raise a clear
  error; an empty workspace returns `[]`.

Package: `backend/app/rag/` (new; depends on `app.chunking` only for the
`Chunk` type).

# Subtasks

Subtasks 1, 2 and 3 are **parallel-safe** after Subtask 0: each is a pure
module with no dependency on the others (BM25 index, fusion function,
reranker). Subtasks 0, 4, 5, 6 are sequential. Each subtask is its own commit
(`Task-ID: TASK-302`); tests for a module go in the same or the following
commit. Status marks change only in a separate `docs` commit once code and
tests pass.

## [x] Subtask 0 — Models, ports and dependencies

**Objective:** fix the contract so the other subtasks can be written in
parallel.

- [x] `app/rag/models.py`: `RetrievedChunk(chunk, score, sources)` (frozen
      dataclass) and `RetrievalConfig` (`candidates`, `rerank_top_n`,
      `rrf_k=60`, `bm25_k1`, `bm25_b`, `default_k`).
- [x] `app/rag/ports.py`: `VectorIndex` (`search`, `iter_chunks`) and
      `QueryEmbedder` (`embed`) as `typing.Protocol`, matching
      [phase3_plan.md](phase3_plan.md).
- [x] `app/rag/__init__.py` exports the public names.
- [x] Add `rank-bm25` to `backend/requirements.txt` and install it locally.
- [x] `tests/rag/conftest.py` with `FakeIndex` and `FakeEmbedder` fixtures.

## [x] Subtask 1 — BM25 index

**Objective:** lexical search over a workspace's chunks that finds exact
identifiers.

- [x] `app/rag/tokenizer.py`: tokenizer that keeps requirement IDs, dotted
      numbers and underscore identifiers whole; same function for query and
      chunks.
- [x] `app/rag/bm25.py`: `Bm25Index.build(chunks)` and
      `search(query, k) -> list[(Chunk, score)]` over `rank_bm25`; indexed
      text as decided above (text, heading path, requirement IDs; by type).
- [x] Per-workspace cache with invalidation on chunk count / `doc_id` set
      change; supports the filter keys `doc_id`, `chunk_type`, `process_id`,
      `requirement_ids`.
- [x] Documents with no matching term score 0 and are dropped, not returned.

## [x] Subtask 2 — Fusion (RRF)

**Objective:** merge ranked lists into one without comparing scores.

- [x] `app/rag/fusion.py`: `rrf(rankings, k=60) -> list[(chunk_id, score,
      sources)]` for any number of rankings, keyed by `chunk_id`.
- [x] Records which ranking(s) contributed (`sources`).
- [x] Deterministic tie-break on `chunk_id`.
- [x] Unit test reproduces the worked example above (A, C, B, D).

## [x] Subtask 3 — Reranker

**Objective:** reorder the fused shortlist by query-chunk relevance.

- [x] `app/rag/rerank.py`: `Reranker` protocol; `NoopReranker` (keeps input
      order); `LexicalReranker` (query-term coverage, exact ID and phrase
      bonus, no dependencies, deterministic).
- [x] `CrossEncoderReranker` over `sentence-transformers`, lazily imported,
      documented as optional; not in `requirements.txt` by default.
- [x] Reranker reads `Chunk.text` (and heading path); returns the top-k with
      a final score.

## [x] Subtask 4 — Retriever

**Objective:** compose the stages behind the public contract.

- [x] `app/rag/retriever.py`: `HybridRetriever.retrieve(workspace_id, query,
      k=5, filters=None)`: embed → vector search and BM25 (same filters) →
      RRF → rerank top-N → top-k `RetrievedChunk`.
- [x] `build_retriever(store, embedder, *, reranker=None, config=None)`
      returns a `Retriever`; default reranker as decided above.
- [x] Deduplicate by `chunk_id`; empty workspace returns `[]`; empty query or
      `k < 1` raise.
- [x] Each stage callable on its own (vector-only, BM25-only) so TASK-405 can
      compare them.

## [x] Subtask 5 — CLI

**Objective:** run a query without the API and see what each stage did.

- [x] `python -m app.rag "query" --workspace demo -k 5 [--filter
      chunk_type=table] [--mode hybrid|vector|bm25] [--no-rerank]`.
- [x] Prints rank, final score, `sources`, `doc_id`, `heading_path` and a text
      snippet; `--explain` also shows per-stage ranks.
- [x] Works against the real store from 301 once merged; until then usable
      with a fake index for a demo.

## [x] Subtask 6 — Tests

**Objective:** verify behaviour offline, in `backend/tests/rag/`.

- [x] BM25: an exact requirement ID query ranks its chunk first; ID and
      dotted number survive tokenisation; cache is rebuilt after the chunk
      count changes; filters restrict results.
- [x] Fusion: worked example; single ranking passes through; tie-break is
      stable.
- [x] Reranker: lexical reranker promotes the chunk with the exact term;
      no-op keeps order.
- [x] Retriever with fakes: a paraphrase query is found by vector, an ID
      query by BM25, both appear in `sources` when found by both; filters
      apply to both retrievers; empty workspace returns `[]`; `k` is honoured.
- [x] Table and diagram chunks are retrievable by their cell values / caption.
- [x] No test needs a network, an API key or a model download; the
      cross-encoder test, if present, skips itself when the package is
      missing.

# Out of scope

- Embedding, storage, workspace management (TASK-301).
- Prompt building and citation formatting (TASK-304); the query endpoint and
  LLM call (TASK-303); the citation UI (TASK-404).
- The retrieval question set, recall@k / MRR measurement and tuning of
  `candidates`, `rerank_top_n`, `k` (TASK-405).
- Latency and stability benchmarks (TASK-305).
- Sparse vectors, BM42 or SPLADE inside Qdrant (would change 301's schema);
  query rewriting, multi-query expansion and hosted rerankers.
