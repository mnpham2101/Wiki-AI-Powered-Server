# Phase 5 — Retrieval: Dense and Sparse (Overall Report)

## Objective

Phase 5 finds the stored chunks that best answer a question. It adds the package `AI/ai_service/retrieval/` and one route, `POST /ai/retrieve`. The caller picks one of two **retrieval strategies**: `dense` (search by meaning, with Chroma vectors) or `sparse` (search by words, with BM25). Every search runs over exactly two collections: the user's own `user_<id>` and the shared `core_kb`. The hits are merged, sorted by score, cut to `k`, and tagged with their owner.

**Key deliverables:**
- `retrieve(user_id, query, strategy, k, *, where, client, embedding_function)`: the one public function ([service.py](../../AI/ai_service/retrieval/service.py))
- `RetrievedChunk(content, metadata, score)` and `sort_top_k` ([models.py](../../AI/ai_service/retrieval/models.py))
- `scope_collections` and `tag`: which collections a user may search, and how a hit is labelled ([scope.py](../../AI/ai_service/retrieval/scope.py))
- `dense_search` ([dense.py](../../AI/ai_service/retrieval/dense.py)) and `sparse_search` ([sparse.py](../../AI/ai_service/retrieval/sparse.py)), written in parallel, one file each
- Route `POST /ai/retrieve` ([routes_retrieve.py](../../AI/ai_service/api/routes_retrieve.py))
- A mock corpus with 14 query cases ([test-assets/p5-retrieval](../../AI/tests/test-assets/p5-retrieval)) and a loader ([p5_corpus.py](../../AI/tests/test-scripts/p5_corpus.py))
- The log event `event=retrieve.done ...`
- An opt-in live test with real embeddings

**What it does NOT do:**
- No hybrid search, no rank fusion, no reranking, no automatic choice of strategy (the caller chooses)
- No answer generation: Phase 6 calls `retrieve()` and builds the prompt
- No backend change. The backend does not call `/ai/retrieve`, because nothing in Phase 6 needs it
- No score threshold: dense always returns neighbours, even weak ones

---

## Concepts

### What retrieval is

Phase 4 stored chunks. Retrieval is the read side: given a question, return the few chunks most likely to contain the answer. The answer model in Phase 6 only sees those chunks, so a chunk that retrieval misses can never reach the answer. Retrieval quality limits answer quality.

Two questions decide the design:
1. **How is a chunk scored against the question?** That is the *strategy*: dense or sparse
2. **Which chunks may be scored at all?** That is the *scope*: the user's own collection plus the shared one

### Strategy 1: dense retrieval (search by meaning)

Dense retrieval compares **embeddings**. The embedding function (from [Phase 4](Phase4_Overall_report.md)) turns the question into a vector of 1536 floats. Chroma returns the stored chunks whose vectors are closest. Closeness is **cosine distance**. This project stores every collection in cosine space, so:

```
score = 1 - cosine distance = cosine similarity     (about 0 to 1, higher is better)
```

Because an embedding captures meaning, a question and a chunk can match with **no shared word**. This is the main strength. The weakness is exact strings: a product code such as `ZX-4471` has no "meaning", so its vector is not especially close to the chunk that holds it.

Dense retrieval always returns the `k` nearest chunks. It has no notion of "nothing relevant". A question on a topic that is not stored still gets `k` low-scoring chunks back.

### Strategy 2: sparse retrieval (search by words)

Sparse retrieval counts **words**. It uses **BM25**, a scoring formula from classic search engines. Each chunk is a bag of tokens. For each word of the question, BM25 asks three things:

| Idea | Effect on the score |
|---|---|
| **Term frequency**: how often the word appears in the chunk | More occurrences raise the score, with diminishing returns |
| **Inverse document frequency (IDF)**: how rare the word is across all chunks in scope | A word found in few chunks counts a lot; a word found in many counts little |
| **Length normalisation**: how long the chunk is | A match in a short chunk counts more than in a long one |

A rare code is the best case. In alice's scope there are 8 chunks (4 of hers, 4 core). `zx-4471` is in exactly one, so IDF = `ln((8 - 1 + 0.5) / (1 + 0.5))` = **1.6094**, and that chunk scores **1.472** after term and length factors. Every other chunk shares no word with the question and is dropped.

The weakness mirrors dense: BM25 sees only the words that are written. A question with no word in common with a chunk scores 0 against it, however close the meaning is.

**Tokenizer.** The default LangChain tokenizer splits on spaces. That keeps punctuation and case, so `"ZX-4471."` would not match `zx-4471`. This project passes its own `tokenize`, which lower-cases the text and keeps a hyphenated code whole:

```
tokenize("Order QV-9032, firmware ZX-4471.")  ->  ['order', 'qv-9032', 'firmware', 'zx-4471']
"ZX-4471.".lower().split()                    ->  ['zx-4471.']      (default: the dot stays)
```

### Choosing a strategy

| Question type | Example | Use | Why |
|---|---|---|---|
| Exact code, id, rare name | `ZX-4471`, `SM-12 optical window` | **sparse** | The word is the signal. Dense scored `ZX-4471` only 0.345, and returned two unrelated chunks next to it |
| Paraphrase, different words | "How soon after shopping should I claim reimbursement?" | **dense** | No shared word with the expense chunk. Sparse returns `[]`; dense ranks it first at 0.560 |
| Mixed or unknown | any | the caller decides | No routing in Milestone 1. Hybrid is a later phase |

The default is `dense`. Hybrid search (run both and fuse the lists) is out of scope here.

### Scope: which collections a search may touch

A search for user `alice` opens `user_alice` and `core_kb` and nothing else. The user id is validated with the Phase 4 rule (`^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$`), so a value such as `../bob` cannot become a collection name. A collection that does not exist yet is **skipped**, not created: a search never writes to the store. Each hit is tagged `owner_type` (`user` or `core`) and `owner_id` **from the collection that produced it**, not from the stored metadata, so stored data cannot forge its owner.

The optional `where` filter is passed to each collection. It can only narrow the results. A request from alice with `where={"owner_id": "bob"}` returns nothing, because bob's chunks are not in any collection she can open (case F3).

### Score semantics

| Strategy | `score` | Range | Compare across user and core? |
|---|---|---|---|
| dense | `1 - cosine distance` | about 0 to 1 | Yes: the same embedding function wrote both collections |
| sparse | BM25 score | unbounded; can be 0 or **negative** on a one-chunk scope | Yes: **one** index is built over user + core, so IDF is shared |

Scores are rounded to 4 decimals. Ties are broken by `chunk_id`, so the order is the same on every run. **A dense score and a sparse score must not be compared with each other.**

---

## Architecture Scope Overview (HLD)

### 1.1 System view: the API call

![Phase 5 system view](../assets/phase-5-report-system.svg)

Green boxes carry a "Phase 5" pill; grey boxes are earlier phases or callers. The backend and frontend are drawn only to show that **nothing changes there**.

| Step | From | To | What happens |
|---|---|---|---|
| 1 | Caller (curl, test, API client) | AI `POST /ai/retrieve` | Sends `{user_id, query, strategy, k, where}` |
| 2 | Route | `retrieve()` | Pydantic has checked the body; the route passes the fields on |
| 3 | `retrieve()` | `dense_search` or `sparse_search` | Validates, opens the scope, runs one lane |
| 4 | The lane | Chroma `AI/data/chroma` | Dense: `collection.query` on each collection. Sparse: `collection.get` on each collection |
| 5 | Dense lane | Embedding gateway | Embeds the question. Sparse makes no network call |
| 6 | Route | Caller | `{"results": [{"content", "metadata", "score"}]}` |

Phase 6 will skip step 1 and call `retrieve()` directly, in the same process.

### 1.2 AI module view

![Phase 5 AI module view](../assets/phase-5-report-ai-module.svg)

| Module | Role |
|---|---|
| [api/routes_retrieve.py](../../AI/ai_service/api/routes_retrieve.py) | Request and response models, `get_embedding_function`, the route. 422 for a bad body, 400 for a bad filter |
| [retrieval/service.py](../../AI/ai_service/retrieval/service.py) | `retrieve()`: input checks, scope, dispatch table `{"dense": ..., "sparse": ...}`, one log line |
| [retrieval/scope.py](../../AI/ai_service/retrieval/scope.py) | `scope_collections` (the only two collections) and `tag` |
| [retrieval/dense.py](../../AI/ai_service/retrieval/dense.py) | `collection.query`, score `1 - distance` |
| [retrieval/sparse.py](../../AI/ai_service/retrieval/sparse.py) | `tokenize`, `load_documents`, BM25 over one index |
| [retrieval/models.py](../../AI/ai_service/retrieval/models.py) | `RetrievedChunk`, `sort_top_k`, `STRATEGIES` |
| [vectorstore/store.py](../../AI/ai_service/vectorstore/store.py) (Phase 4) | Source of `user_collection_name`, `USER_ID_RE`, `CORE_KB_COLLECTION` |
| [llm/client.py](../../AI/ai_service/llm/client.py) (Phase 1B) | `get_chroma_embedding_function()`; the only secret is `EMBEDDING_API_KEY` |

`retrieve()` takes the Chroma client and the embedding function as optional arguments. Tests pass a temporary store and the fake embedding function. Production leaves them empty and the defaults are built.

**Why not `readable_stores` from Phase 4?** `readable_stores` opens collections with `get_or_create_collection`, so a search for an unknown user would **create** an empty `user_<id>` collection. Retrieval needs `get_collection` and a skip. `scope_collections` reuses the Phase 4 name rule and the `core_kb` constant, so the isolation rule still lives in one definition. A test checks that searching for `carol` leaves no `user_carol` collection behind.

### 1.3 Retrieval strategies

![Phase 5 retrieval strategies](../assets/phase-5-report-strategies.svg)

| | Dense lane | Sparse lane |
|---|---|---|
| Reads Chroma with | `collection.query(query_texts=[q], n_results=min(k, count), where=...)` | `collection.get(where=...)`, all in-scope chunks |
| Embedding call | Yes, one per request (the question) | None |
| Index | Chroma's own HNSW index, stored on disk | `BM25Retriever` built **on every call** |
| Filter `where` | Inside Chroma's search | Before the BM25 index is built, so removed chunks do not change IDF |
| Empty result | Only when the scope is empty or the filter matches nothing | Whenever no chunk shares a word with the question |
| Cost grows with | Number of chunks (approximately log) | Number of chunks in scope (linear, every call) |

---

## The API call

`POST /ai/retrieve` on the AI service (default port `8002`, [config.py](../../AI/ai_service/config.py)). The user id comes in the body. The route does not read the `X-User-Id` header: the AI service trusts the caller to have authenticated the user (see Known Limitations).

### Request

| Field | Type | Default | Rule |
|---|---|---|---|
| `user_id` | string | required | `^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$`; picks `user_<user_id>` |
| `query` | string | required | 1 to 2000 characters |
| `strategy` | `"dense"` or `"sparse"` | `"dense"` | Any other value (such as `"hybrid"`) gives 422 |
| `k` | integer | `4` | 1 to 20 |
| `where` | object | none | Chroma metadata filter, for example `{"content_type": "table"}` |

### Response (200)

```json
{"results": [{"content": "...", "metadata": {"...": "...", "owner_type": "user", "owner_id": "alice", "chunk_id": "a11ce0000001:v1:0"}, "score": 1.472}]}
```

`metadata` is the stored chunk metadata (Phase 4) plus three keys set at read time: `chunk_id`, `owner_type`, `owner_id`. `results` is sorted best first and has at most `k` entries. An empty list is a valid answer.

### Status codes

| Code | When | Checked by |
|---|---|---|
| 200 | Always for a valid body, including an empty result | `test_sparse_returns_contract_shape`, `test_bob_cannot_reach_alices_code` |
| 422 | Bad body: unknown `strategy`, `k` outside 1 to 20, bad `user_id`, empty `query` | `test_invalid_body_is_422` (4 cases) |
| 400 | A filter that Chroma rejects, for example `{"$bogus": 1}` | `test_malformed_where_is_400` |

### Real calls

Run against a real service (`uvicorn`, port 8012) with a store in a temporary folder, filled with the mock corpus and **real** embeddings (`text-embedding-3-small`). From PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8002/ai/retrieve -ContentType 'application/json' `
  -Body '{"user_id":"alice","query":"ZX-4471","strategy":"sparse","k":3}' | ConvertTo-Json -Depth 5
```

| # | user | strategy | query | Result |
|---|---|---|---|---|
| 1 | alice | sparse | `ZX-4471` | 1 hit: `a11ce0000001:v1:0`, user, **1.472** |
| 2 | alice | dense | `ZX-4471` | 3 hits: `a11ce0000001:v1:0` 0.345, `a11ce0000002:v1:0` 0.1945, core `c0de00000002:v1:1` 0.1703 |
| 3 | alice | sparse | `How soon after shopping should I claim reimbursement?` | `{"results": []}` |
| 4 | alice | dense | the same question | 3 hits: core `c0de00000001:v1:1` **0.5596** (expense deadline), core `c0de00000001:v1:0` 0.1672, user `a11ce0000001:v1:1` 0.1612 |
| 5 | bob | sparse | `ZX-4471` (alice's code) | `{"results": []}` |
| 6 | bob | dense | `ZX-4471` | 3 hits, **none of alice's**: bob's `b0b000000001:v1:0` 0.213, core 0.1703, bob's `b0b000000002:v1:0` 0.1322 |
| 7 | alice | dense | `pipette tips`, `where={"content_type":"table"}` | 1 hit: `a11ce0000001:v1:2` 0.4725 |
| 8 | alice | `hybrid` | `x` | HTTP 422: `Input should be 'dense' or 'sparse'` |
| 9 | alice | dense | `x`, `where={"$bogus":1}` | HTTP 400: `invalid where filter: Invalid where clause` |
| 10 | carol (no collection) | sparse | `holiday` | 1 hit from `core_kb` only; the log says `collection_missing` |

Rows 1 to 4 are the strategy contrast in one table: sparse wins on the code, dense wins on the paraphrase, and each is empty or weak on the other's case. Rows 5 and 6 are the isolation contrast: alice's code is invisible to bob under both strategies. Row 6 shows that dense still returns 3 neighbours for bob, all weak (best 0.213).

Row 1 returned this JSON (metadata keys in the order returned):

```json
{"results":[{"content":"Calibration log for the Brightwater spectrometer: firmware build ZX-4471 fixed the drifting baseline on channel seven.","metadata":{"section":"## Calibration","owner_id":"alice","doc_id":"a11ce0000001","version":1,"strategy":"recursive_section","chunk_index":0,"language":"","page":0,"file_type":"md","source":"lab-notes.md","content_type":"text","owner_type":"user","chunk_id":"a11ce0000001:v1:0"},"score":1.472}]}
```

### In-process call (Phase 6)

```python
from ai_service.retrieval import retrieve
chunks = retrieve("alice", "ZX-4471", "sparse", 3)        # list[RetrievedChunk]; raises ValueError on bad input
```

`retrieve()` raises `ValueError` for an unknown strategy, `k` outside 1 to 20, an empty query, an invalid user id, and a filter that Chroma rejects. The route's pydantic model catches the first four earlier and answers 422, except a query made only of spaces: that passes pydantic, reaches `retrieve()` and gives 400 (`query must not be empty`, checked). The filter error is also 400.

---

## Logging

One event per call, logger `ai.retrieval`. Real lines from the run above:

```
event=retrieve.done strategy=dense user=alice k=3 results=3 user_hits=1 core_hits=2 top=c0de00000001:v1:1 top_score=0.560
event=retrieve.done strategy=sparse user=alice k=3 results=0 user_hits=0 core_hits=0 top=- top_score=-
event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 top=a11ce0000001:v1:0 top_score=1.472
event=retrieve.collection_missing collection=user_carol user=carol
```

| Event | Emitted by | Meaning |
|---|---|---|
| `retrieve.done` | `retrieve()` | Strategy, user, `k`, number of results, split by owner, best chunk id and score |
| `retrieve.collection_missing` | `scope_collections` | A collection in scope does not exist and was skipped |

The query text is **never logged** (it can be private). The line holds ids and counts only. A test checks that the query does not appear in the log.

---

## Subphases and Implementation Status

| Subphase | Tasks | What | Report | Status |
|---|---|---|---|---|
| 5.1 Foundations | TASK-M1-P5-01, 02 | Corpus loader and fixtures; `RetrievedChunk`, `sort_top_k`, `scope_collections`, `tag` | this report | Done, 13 tests pass |
| 5.2 Strategies | TASK-M1-P5-03, 04 | `dense_search`, `sparse_search` | [Phase5_2_Strategies_report.md](Phase5_2_Strategies_report.md) | Done, 20 tests pass |
| 5.3 Service and API | TASK-M1-P5-05, 06, 07 | `retrieve()` and the log; `POST /ai/retrieve`; live test | [Phase5_3_Service_API_report.md](Phase5_3_Service_API_report.md) | Done, 25 offline tests pass; 3 live tests pass |
| 5.4 Docs | TASK-M1-P5-08 | Plan, diagram, mock corpus | not described | Done earlier (assets existed before the code) |

---

## Objectives Achieved

- Two retrieval strategies behind one function and one route, selected by a field
- A search can only read the user's own collection and `core_kb`; the isolation matrix passes for both strategies and both users
- Rare codes are found by sparse; a paraphrase with no shared word is found by dense (live) and missed by sparse (offline and live)
- Every hit says whether it came from the user or from the core knowledge base
- A search never creates a collection and never logs the question
- All offline tests run without a network. The live test passed with the real embedding gateway

## Key Architectural Principles

- **The collections opened are the isolation boundary.** Filters only narrow; they cannot widen
- **Owner tags come from the collection, not from stored data**
- **One merged index for sparse.** User and core chunks share one BM25 index, so IDF and scores are comparable
- **Filter first for sparse.** `where` runs in `collection.get` before the index is built
- **Ranks, not numbers, for dense tests.** The offline fake embedding is a word-hash, so dense tests assert the order, never exact scores. Exact BM25 scores are asserted because BM25 is plain arithmetic
- **Everything injectable.** Chroma client and embedding function are arguments; tests need no network
- **Reuse over rewrite.** The user-id rule and the `core_kb` name come from Phase 4 `store.py`; the Chroma client dependency comes from `api/deps.py`

---

## Known Limitations

Each point was checked against the code.

- **No authentication on `/ai/retrieve`.** The route takes `user_id` from the body and trusts it. Anyone who can reach port 8002 can ask for any user's chunks. Isolation holds *between collections*, not against a caller who lies about the user id. The backend must authenticate and fill `user_id` itself (Phase 6), and port 8002 must stay internal
- **Dense always returns `k` hits.** There is no score threshold. Row 6 above returns three chunks for a query that matches nothing. Phase 6 has to decide what a weak hit is worth
- **Sparse rebuilds the BM25 index on every call.** It reads every in-scope chunk with `collection.get` (no limit) and tokenizes them each time. Fine for hundreds of chunks; slow for tens of thousands. Not measured in this phase
- **BM25 scores can be zero or negative on a tiny scope.** With 2 chunks, a word in one of them has IDF 0; with 1 chunk the IDF is negative. The overlap rule keeps a real match anyway (the test `where content_type=table` returns a hit with score **-0.5493**). A caller must not treat a negative sparse score as "no match"
- **Sparse is exact-word only.** No stemming and no stop-word removal: "claims" does not match "claim", and a question made of common words such as "the" and "of" can match unrelated chunks
- **A missing collection is silent.** A typo in the user id returns the core chunks only (case carol), with no error. The log line `collection_missing` is the only trace
- **The embedding function must match the stored vectors.** `retrieve()` builds the real function from the env file. If `EMBEDDING_MODEL` changed after the chunks were embedded, dense scores are meaningless (see Phase 4). Nothing detects this
- **Only the newest version is searchable.** Phase 4 replaces old chunks on a new version, so earlier versions cannot be retrieved
- **`where` is not whitelisted.** Any Chroma filter on any metadata key is accepted. A caller can filter by `owner_id`, but only inside the two collections already in scope
- **The route is synchronous.** FastAPI runs it in a thread; a dense call waits for the embedding gateway
- **Two intermittent test failures, cause unknown.** The baseline full run, before any Phase 5 code, failed once in `test_p4_13_isolation.py::test_alice_never_sees_bob` (the known Phase 4 flake). The first run of `test_retrieval_service.py` and `test_api_retrieve.py` after the route was added failed twice (the output was not captured, so the tests are unknown). Afterwards 4 full-suite runs and 6 repeated runs of the two retrieval files were all green. Not reproduced, not fixed
- **The default Chroma folder was not used.** The real-service check used a temporary store. `AI/data/chroma` still does not exist on this machine

---

## Test Coverage Summary

Run on 2026-12-27, from `AI-Harness\AI`.

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p5_corpus.py tests\test-scripts\test_retrieval_scope.py tests\test-scripts\test_retrieval_dense.py tests\test-scripts\test_retrieval_sparse.py tests\test-scripts\test_retrieval_service.py tests\test-scripts\test_api_retrieve.py -q
..\.venv\Scripts\python -m pytest -m live tests\test-scripts\test_retrieval_live.py -v -s
..\.venv\Scripts\python -m pytest -q
```

Real results: the Phase 5 offline files `58 passed`; live `3 passed in 7.12s` (not skipped: the `.env` has `LLM_BASE_URL` and `EMBEDDING_API_KEY`); the whole AI suite `275 passed, 11 deselected` (217 before Phase 5 + 58).

| Subphase | Test files | Tests | Result |
|---|---|---|---|
| 5.1 | `test_p5_corpus`, `test_retrieval_scope` | 3 + 10 = 13 | all pass |
| 5.2 | `test_retrieval_dense`, `test_retrieval_sparse` | 10 + 10 = 20 | all pass |
| 5.3 | `test_retrieval_service`, `test_api_retrieve` | 16 + 9 = 25 | all pass |
| **Offline total** | | **58** | matches |
| 5.3 live | `test_retrieval_live` | 3 | pass (real gateway) |

The plan expected 14 service tests and 8 API tests. The code has 16 and 9: two added tests for the malformed-filter conversion (dense and sparse), and one for the default strategy.

---

## Phase 5 "done when" status

From section 8 of [phase-5-retrieval-dense-sparse.md](../planning/AI_lvl2/milestone_1/phase-5-retrieval-dense-sparse.md).

- [x] `ai_service/retrieval/` has `models.py`, `scope.py`, `dense.py`, `sparse.py`, `service.py`; `retrieve` imports from `ai_service.retrieval`
- [x] Offline tests pass (58); `-s` prints every ranked list
- [x] Isolation matrix passes for both strategies: alice never receives a `b0b…` chunk, bob never an `a11ce…` chunk, both receive the core holiday chunk
- [x] S1 and S4 (rare codes) found by sparse; P1 returns `[]` from sparse
- [x] `event=retrieve.done` appears once per call
- [x] `POST /ai/retrieve` returns `{"results": [...]}`; bad body 422, bad filter 400
- [x] Live test passes with the real gateway
- [x] Whole AI suite green (275 passed)
- [x] Commits carry `[TASK-M1-P5-nn]`: 7 code commits (P5-08 existed before)

**Differences from the plan** (the plan text still shows the old names):
- The package is `ai_service`, not `ai`. Paths in the plan such as `AI/ai/retrieval/` are `AI/ai_service/retrieval/` in the code
- The user-id rule is the Phase 4 one, not `^[a-z0-9_-]{3,40}$`
- The default client is `vectorstore.client.connect()`, and the route reuses `api/deps.get_chroma_client`, instead of building `chromadb.PersistentClient` in two places
- `retrieve()` converts Chroma's `InvalidArgumentError` into `ValueError`, because Chroma does not raise `ValueError` for a bad filter

---

## Outputs for Later Phases

**Phase 6 (answers)** can use:
- `retrieve(user_id, query, strategy, k)` in process, returning `RetrievedChunk` objects with `content`, `metadata` (`source`, `section`, `page`, `chunk_id`, `owner_type`) and `score`, for the prompt and the citations
- `owner_type` to tell the user which answers came from their files and which from the core knowledge base
- The mock corpus `tests/test-assets/p5-retrieval` and `p5_corpus.py` for its own tests
- The log line `retrieve.done` for debugging

**Later milestones**: hybrid (run both lanes, fuse by rank), a cached BM25 index per user, a score threshold, question-type routing.

## Commits

From `git log --oneline --grep "TASK-M1-P5"`.

**5.1**
- `3c26111` P5-01 add corpus loader and chroma fixtures
- `806a201` P5-02 add result model and user+core scope

**5.2**
- `33e4a8e` P5-03 add dense search over user and core
- `b43f0e0` P5-04 add sparse BM25 search over user+core

**5.3**
- `bcc3df1` P5-05 add retrieve dispatcher and log event
- `f162c63` P5-06 add POST /ai/retrieve endpoint
- `d02e5e6` P5-07 add live dense vs sparse test

**Reports**
- Plan, diagrams, the three reports, and the completion mark: see `git log --grep "M1-P5-REPORT"`

## Status

Phase 5 is implemented and tested. 58 offline tests, 3 live tests and the whole AI suite (275) pass. A real service call with real embeddings confirmed the contract and the isolation. Open items: no authentication on the route, no threshold for weak dense hits, BM25 index rebuilt per call, and two intermittent test failures that were not reproduced.
