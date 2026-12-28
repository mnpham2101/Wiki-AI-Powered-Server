# Phase 4.3 — Embedding Service, Backend Client and Configurable Chunk Size (Implementation Report)

## Introduction

This report covers the part of Phase 4 that turns an uploaded file into vectors in Chroma. It connects the backend, the AI service and the stores built in [4.1](Phase4_1_Chroma_Steps_report.md) and [4.2](Phase4_2_Stores_report.md).

**Tasks Covered:**
- **4.3a BackendClient** — TASK-M1-P4-14: `BackendClient.get_file_content` (`ai_service/backend_client.py`)
- **4.3b EmbeddingService and AI routes** — TASK-M1-P4-15 (`EmbeddingService`), TASK-M1-P4-16 (routes under `/ai`), TASK-M1-P4-20 (live test with the real gateway)
- **4.3c Backend side** — TASK-M1-P4-17 (`AIClient.embed_document`), TASK-M1-P4-18 (`POST /api/files/{doc_id}/approve-embedding`)
- **4.3e Configurable chunk size** — TASK-M1-P4-21 (service), TASK-M1-P4-22 (route), TASK-M1-P4-23 (tests on the stored chunks)

**Out of scope:**
- 4.3d, the in-process log-sequence integration test, is not explained here (see "Integration with Other Phases").
- Querying and search (Phase 5), the Core KB curator flow (Phase 6), and the chat answer path.
- The chunking strategies and parsers themselves (Phase 2 and 3). This phase only calls them.

## High-Level Architecture

The overall design, the Chroma concepts and the collection assignment are in [Phase4_Overall_report.md](Phase4_Overall_report.md). The diagram below shows the modules and classes this phase created or extended, the functions in each, and how they connect to code from other phases. Green boxes belong to the AI service, orange boxes to the backend.

![Phase 4.3 embedding path](../assets/phase-4-report-service.svg)

Two diagrams from the overall report show where 4.3 sits:

![Phase 4 system view](../assets/phase-4-system-sequence-embedding-doc.svg)

![Phase 4 AI module view](../assets/phase-4-report-ai-module.svg)

The approve-embedding call chain (one request from the user):

| Step | From | To | What happens |
|---|---|---|---|
| 1 | Frontend | Backend `POST /api/files/{doc_id}/approve-embedding` | The owner approves a file. Header `X-User-Id` identifies the user |
| 2 | Backend route | `get_owned` | Returns the document, or 404 if it is missing or belongs to another user |
| 3 | Backend route | `AIClient.embed_document` | Posts `owner_type=user`, `owner_id`, `doc_id`, `version`, `filename` to the AI service |
| 4 | AI route | `EmbeddingService.embed_document` | `POST /ai/documents/embed` |
| 5 | `EmbeddingService` | `BackendClient.get_file_content` | `GET /api/files/{doc_id}/content` on the backend, with the owner's `X-User-Id` |
| 6 | `EmbeddingService` | parser, then chunker | Bytes go to a temp file, are parsed, then cut into chunks |
| 7 | `EmbeddingService` | `store.replace_document` | Old version of this document is deleted, new chunks are added |
| 8 | `EmbeddingService` | `verify` | Reads the document back and logs ids and versions |
| 9 | AI route | Backend `AIClient` | Returns `{collection, doc_id, version, chunk_count}` |
| 10 | Backend route | `repo.set_status` | Status `uploaded` becomes `embedded` (or `failed` on error). Returns `{doc_id, version, status, chunk_count}` |

The chunk strategy is chosen from the file type (`STRATEGY_BY_FILE_TYPE` in `service.py`):

| File type | Strategy | Default size / overlap |
|---|---|---|
| `md`, `html`, `web` | `recursive_section` | 1000 / 0 |
| `pdf`, `svg` | `recursive_paragraph` | 1000 / 200 |
| anything else | `recursive_section` (`DEFAULT_STRATEGY`) | 1000 / 0 |

Error codes of the embedding path:

| Code | Where | Cause |
|---|---|---|
| 404 | Backend approve-embedding | The document does not exist or the caller is not the owner. The AI service is not called |
| 502 | Backend approve-embedding | Any AI service error. The status is set to `failed` and the body is `embedding failed` |
| 502 | AI `POST /ai/documents/embed` | `BackendError`: the file could not be fetched from the backend |
| 422 | AI `POST /ai/documents/embed` | Empty document (`EmptyDocumentError`), invalid `owner_id`, unknown `owner_type`, invalid chunk parameters, or a splitter `ValueError` |
| 503 | Backend `AIClient` | The AI service is unreachable (raised as `AIServiceError(503)`, so the route returns 502 to the user) |

## Expected Output

All results below come from real runs on 2026-12-27. The offline tests use a fake embedding function, so the vectors are not real but the chunking, ids and metadata are.

### A. Embed response (`test_p4_16`)

```
embed: 200 {'collection': 'user_alice', 'doc_id': 'D1', 'version': 1, 'chunk_count': 1}
collections: [{'name': 'user_alice', 'count': 1}]
```

Version 2 of the same document replaces version 1 (`test_p4_15`):

```
UC-1: {'collection': 'user_alice', 'doc_id': 'D1', 'version': 1, 'chunk_count': 1} | versions: {1}
UC-2: {'collection': 'user_alice', 'doc_id': 'D1', 'version': 2, 'chunk_count': 1} | ids: ['D1:v2:0']
```

The backend route returns (`test_approve_embedding`, the test document produced 2 chunks):

```
{"doc_id": "<doc_id>", "version": 1, "status": "embedded", "chunk_count": 2}
```

### B. Chunk counts

`default` means the strategy's own size and overlap. The numbers match the "Chunk counts" table in [phase-4-chroma-vector-store.md](../planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md) and were re-checked by running `test_p4_21`, `test_p4_22` and `test_p4_23`.

| File | Strategy | default | `chunk_size=200`, overlap 0 | `chunk_size=100`, overlap 0 |
|---|---|---|---|---|
| `greenhouse-policy-v1.md` | `recursive_section` | **1** (521 chars) | **4** (longest 140) | **11** (longest 76) |
| `greenhouse-policy-v2.md` | `recursive_section` | **1** (534 chars) | **4** (longest 145) | **10** (longest 95) |
| `quarterly-safety-report.pdf` (3 pages) | `recursive_paragraph` | **3** (one per page) | not tested | **6** (longest 84) |

Short documents stay one chunk with the defaults. The multi-chunk behaviour is only reached by passing `chunk_size`.

### C. What the stored chunks look like (`test_p4_23`, `chunk_size=100` on the markdown file)

```
D1:v1:0 len=48 section='# Lumen Greenhouse Irrigation Policy (version 1)'
D1:v1:2 len=20 section='## Watering schedule'
D1:v1:3 len=63 section='## Watering schedule'
D1:v1:5 len=10 section='## Sensors'
D1:v1:10 len=58 section='## Responsible people'
```

Ids run `0..n-1` without gaps. Each chunk keeps the heading of its section. For the PDF, `page` is kept and the ids are still contiguous across pages.

### D. Live embedding with the real gateway (`test_p4_20`)

The test passed on 2026-12-27 and again when this report was written (`1 passed`). It prints the top hit for the question about the watering time:

```
v1 top: 0.500 | D1:v1:0 | dims=1536
... The Lumen Greenhouse waters the tomato beds every day at 06:30. ...
v2 top: 0.510 | D1:v2:0
... The Lumen Greenhouse waters the tomato beds every day at 05:15. ...
1 passed
```

Before the replace the answer is 06:30. After the replace it is 05:15. The model `text-embedding-3-small` gives 1536 dimensions.

## Limitations

Each point was checked against the code.

- **Synchronous embedding.** The backend route waits for the AI service. `AIClient` has `timeout=60.0`. A big file or a slow gateway can hit that limit, and the user sees status `failed`.
- **Chunk parameters are not passed by the backend.** `AIClient.embed_document` builds the payload with only `owner_type`, `owner_id`, `doc_id`, `version`, `filename`. The backend route always embeds with the strategy defaults. Only a direct call to the AI route can set `chunk_size` and `chunk_overlap`.
- **No live URL support.** The embedding path only fetches stored files from `/api/files/{doc_id}/content`. The strategy table has `web`, but there is no code that fetches a URL.
- **Core KB is not reachable from the backend yet.** `store_for("core", ...)` and the AI route accept `owner_type=core`, but the backend always sends `owner_type=user`. Embedding into `core_kb` through curator accept is Phase 6.
- **Deleting a file does not delete its vectors.** `files/service.py` `delete` removes the uploaded file, its archived versions and the SQLite row. It never calls the AI service. The route `DELETE /ai/documents/{doc_id}` exists, but nothing in the backend calls it, so the chunks stay in `user_<id>` until they are deleted by hand or replaced.
- **Failure leaves a retry, not a rollback.** If the backend fetch, parse or chunking fails, nothing is deleted and the old version stays searchable. If Chroma fails after the delete step, the old chunks may already be gone. There is no transaction.
- **Short documents become one chunk with the defaults** (see Expected Output B). Retrieval quality for tiny files is the same as whole-document search.
- **Splitter limits.** `recursive_paragraph` has a default overlap of 200, so `chunk_size=100` without an overlap is refused with 422 (`Got a larger chunk overlap (200) than chunk size (100)`). The caller must also pass `chunk_overlap`.
- **The live test is opt-in.** It needs the real gateway and costs a few embedding calls.

## Detailed Design

### 1. Test — commands and expected results

Run from PowerShell. The virtual environment is `AI-Harness\.venv`.

**AI service** (from `AI-Harness\AI`):

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_14_backend_client.py tests\test-scripts\test_p4_15_service.py tests\test-scripts\test_p4_16_routes_documents.py tests\test-scripts\test_p4_21_service_chunk_params.py tests\test-scripts\test_p4_22_routes_chunk_params.py tests\test-scripts\test_p4_23_chunk_results.py -s -v
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

Real result (`-s` prints, warnings trimmed):

```
default chunks: 1 | size=200 chunks: 4            (test_p4_21)
default: 1 small: 4                               (test_p4_22)
pdf: 422 {'detail': 'Got a larger chunk overlap (200) than chunk size (100), should be smaller.'}
request: {'method': 'GET', 'url': 'http://be:8001/api/files/abc123/content', 'headers': {'X-User-Id': 'alice'}, 'timeout': 30} | bytes: 18
events: ['embedding.started', 'embedding.chunked', 'embedding.deleted', 'embedding.added', 'embedding.verified', ...x2]
============================= 33 passed in 6.27s ==============================
```

**Backend** (from `AI-Harness\backend`):

```powershell
..\.venv\Scripts\python -m pytest tests\test_ai_client_embed.py tests\test_approve_embedding.py -v
```

**Live test** (opt-in, from `AI-Harness\AI`). It needs `LLM_BASE_URL` and `EMBEDDING_API_KEY` in `AI-Harness\.env`. Without them it is skipped, and the default run deselects it (`-m "not live"`).

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_20_live_embedding.py -m live -s -v
```

The keys are never printed.

### 2. Implementation

**Call sequence** (shown in [phase-4-report-service.svg](../assets/phase-4-report-service.svg)):

1. Backend initiates the request
2. AI receives, validates and passes it on
3. EmbeddingService executes the work
4. BackendClient fetches the file bytes

#### (a) Backend AIClient and the approve-embedding route

The backend starts the embedding request. The route `approve_embedding` (`backend/app/ai_proxy/routes_embedding.py`):

1. `get_owned(db, user, doc_id)` returns the document or raises `NotFound` (404). The check is on `doc["owner_id"] == user["user_id"]`, so another user cannot embed or learn about the file. The AI service is not called (`test_other_user_gets_404_and_ai_not_called`).
2. It calls `ai.embed_document(doc["owner_id"], doc_id, doc["version"], doc["filename"])`.
3. On `AIServiceError` it sets the status to `failed` and returns 502 `embedding failed`.
4. On success it sets the status to `embedded`:

```python
repo.set_status(db, doc_id, "embedded", now_iso())
```

Replacing a file:

- The status goes back to `uploaded` and the user approves again
- The second call sends the new `version`, so the AI service replaces version 1 with version 2
- `test_uc1_and_uc2` checks the versions `[1, 2]`

`AIClient.embed_document` (`backend/app/ai_client.py`) builds the payload and posts it:

```python
return self._post("/ai/documents/embed", owner_id, payload)
```

- `_post` sends `X-User-Id` and uses `timeout=60.0`
- Failures become `AIServiceError(status, detail)`
- An unreachable AI service becomes `AIServiceError(503, ...)`
- A non-200 reply keeps its status and `detail`
- The base URL is `AI_SERVICE_URL` (default `http://127.0.0.1:8002`)
- `http` is injectable, as in `BackendClient`

#### (b) AI routes and dependencies

The AI side receives the request, validates it and builds the service to handle it. `routes_documents.py` has four routes under `/ai`:

| Route | Purpose |
|---|---|
| `POST /ai/documents/embed` | Embed one document (request below) |
| `DELETE /ai/documents/{doc_id}` | Delete the chunks of one document (`owner_type`, `owner_id` as query parameters) |
| `GET /ai/collections` | List collections with counts |
| `GET /ai/collections/{name}/items` | List stored items, optional `doc_id` filter. 404 if the collection does not exist |

`EmbedRequest` validates the request before any route code runs:

- `owner_type` is `Literal["user", "core"]`, so other values fail request validation with 422
- `chunk_size` and `chunk_overlap` have min/max rules
- `_overlap_below_size` checks that overlap is smaller than size, when both are given
- A bad request gets 422 immediately; the stored version is not touched

Error codes from route handlers:

- `BackendError` becomes 502
- `EmptyDocumentError` and `ValueError` become 422

`deps.py` builds the service from three small functions:

- `get_chroma_client` (cached `connect()`)
- `get_backend_client`
- `get_embedding_service`, which tests override:

```python
app.dependency_overrides[get_embedding_service] = lambda: svc
```

The `svc` in tests uses an in-memory Chroma client, a fake embedding function and `FakeBackendClient`.

#### (c) EmbeddingService as a wrapper

`EmbeddingService` (`ai_service/vectorstore/service.py`) does the work. It does not store or chunk anything itself; it wraps four collaborators: the backend client, a parser, a chunker and a store. Everything is injected, so tests replace each one.

```python
def __init__(self, client, embedding_function=None, backend=None, parse_fn=default_parse, chunk_fn=default_chunk, strategy=None):
```

`store_for(owner_type, owner_id)` picks the store:

- `user` returns `UserDocumentStore(client, owner_id, ef)` (collection `user_<id>`)
- `core` returns `CoreKBStore`
- any other value raises `ValueError`, which the route turns into 422

The sequence in `embed_document` is:

0. **select the store** for the owner (user or core)
1. **fetch** the bytes from the backend
2. **parse** them into `Document` objects
3. **chunk** them with the strategy for the file type
4. **replace** the document in the store
5. **verify** by reading it back

**Key rule: fetch, parse and chunk all happen before any delete.**

- If the backend is down, the parser fails, or the file has no text, the store is not touched
- The previous version then stays searchable
- Delete-then-add starts only once there are good chunks

Each step is one key call:

```python
data = self.backend.get_file_content(doc_id, source_user_id or owner_id)
chunks = self.chunk_fn(documents, strategy, **params)
result = store.replace_document(doc_id, version, chunks)
```

- An empty chunk list raises `EmptyDocumentError` before the replace
- The parser input is a temp file named after `Path(filename).name`, so the parser can pick the type from the extension
- `parse_fn`, `chunk_fn` and `strategy` can be injected
- When `strategy` is `None`, `strategy_for(documents)` reads `file_type` from the first document

Log events in order (checked by `test_p4_15`):

| Order | Event | Emitted by |
|---|---|---|
| 1 | `embedding.started` | service |
| 2 | `backend.file_fetched` | real `BackendClient` (the test fake does not emit it) |
| 3 | `parse.done`, `chunk.done` | parsers and chunker (Phase 2 and 3) |
| 4 | `embedding.chunked` (strategy, chunks, `chunk_size`, `chunk_overlap`) | service |
| 5 | `embedding.deleted` (`removed=0` on the first version) | store |
| 6 | `embedding.added` | store |
| 7 | `embedding.verified` (count, versions, ids) | service |

The store renumbers `chunk_index` to `0..n-1` across the whole document, so the service passes the chunker output through unchanged.

#### (d) BackendClient

`BackendClient` (`ai_service/backend_client.py`) is the only way the AI service reads user files:

- It never opens the backend's disk folders
- It asks over HTTP, and the backend decides who may read what

The call:

```python
r = self.http.request("GET", url, headers={"X-User-Id": user_id}, timeout=self.timeout)
```

- It acts for the owner. The header is `X-User-Id`, and the service passes `source_user_id or owner_id`. The backend then applies its own ownership check on `/api/files/{doc_id}/content`.
- `http` is injectable: anything with `.request(method, url, **kw)`. The default is the `requests` module. A FastAPI `TestClient` also fits. Tests use `FakeBackendClient` (in `conftest.py`) or a fake `http`.
- `base_url` comes from `BACKEND_URL` (default `http://127.0.0.1:8001`). `timeout` is 30 seconds.
- Errors become one type, `BackendError`. A non-200 status logs `event=backend.file_fetch_failed` and raises. A `requests.RequestException` logs `event=backend.unreachable` and raises. Success logs `event=backend.file_fetched` with the byte count.

#### (e) Configurable chunk size

Before P4-21 the service always used the splitter defaults. Now the caller can choose the size per request.

**The fields** (`EmbedRequest` in `routes_documents.py`):

```python
chunk_size: int | None = Field(default=None, ge=1)
chunk_overlap: int | None = Field(default=None, ge=0)
```

**Why the default is `None`:**

- The strategies have different defaults: `recursive_section` is 1000/0 and `recursive_paragraph` is 1000/200
- One API default would be wrong for one of them
- `None` means "use the strategy default"

**Forwarding.** Only values that are not `None` reach the chunker:

```python
params = {k: v for k, v in (("chunk_size", chunk_size), ("chunk_overlap", chunk_overlap)) if v is not None}
```

- The service then calls `self.chunk_fn(documents, strategy, **params)`
- A two-argument `chunk_fn` still works when no parameter is given (`test_p4_21`)
- The log line `embedding.chunked` shows the values, for example `chunk_size=200 chunk_overlap=default`

**Validation.**

| Rule | Where | Result |
|---|---|---|
| `chunk_size >= 1` | `Field(ge=1)` | 422 |
| `chunk_overlap >= 0` | `Field(ge=0)` | 422 |
| `chunk_overlap < chunk_size`, when both are given | `model_validator` | 422 |
| Non-integer value | pydantic | 422 |
| Splitter `ValueError` (for example size 100 with the PDF default overlap 200) | route `except ValueError` | 422 |

A rejected request does not touch the store, so the stored version stays (`test_rejected_request_keeps_stored_version`).

**What the stored chunks look like** (`test_p4_23`):
- **Size bound.** With `chunk_size=100`, the longest markdown chunk is 76 characters and the longest PDF chunk is 84.
- **Section alignment.** A markdown chunk starts at a heading when it fits, and every chunk carries the `section` of its heading.
- **Contiguous ids.** `D1:v1:0 .. D1:v1:n-1`, also for the PDF where the chunker restarts at 0 on each page.
- **Overlap.** With `chunk_size=100, chunk_overlap=50` neighbouring PDF chunks on the same page share text. With overlap 0 they do not.
- **Metadata.** Every chunk has `doc_id`, `version`, `owner_type`, `owner_id`, `strategy`, `source`, `page` and `section`.
- **Retrieval.** With `chunk_size=200`, the question about the watering time finds `D1:v1:1`, the `## Watering schedule` chunk.

## Code Breakdown

| File | Role |
|---|---|
| [backend/app/ai_proxy/routes_embedding.py](../../backend/app/ai_proxy/routes_embedding.py) | `approve_embedding()` — checks ownership, initiates the AI call |
| [backend/app/ai_client.py](../../backend/app/ai_client.py) | `AIClient.embed_document()` — posts to `/ai/documents/embed` |
| [backend/app/files/repo.py](../../backend/app/files/repo.py) | `set_status()` — records `embedded` or `failed` |
| [AI/ai_service/api/routes_documents.py](../../AI/ai_service/api/routes_documents.py) | `/ai` routes; `EmbedRequest` with validation; `embed_document()` handler |
| [AI/ai_service/api/deps.py](../../AI/ai_service/api/deps.py) | Dependency providers (`get_embedding_service`, etc.; override points for tests) |
| [AI/ai_service/vectorstore/service.py](../../AI/ai_service/vectorstore/service.py) | `EmbeddingService.embed_document()` and helpers; `strategy_for`, `STRATEGY_BY_FILE_TYPE`, `EmptyDocumentError` |
| [AI/ai_service/backend_client.py](../../AI/ai_service/backend_client.py) | `BackendClient.get_file_content()` — fetches file bytes as the owner |
| [AI/tests/test-scripts/conftest.py](../../AI/tests/test-scripts/conftest.py) | `FakeBackendClient` and shared fixtures |

## Test Coverage

| Test file | Tests | Covers |
|---|---|---|
| `test_p4_14_backend_client.py` | 3 | `X-User-Id` header, non-200, unreachable backend |
| `test_p4_15_service.py` | 5 | UC-1 then UC-2 and event order, strategy by file type, fetch failure keeps old version, core document, unknown collection or owner |
| `test_p4_16_routes_documents.py` | 2 | embed, list, items, delete; 502 and 422 and 404 errors |
| `test_p4_21_service_chunk_params.py` | 6 | forwarding rules, log text, invalid combination keeps the old version |
| `test_p4_22_routes_chunk_params.py` | 7 | default vs smaller chunks, invalid values (4 cases), splitter `ValueError` is 422, rejected request keeps the version |
| `test_p4_23_chunk_results.py` | 10 | size, overlap, order, metadata, retrieval of stored chunks |
| **AI subtotal** | **33** | all pass in 6.27 s |
| `backend/tests/test_ai_client_embed.py` | 2 | payload, error status kept |
| `backend/tests/test_approve_embedding.py` | 3 | UC-1 and UC-2, 404 for another user, `failed` on AI error |
| **Backend subtotal** | **5** | all pass in 0.51 s |
| `test_p4_20_live_embedding.py` (`-m live`) | 1 | real gateway, v1 then v2; passed in 7.09 s |

## Integration with Other Phases

- **Phase 1 (files).** The `documents` row, its `version` and its `status` come from Phase 1A. Section (a) calls `get_owned` to check ownership. `uploaded` becomes `embedded` or `failed`. `/api/files/{doc_id}/content` is the endpoint `BackendClient` (section d) calls.
- **Phase 2 and 3.** Section (c) calls `default_parse` → `ai_service.parsers.parse`, and `default_chunk` → `ai_service.chunking.dispatcher.chunk` with the strategy and the optional size parameters.
- **Phase 4.1 and 4.2.** Section (c) `EmbeddingService.store_for` returns the stores of [4.2](Phase4_2_Stores_report.md), built on the Chroma steps of [4.1](Phase4_1_Chroma_Steps_report.md).
- **4.3 Integration test (TASK-M1-P4-19).** Not described here. It runs the backend and the AI service in one process and checks the full log sequence.
- **Phase 5.** Search will read the `user_<id>` and `core_kb` collections filled by section (c). BM25 will use the same chunks.
- **Phase 6.** The curator accept flow will call the AI route (section b) with `owner_type=core`. It will pass a `BackendClient` built on a `TestClient` (the reason `http` is injectable in section d).

## Commits

| Task | Hash | Subject |
|---|---|---|
| P4-14 | `319a28c` | feat(ai): add backend client to fetch file content |
| P4-15 | `bea9526` | feat(vectorstore): add embedding service |
| P4-16 | `386e340` | feat(api): add document embed and collection routes |
| P4-17 | `f89794d` | feat(backend): add ai_client embed_document call |
| P4-18 | `4599a69` | feat(backend): add approve-embedding route |
| P4-20 | `142fbee` | test(vectorstore): add live embedding test |
| P4-21 | `7e10c0f` | feat(vectorstore): forward chunk size and overlap to chunker |
| P4-22 | `a55b54a` | feat(api): accept chunk size and overlap in embed request |
| P4-23 | `364d43e` | test(vectorstore): check stored chunks for size, overlap and order |

(Each subject ends with `[TASK-M1-P4-nn]`.)

## Summary

- The AI service fetches the file from the backend as the owner, parses it, chunks it, and replaces the old version in the user's collection. The old version is only removed after parsing and chunking succeeded.
- The backend route checks ownership, calls the AI service and records `embedded` or `failed`.
- `chunk_size` and `chunk_overlap` are optional. `None` keeps each strategy's own default, and invalid values are rejected with 422.
- 33 AI tests and 5 backend tests pass offline. The live test passed with the real gateway.
- Known gaps: embedding is synchronous with a 60 s timeout, the backend does not pass chunk parameters, deleting a file leaves its vectors, and `core_kb` embedding is Phase 6.
