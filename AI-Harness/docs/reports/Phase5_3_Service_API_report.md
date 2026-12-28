# Phase 5.3 — Retrieve Service, API Route and Live Test (Implementation Report)

## Introduction

This report covers the top of Phase 5: the single function that Phase 6 will call, the HTTP route that exposes it, and an opt-in test that compares the two strategies with real embeddings. It sits on the scope from 5.1 and the two lanes from [5.2](Phase5_2_Strategies_report.md).

**Tasks Covered:**
- **TASK-M1-P5-05** — `retrieve()`: validate, open the scope, dispatch to a lane, log one event ([service.py](../../AI/ai_service/retrieval/service.py))
- **TASK-M1-P5-06** — `POST /ai/retrieve` ([routes_retrieve.py](../../AI/ai_service/api/routes_retrieve.py), one line in [app.py](../../AI/ai_service/api/app.py))
- **TASK-M1-P5-07** — live test with real embeddings: dense finds a paraphrase, sparse does not ([test_retrieval_live.py](../../AI/tests/test-scripts/test_retrieval_live.py))

**Key Implementation Details:**
- `retrieve(user_id, query, strategy, k, *, where, client, embedding_function)` raises `ValueError` for any bad input, so every caller handles errors the same way
- The strategy is picked from a dispatch table `{"dense": dense_search, "sparse": sparse_search}`, not an `if` chain
- One log line `event=retrieve.done` per call; the question text is never logged
- The route validates the body with pydantic (422) and turns `ValueError` into 400
- The Chroma client and the embedding function reach the route through FastAPI dependencies, so tests replace them
- No backend change

## High-Level Architecture

The full design (the strategies, the API call table, the HLD diagrams) is in [Phase5_Overall_report.md](Phase5_Overall_report.md). This report only details the service, the route and the live test.

![Phase 5 system view](../assets/phase-5-report-system.svg)

**Call path of one request:**

| Step | Code | What happens |
|---|---|---|
| 1 | `RetrieveRequest` (pydantic) | Checks `user_id` pattern, `query` length, `strategy` literal, `k` range |
| 2 | `retrieve_route` | Receives the Chroma client and the embedding function through `Depends` |
| 3 | `retrieve()` | Checks strategy, `k` and a non-blank query; builds a default client or embedding function if none was passed |
| 4 | `scope_collections` | Returns `user_<id>` and `core_kb` (a missing one is skipped and logged) |
| 5 | `SEARCH[strategy]` | Runs `dense_search` or `sparse_search` |
| 6 | `retrieve()` | Logs `retrieve.done`, returns `list[RetrievedChunk]` |
| 7 | `retrieve_route` | Wraps each chunk with `to_dict()` into `{"results": [...]}` |

**Where each error is caught:**

| Problem | Caught by | Result |
|---|---|---|
| Unknown `strategy`, `k` outside 1 to 20, bad `user_id`, empty `query` | pydantic in the route | 422 |
| A `query` of only spaces | `retrieve()` (`ValueError`) | 400 |
| `where={"$bogus": 1}` | Chroma `InvalidArgumentError`, converted to `ValueError` in `retrieve()` | 400 |
| Same inputs, called in process | `retrieve()` | `ValueError` |

The conversion is in `retrieve()`, not in the route, so Phase 6 gets the same `ValueError` contract as the HTTP caller.

## Expected Output

All results below are real runs (`-s -v`, warnings trimmed), except the live and the real-service blocks, which used the real embedding gateway.

**test_retrieval_service.py** — 16 passed

```
event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 top=a11ce0000001:v1:0 top_score=1.472

[CORE] user=alice strategy=dense query='paid vacation days'
    1.   0.560  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.193  user  a11ce0000001:v1:2    | item | quantity | | pipette tips | 400 | | nitrile glo
    3.   0.118  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
[CORE] user=alice strategy=sparse query='paid vacation days'
    1.   4.359  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.874  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
[CORE] user=bob strategy=sparse query='paid vacation days'
    1.   3.182  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.770  user  b0b000000002:v1:0    Private note: my vacation cabin near Bergen is booked fr
    3.   0.722  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
```

(The dense line for bob is also printed and omitted here.) The `[CORE]` blocks show the same core holiday chunk coming first for alice and for bob, under both strategies. The sparse list for alice stops at 2 hits, because only 2 chunks of her scope contain a word of the question; bob's list has 3 because his private note mentions `vacation`.

**test_api_retrieve.py** — 9 passed. First printed response:

```
{'results': [{'content': 'Calibration log for the Brightwater spectrometer: firmware build ZX-4471 fixed the drifting baseline on channel seven.', 'metadata': {'section': '## Calibration', 'owner_id': 'alice', 'doc_id': 'a11ce0000001', 'version': 1, 'strategy': 'recursive_section', 'chunk_index': 0, 'language': '', 'page': 0, 'file_type': 'md', 'source': 'lab-notes.md', 'content_type': 'text', 'owner_type': 'user', 'chunk_id': 'a11ce0000001:v1:0'}, 'score': 1.472}]}
```

**test_retrieval_live.py** — 3 passed in 7.12 s, with real embeddings (`text-embedding-3-small` through the gateway in `.env`; only the embeddings endpoint is called, never the chat model):

```
[P2] user=alice strategy=dense query='How soon after shopping should I claim reimbursement?'
    1.   0.560  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
    2.   0.167  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    3.   0.161  user  a11ce0000001:v1:1    The spectrometer lamp must warm up for twenty minutes be
[P1] user=alice strategy=sparse query='How soon after shopping should I claim reimbursement?'
    (no results)
[S1] user=alice strategy=sparse query='ZX-4471'
    1.   1.472  user  a11ce0000001:v1:0    Calibration log for the Brightwater spectrometer: firmwa
[S1-dense] user=alice strategy=dense query='ZX-4471'
    1.   0.345  user  a11ce0000001:v1:0    Calibration log for the Brightwater spectrometer: firmwa
    2.   0.195  user  a11ce0000002:v1:0    Packing list for the Lisbon conference: laptop charger, 
    3.   0.170  core  c0de00000002:v1:1    Maintenance standard SM-12: clean the spectrometer optic
```

The question in P1 and P2 has **no word in common** with the expense chunk. Dense ranks it first with a clear margin (0.560 against 0.167); sparse returns nothing. For the code `ZX-4471` the order of strength is reversed: sparse gives 1.472 and a single hit, dense gives 0.345 and two unrelated neighbours. The `S1-dense` list is printed only and is not asserted.

**The route against a running service** (`uvicorn`, a temporary store filled with the mock corpus and real embeddings). The 10 calls and their results are in the table "Real calls" of the [overall report](Phase5_Overall_report.md#real-calls). Server log lines for the first calls:

```
event=retrieve.done strategy=dense user=alice k=3 results=3 user_hits=1 core_hits=2 top=c0de00000001:v1:1 top_score=0.560
event=retrieve.done strategy=sparse user=alice k=3 results=0 user_hits=0 core_hits=0 top=- top_score=-
event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 top=a11ce0000001:v1:0 top_score=1.472
event=retrieve.collection_missing collection=user_carol user=carol
```

The 422 and 400 bodies from the same run:

```
HTTP 422  {"detail":[{"type":"literal_error","loc":["body","strategy"],"msg":"Input should be 'dense' or 'sparse'","input":"hybrid","ctx":{"expected":"'dense' or 'sparse'"}}]}
HTTP 400  {"detail":"invalid where filter: Invalid where clause"}
```

## Limitations

These are verified against the code and the tests.

- **No authentication on the route.** `user_id` comes from the body and is trusted. The route does not read `X-User-Id`. It is an internal route: the backend must set `user_id` from the authenticated user (Phase 6), and port 8002 must not be exposed
- **Query text is limited to 2000 characters** by the request model, and `k` to 20. `retrieve()` enforces `k <= 20` on its own too (`MAX_K`)
- **The route is synchronous.** A dense request waits for the embedding gateway. The route adds no timeout or retry; the OpenAI client from Phase 1B has its own 30 s timeout. A gateway failure (wrong key, network) is not caught and becomes a 500
- **A sparse request needs the embedding key too.** The route builds the embedding function before `retrieve()` runs, and `get_chroma_embedding_function()` raises `LLMNotConfiguredError` when `EMBEDDING_API_KEY` is empty. Checked: a `sparse` request with an empty key returns **500**, although the sparse lane never embeds anything. The function is only needed to open the collection handle
- **A missing collection is silent for the caller.** The response is `200`; only the log shows `collection_missing`
- **Bad `where` is `400`, but only for filters Chroma rejects.** A well-formed filter on a key that does not exist simply matches nothing
- **The live test depends on a gateway.** It skips itself when `LLM_BASE_URL` or `EMBEDDING_API_KEY` is empty. The dense assertion (`P2` first) is robust here (0.560 against 0.167) but depends on the model
- **The BM25 index is rebuilt per request**, so latency grows with the number of chunks in scope (see 5.2). Not measured
- **Intermittent test failures.** The first run of this report's two files after the route was added failed twice (output not captured); six later runs of the same two files and four full-suite runs passed. See the overall report

## Detailed Design

### 1. Test — commands and expected results

Run from `AI-Harness/AI` in PowerShell:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_retrieval_service.py -v -s
..\.venv\Scripts\python -m pytest tests\test-scripts\test_api_retrieve.py -v -s
..\.venv\Scripts\python -m pytest -m live tests\test-scripts\test_retrieval_live.py -v -s
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

The live tests are skipped when `LLM_BASE_URL` or `EMBEDDING_API_KEY` is empty. A normal `pytest` run, with no `-m`, reports the live tests as deselected (`addopts = -m "not live"` in [pytest.ini](../../AI/pytest.ini)).

**Test setup:**
- Service and live tests call `retrieve(..., client=p5_client, embedding_function=p5_ef)`. The fixtures are the ones described in 5.2
- API tests use FastAPI's `TestClient` on `create_app()`, with `app.dependency_overrides[get_chroma_client]` and `[get_embedding_function]` replaced by the fixtures, so no network is used and the real `AI/data/chroma` is never opened
- The live fixture seeds a temporary Chroma with the **real** embedding function (11 chunks, one embeddings call per collection) and skips itself when the gateway is not configured

**What each service test proves** (16):

| Test | Proves |
|---|---|
| `test_retrieve_logs_done_event` | The exact log line appears, and the question text does not |
| `test_retrieve_rejects_bad_input` (5 cases) | Unknown strategy `hybrid`, `k=0`, `k=21`, a blank query and the user id `Bob!` all raise `ValueError` |
| `test_isolation_user_never_sees_other_users_chunks` (4 cases: dense or sparse, alice or bob) | For 7 probe questions, every hit has owner alice or core (or bob or core), and no chunk id starts with the other user's document prefix |
| `test_core_chunk_is_visible_to_every_user` (4 cases) | `paid vacation days` returns the core holiday chunk first, tagged `core`, for both users and both strategies |
| `test_malformed_where_becomes_value_error` (2 cases) | `where={"$bogus": 1}` raises `ValueError("invalid where filter...")` for dense and for sparse |

**The isolation matrix.** The seven probes include the other user's rare code, private words and place names (`QV-9032`, `vacation cabin Bergen`, `Tromso purchase order`, ...). They are run as alice and as bob, for dense and for sparse, with `k=5`. For every result the test checks `owner_id` is the user or `""`, `owner_type` is `user` or `core`, and the chunk id does not start with the other user's prefix (`b0b` for alice, `a11ce` for bob). The matrix passes in all four combinations.

**What each API test proves** (9):

| Test | Proves |
|---|---|
| `test_sparse_returns_contract_shape` | 200; one hit; keys are exactly `content`, `metadata`, `score`; chunk id and `owner_type=user` are right |
| `test_dense_with_where_filter` | `where` reaches Chroma: only the table chunk is returned |
| `test_strategy_defaults_to_dense` | A body with no `strategy` and no `k` returns 4 hits (the defaults `dense` and `k=4`) |
| `test_bob_cannot_reach_alices_code` | Bob asking for alice's code gets `{"results": []}` |
| `test_invalid_body_is_422` (4 cases) | `hybrid`, `k=0`, `user_id="Bob!"`, empty query |
| `test_malformed_where_is_400` | `{"$bogus": 1}` gives 400 |

**What each live test proves** (3):

| Test | Proves |
|---|---|
| `test_dense_finds_paraphrase_without_shared_words` | Case P2: the expense chunk is first with real embeddings |
| `test_sparse_misses_the_same_paraphrase` | Case P1: sparse returns `[]` for the same question |
| `test_sparse_finds_rare_code_dense_is_informational` | Case S1: sparse returns the code chunk first. The dense list for the same query is printed, not asserted |

### 2. Implementation steps

#### P5-05 — `retrieve()` and the log event

`retrieve()` is the only function Phase 6 needs. It checks the strategy against `STRATEGIES`, `k` against `1..MAX_K` (20) and the query for blank text. If the caller passes no Chroma client it calls `connect()` from Phase 4 (a `PersistentClient` on `CHROMA_PATH`); if it passes no embedding function it calls `get_chroma_embedding_function()` from Phase 1B. Both imports are inside the function, so importing `ai_service.retrieval` loads neither the key nor the client.

Key lines in [service.py](../../AI/ai_service/retrieval/service.py):

```python
scoped = scope_collections(client, user_id, embedding_function)
results = SEARCH[strategy](scoped, query, k, where)
```

The call to the lane is wrapped in `try/except InvalidArgumentError`: a filter that Chroma rejects becomes `ValueError("invalid where filter: ...")`. Chroma does not raise `ValueError` for this, and without the conversion a bad filter would be a 500 from the route and an unexpected exception type for Phase 6.

After the search the function counts hits by `owner_type` and logs one line:

```
event=retrieve.done strategy=<s> user=<id> k=<k> results=<n> user_hits=<n> core_hits=<n> top=<chunk_id|-> top_score=<x|->
```

The question text is not part of the line (it can be private); ids and counts are. [`__init__.py`](../../AI/ai_service/retrieval/__init__.py) exports `retrieve`, `RetrievedChunk` and `STRATEGIES`. Proved by the 16 service tests.

#### P5-06 — `POST /ai/retrieve`

The route file defines `RetrieveRequest`, `RetrieveResult` and `RetrieveResponse`, a dependency `get_embedding_function`, and the route. The Chroma client dependency is **reused** from [deps.py](../../AI/ai_service/api/deps.py) (`get_chroma_client`, cached, built by `connect()`), so the Phase 4 routes and this route share one client. `app.py` gets one import and one `include_router(retrieve_router)`.

Key lines in [routes_retrieve.py](../../AI/ai_service/api/routes_retrieve.py):

```python
user_id: str = Field(pattern=USER_ID_RE.pattern)      # the Phase 4 rule, not a second copy
chunks = retrieve(req.user_id, req.query, req.strategy, req.k, where=req.where, client=client, embedding_function=ef)
```

`k` is bounded by `MAX_K` imported from `service.py`, so the limit lives in one place. `ValueError` becomes `HTTPException(400)`. Proved by the 9 API tests.

#### P5-07 — Live test

`test_retrieval_live.py` is marked `live` (excluded by default). A module fixture reads the settings; if `LLM_BASE_URL` or `EMBEDDING_API_KEY` is empty it skips. Otherwise it builds the real embedding function, seeds a temporary Chroma with the mock corpus (one embeddings request per collection, 11 chunks in all) and returns `(client, ef)`. The helper `run(case, live)` calls `retrieve()` with the case from `queries.json` and prints the ranked list, so the output of the live run is the table shown in Expected Output. Proved by the 3 live tests.

## Code Breakdown

| Function / class | Purpose |
|---|---|
| `retrieve(user_id, query, strategy, k, *, where, client, embedding_function)` | Validate, build defaults, open scope, dispatch, convert filter errors, log |
| `SEARCH`, `MAX_K` | Dispatch table of the two lanes; the upper limit of `k` (20) |
| `RetrieveRequest` | Body model: `user_id` pattern, `query` 1 to 2000, `strategy` literal, `k` 1 to 20, `where` |
| `RetrieveResult`, `RetrieveResponse` | Response models: `{"results": [{content, metadata, score}]}` |
| `get_embedding_function()` | Dependency: builds the real embedding function (lazy import); overridden in tests |
| `retrieve_route(req, client, ef)` | Calls `retrieve()`, maps `ValueError` to 400 |
| `run(case, live)` (live test) | Runs one query case with real embeddings and prints the list |

## Test Coverage

| Test file | Tests | Result |
|---|---|---|
| `test_retrieval_service.py` | 1 + 5 + 4 + 4 + 2 = 16 | 16 passed |
| `test_api_retrieve.py` | 1 + 1 + 1 + 1 + 4 + 1 = 9 | 9 passed |
| `test_retrieval_live.py` | 3 | 3 passed (real gateway) |
| **Offline total** | **25** | **25 passed** |

Offline tests use the fake embedding function and a temporary Chroma. The plan listed 14 service tests and 8 API tests; two tests for the filter conversion and one for the default strategy were added.

## Integration with Other Phases

- **Phase 5.1 and 5.2:** `retrieve()` calls `scope_collections` and the two lane functions
- **Phase 4 (vector store):** the default client is `connect()`; the route reuses `get_chroma_client`; the user-id rule and the collection names come from `store.py`
- **Phase 1B (LLM client):** `get_chroma_embedding_function()` provides the real embedding function. It needs `EMBEDDING_API_KEY` and `LLM_BASE_URL`
- **Phase 0:** logger name `ai.retrieval`, the `live` marker in `pytest.ini`, the app factory `create_app()`
- **Phase 6 (answers):** calls `retrieve()` in the same process and uses `content`, `metadata` and `score` for the prompt and the citations. The backend will pass the authenticated user id
- **Backend:** no change. No backend route or `ai_client` method calls `/ai/retrieve`

## Commits

| Hash | Subject |
|---|---|
| `bcc3df1` | feat(retrieval): add retrieve dispatcher and log event [TASK-M1-P5-05] |
| `f162c63` | feat(api): add POST /ai/retrieve endpoint [TASK-M1-P5-06] |
| `d02e5e6` | test(retrieval): add live dense vs sparse test [TASK-M1-P5-07] |

## Objectives Achieved

- One function, `retrieve()`, serves both strategies and gives one error contract (`ValueError`) and one log line
- The route returns the contract `{"results": [{content, metadata, score}]}` with 422 and 400 for bad input
- The isolation matrix passes for both strategies and both users
- A real service call with real embeddings returned the expected hits, and the log shows one event per call
- The live test shows the strategy difference with real embeddings

## Summary

Phase 5.3 adds the entry points. `retrieve()` validates input, opens only the user's collection and `core_kb`, runs the chosen lane, converts a bad filter into `ValueError`, and logs one line without the question text. `POST /ai/retrieve` wraps it with pydantic validation (422) and a 400 for filter errors, and reuses the Phase 4 Chroma client dependency. 25 offline tests and 3 live tests pass, and a run against a real service with real embeddings matched them. The known weak points are: no authentication on the route, a missing embedding key breaks even sparse requests (500), and the BM25 index is rebuilt per call.
