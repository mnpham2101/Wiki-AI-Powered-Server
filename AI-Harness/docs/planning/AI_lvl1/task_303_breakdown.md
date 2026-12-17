# TASK-303 Breakdown — API Endpoints Connecting the RAG Engine to FastAPI

**Task list entry:** Develop API endpoints connecting the RAG Engine with the
FastAPI backend (Nghia To Thanh, 15/09–19/09/2026, deliverable: *Query API
Endpoints*). Part of Phase 3; see [phase3_plan.md](phase3_plan.md) for the
shared contracts, waves and ownership. Nothing described here is implemented
yet; this document is the plan.

# Introduction

## What TASK-303 is

TASK-303 is the **HTTP front of the RAG system**: the layer that lets the
static frontend (TASK-403/404) drive everything the backend already does or
will do. It owns the two flows of the shared diagram at the point where they
meet the outside world:

| Flow | Endpoint | Calls | Provided by |
| --- | --- | --- | --- |
| Ingest | `POST /api/upload` | `ingest_document` (parse, chunk, tag) then embed and store | TASK-202, 301 |
| Query | `POST /api/query` | retrieve, render prompt, call LLM, attach sources | TASK-302, 304 |
| Utility | `GET /api/health`, `GET /api/files` | liveness, list uploaded files | this task |

```
browser → [ TASK-303: validate → orchestrate → shape response ] → ingestion / retriever / prompts / LLM
```

## Why

The components of Phase 3 are written in parallel by different people and
each has a Python API only. Without an endpoint layer nothing is usable from
the UI, and nobody can demo "upload a document, ask a question, get a cited
answer". The endpoint layer is also where the **contract with the UI** is
fixed: the shape of `sources` is what the citation view (TASK-404) renders.

## What it delivers

- One app factory `create_app(deps)` in `backend/app/api/`, and `app.main:app`
  (what `backend/run.py` starts) built from it.
- `GET /api/health`, `POST /api/upload`, `POST /api/query`, `GET /api/files`.
- Ports (`Retriever`, `PromptRenderer`, `Ingestor`, `LLMClient`) declared in
  `app/api/ports.py`, so the layer is tested with fakes and needs no network,
  API key or model download.
- A stable error contract (status codes and JSON body) and tests.

## What it does not do

- Workspace management (create, list, delete workspaces): **TASK-402**.
- The UI: upload form and chat (**TASK-403**), citation display (**TASK-404**).
- Parsing, chunking, embedding, vector storage, BM25, reranking and prompt
  text. Those live in TASK-202/301/302/304; 303 only calls them through ports.
- Authentication, rate limiting, streaming answers (see *Out of scope*).

# Concept

![Ingest and query flows: upload endpoint, parsers, chunker, embedder, Qdrant, hybrid RAG, PromptRegistry, LLM, cited answer](../../assets/phase3-rag-pipeline.svg)

The two purple boxes in the diagram are the **endpoints**: `POST /api/upload`
on the ingest flow and `POST /api/query` on the query flow. Everything else in
the picture is called by them and knows nothing about HTTP.

## Request lifecycle: `POST /api/upload`

Multipart form: `workspace_id`, `process_id`, `file`.

1. **Receive and validate the form.** FastAPI parses the multipart body.
   `workspace_id` must match `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`, `process_id` the same plus
   `.` (ASPICE ids such as `SWE.1`); the file name must exist and its
   extension must be one of `.pdf .docx .txt .md`. Failures stop here (400,
   415) before any byte is written.
2. **Store the raw file.** The upload is streamed in 1 MB blocks to
   `data/raw_docs/<workspace_id>/<uuid>__<safe_name>` while counting bytes;
   past the size limit the partial file is deleted (413).
3. **Ingest.** The endpoint calls `Ingestor.ingest(path, workspace_id,
   process_id)`, whose real adapter wraps `app.ingestion.ingest_document`
   (detect format → parse → canonical Markdown → chunk by type → verify →
   tag). It runs **in a threadpool**, off the event loop, because parsing is
   blocking CPU and disk work. `IngestionError` (unsupported, corrupt, empty
   file) becomes 422 with the reason and the stored file is removed.
4. **Embed and store.** The same adapter then calls TASK-301's
   `index_chunks(workspace_id, chunks, embedder, store)`: `Chunk.embedding_text`
   to vectors, vectors plus chunk payload upserted into the workspace's Qdrant
   collection. Re-uploading unchanged content overwrites the same chunk ids.
5. **Record and respond.** The file record (id, original name, size,
   workspace, process, time) is appended to the workspace's metadata index,
   and the response carries the file record plus `document_id`, `format`,
   `chunk_count`, `counts_by_type` and `warnings` from `IngestionResult`.

## Request lifecycle: `POST /api/query`

JSON body `{workspace_id, question, process_id?, mode?, k?}`.

1. **Validate the body.** Pydantic checks types and ranges: non-empty
   `question`, `k` between 1 and 20 (default 5), `mode` one of the registered
   templates (`general`, `traceability`, `consistency`, `verifiability`,
   default `general`). Failure is 422. Ids are checked right after, with the
   same rules as upload, and fail with 400.
2. **Retrieve.** `Retriever.retrieve(workspace_id, question, k,
   filters={"process_id": …} if given)` (TASK-302: dense vector search plus
   BM25, fused, reranked). It runs in the threadpool, since it embeds the
   question and touches the store. It returns `RetrievedChunk[]`, best first.
3. **Short-circuit on no evidence.** No chunks means no LLM call: the answer
   states that the workspace has nothing relevant, `sources` is `[]`. A
   workspace that has never had a document indexed is 404.
4. **Build the context.** Each `RetrievedChunk` becomes a numbered
   `ContextItem` (`label` 1..n, source file, heading path, chunk type, text).
   The numbers are the `[n]` markers the model is told to cite.
5. **Render the prompt.** `PromptRenderer.render(mode, question=…,
   contexts=…, process_id=…)` (TASK-304 `PromptRegistry.render`) returns the
   system and user messages.
6. **Call the LLM.** `LLMClient.complete(messages)` with a timeout. The client
   is synchronous, so it also runs in the threadpool. A provider failure or
   timeout becomes 502; a missing API key is reported clearly (see the error
   contract in *Theory*).
7. **Build `sources`.** One entry per retrieved chunk, in `label` order, from
   the chunk itself, never from the model's text (see *How citations flow*).
8. **Respond.** `{answer, sources}`.

# Theory for a teammate new to it

## What an API endpoint is

An **endpoint** is a URL plus an HTTP method that a client can call to make
the server do one thing: `POST /api/query` means "send this question, get an
answer". The server agrees to a **contract**: what the request must contain,
what the response looks like and which status codes it uses. The frontend and
the backend are written independently against that contract, which is why
this task fixes it in writing before code.

## REST and JSON

REST is a convention for HTTP APIs: URLs name **resources** (`/api/files`),
the method says the action (`GET` reads, `POST` creates or triggers work),
the status code says how it went, and the server keeps no per-client state
between requests. JSON is the body format: objects, arrays, strings, numbers,
booleans, `null`. Two consequences here: every request carries its own
`workspace_id` (no server-side session), and queries are `POST` with a JSON
body, not `GET`, because a question is not a good fit for a URL.

## FastAPI in five ideas

- **Routing.** `@app.post("/api/query")` on a function binds a URL and method
  to it. Related routes can be grouped in an `APIRouter` and mounted by the
  app factory.
- **Pydantic models.** A class that subclasses `BaseModel` declares fields and
  types. Used as a parameter it validates and parses the request body; used as
  `response_model` it validates and documents the response and drops fields
  not in the model. Invalid input never reaches the function; the client gets
  422 with the field-level reasons.
- **Dependency injection.** A function parameter marked `Depends(get_x)` is
  filled in by the framework per request. The endpoint asks for "a retriever"
  and never builds one. In tests the dependency is replaced by a fake without
  touching the endpoint code (`app.dependency_overrides`, or simply by passing
  fakes into `create_app`).
- **`async def` versus `def`.** FastAPI runs on an event loop that serves many
  requests on one thread. An `async def` endpoint runs on that loop and must
  never block, or every other request waits. A plain `def` endpoint is run by
  FastAPI in a **threadpool**, so blocking work is safe there. Parsing a PDF,
  embedding text, querying Qdrant and calling an LLM over HTTP are all
  blocking, so this task uses plain `def` endpoints, or `async def` with
  `await run_in_threadpool(...)` (`starlette.concurrency`) around the blocking
  call. Reading the upload stream is one of the few things done directly on
  the loop, via `await file.read(size)`.
- **Automatic OpenAPI docs.** FastAPI builds an OpenAPI description from the
  routes and models and serves an interactive page at `/docs` (and the raw
  schema at `/openapi.json`). It is the living reference for the UI
  developers, and the manual test tool for this task.

**CORS.** Browsers block a page on `localhost:3000` from calling an API on
`localhost:8000` unless the API answers with CORS headers naming the allowed
origin. `CORSMiddleware` adds them; the allowed origins come from
configuration (`CORS_ORIGINS`), never `*` together with credentials.

## Multipart file upload

A file cannot go in a JSON body without inflating it, so browsers send
`multipart/form-data`: one body split into named parts (`workspace_id`,
`process_id`, and `file` with its file name and bytes). In FastAPI the text
parts are `Form(...)` parameters and the file is an `UploadFile`, a spooled
temporary file (memory for small, disk for large) read in blocks, so a 50 MB
upload never has to fit in memory. Two rules follow: **never trust the client
file name** (take `Path(name).name`, replace unsafe characters, prefix a
UUID so two uploads never collide and `../` cannot escape the folder), and
**never trust the declared size or content type** (count bytes while
reading).

## Status codes and the error contract

The status code tells a program what kind of failure happened; the body tells
a person. 303 uses:

| Code | Meaning | Example in this API |
| --- | --- | --- |
| 200 | Success | health, query, upload |
| 400 | Request is malformed for a rule Pydantic cannot express | invalid `workspace_id`/`process_id`, missing file name |
| 404 | The thing asked about does not exist | query on a workspace with no indexed documents; unknown `file_id` |
| 413 | Body too large | upload over the size limit |
| 415 | Unsupported media | extension outside `.pdf .docx .txt .md`, or content that does not match its extension |
| 422 | Well-formed request, invalid content | missing/empty field, `k` out of range, unknown `mode`; a file the ingestion refuses (`IngestionError`) |
| 500 | Our bug or misconfiguration | unexpected exception; no LLM key configured |
| 502 | A service we depend on failed | LLM provider error, timeout, empty completion |

Every error uses one JSON body, `{"error": {"code": "<machine_code>",
"message": "<human text>"}}`, so the UI has one path for showing errors.
Internal details (stack traces, file paths, keys) are logged, never returned.
4xx means "the caller can fix it", 5xx means "the caller cannot".

## Why the endpoint layer stays thin and depends on ports

An endpoint should only do four things: validate input, call collaborators,
map their results and errors to HTTP, and return. It must not contain
chunking, scoring or prompt text. Two reasons:

- **Testability.** If the endpoint imports the real Qdrant client and OpenAI
  client, every test needs a database, a network and a key. If it depends on
  a `typing.Protocol` (a **port**) that lists only the methods it needs, a
  test passes a 10-line fake and checks the HTTP behaviour alone: status
  codes, JSON shape, error mapping.
- **Swappable backends.** The plan already has an open store decision (Qdrant
  or FAISS) and an LLM that may change. Behind a port, that is a change in one
  adapter and never in the endpoints. The ports are declared by the
  consumer (303), and providers only need to satisfy them structurally, so the
  four Phase 3 tasks can be built in parallel and meet in Wave 3.

## How citations flow from retrieved chunks to `sources`

A citation is only trustworthy if it is derived from what was retrieved and
not from what the model says. The flow:

1. Retrieval returns chunks with their `doc_id`, `source_filename`,
   `heading_path`, `chunk_type`, `text` and final `score`.
2. The endpoint assigns `label = 1..n` in rank order and hands the prompt
   renderer the same list, so `[2]` in the prompt is the second item.
3. The model is instructed to write `[n]` after each claim.
4. The endpoint builds `sources` **from the retrieved list itself**, one
   entry per label. The UI turns `[2]` in the answer into a link to
   `sources[1]`. If the model cites a number that does not exist, the UI has
   nothing to link and shows it plain; the server never invents a source.

`sources` lists **everything that was given to the model**, including chunks
the answer did not cite, so a reader can check what the model saw. Marking
which labels the answer actually cites is a possible later addition
(`cited: bool`), not part of this contract.

## Calling an LLM from an endpoint

An LLM call is a network request that is slow (seconds), can fail on the
provider's side and costs money, so the endpoint treats it as an unreliable
dependency:

- **Timeout.** A fixed limit (default 60 s, configurable). No timeout means a
  stuck provider holds a threadpool worker forever.
- **Provider errors are 502.** Rate limit, 5xx, connection error, timeout and
  an empty completion are all "bad gateway": our server is fine, the upstream
  is not. The adapter converts SDK exceptions to one `LLMError`, and the
  endpoint maps it to 502 with a generic message; the provider's raw message
  is logged only.
- **No key configured.** Missing `OPENAI_API_KEY` is a deployment error, not a
  client error. The app must still start and serve `/api/health`,
  `/api/upload` and `/docs`; `POST /api/query` returns 500 with code
  `llm_not_configured` and a message telling the operator which variable to
  set. `/api/health` reports `llm_configured: true|false`.
- **No retries in the endpoint.** A retry policy belongs in the adapter, if
  ever, so its cost is visible in one place.

## Frameworks compared

| | FastAPI | Flask | Django REST Framework | Litestar |
| --- | --- | --- | --- | --- |
| Model | ASGI, type-hint driven | WSGI, minimal micro-framework | Full Django plus serializers | ASGI, type-hint driven |
| Request validation | Built in (Pydantic) | Add-on (marshmallow, or Pydantic by hand) | Serializers | Built in (msgspec/Pydantic) |
| Auto OpenAPI docs | Yes, `/docs` | Add-on | Add-on (drf-spectacular) | Yes |
| Async | Native; sync endpoints run in threadpool | Limited (WSGI) | Partial | Native |
| Dependency injection | Built in (`Depends`) | None | None | Built in |
| File upload | `UploadFile` streaming | `request.files` | `FileField` | `UploadFile` |
| Weight and weakness | Light; younger ecosystem than Django | Light; everything else is manual | Heavy: ORM, admin, migrations we do not need | Light; smaller community |
| Fit here | Best | Workable, more glue | Overkill | Good, but less known to the team |

**Why FastAPI:** the README and the existing teammate branch already use it;
Pydantic models give validation and the response schema for free; `Depends`
is the port mechanism this task relies on; `/docs` gives the frontend team a
reference without extra work; sync endpoints in a threadpool suit the
blocking libraries we call (PyMuPDF, Qdrant client, OpenAI SDK).

# Key concepts

| Term | Meaning here |
| --- | --- |
| Endpoint | A method plus URL with a fixed request/response contract, e.g. `POST /api/query`. |
| Port | A `typing.Protocol` in `app/api/ports.py` listing what the API needs from a collaborator. |
| Adapter | A small class that makes a real component (302 retriever, 304 registry, 301 store, an LLM SDK) satisfy a port. |
| Fake | A minimal in-memory implementation of a port used in tests. |
| App factory | `create_app(deps) -> FastAPI`: builds an app from explicit dependencies, so tests and production differ only in what they pass. |
| `Deps` | A dataclass bundling the ports plus settings (data dir, limits, CORS). |
| Threadpool offload | Running blocking work off the event loop so other requests are not stalled. |
| Error contract | One JSON error body and a fixed mapping from failure kind to status code. |
| `sources` | Response array of the chunks given to the model; the citation UI's data. |
| Label | The number `n` in `[n]`; the same integer in the prompt, the answer and `sources[n-1].label`. |

# Design decisions

- **App factory `create_app(deps)`.** `backend/app/api/app.py` defines
  `create_app(deps: Deps | None = None) -> FastAPI`. It creates the app, adds
  CORS, registers routers and exception handlers, and stores `deps` on
  `app.state`. `app/main.py` is a few lines: `app = create_app()` with real
  dependencies built lazily (so importing `app.main` does not open Qdrant or
  need a key). Tests call `create_app(Deps(fakes…))`.
- **Ports in `app/api/ports.py`.**

  ```python
  class Retriever(Protocol):        # satisfied by app.rag.Retriever
      def retrieve(self, workspace_id, query, k=5, filters=None) -> list[RetrievedChunk]: ...
  class PromptRenderer(Protocol):   # satisfied by app.prompts.PromptRegistry
      def render(self, name, *, question, contexts, process_id=None, version=None) -> list[ChatMessage]: ...
  class Ingestor(Protocol):         # adapter over ingest_document + index_chunks
      def ingest(self, path, workspace_id, process_id) -> IngestionResult: ...
  class LLMClient(Protocol):
      def complete(self, messages: Sequence[ChatMessage], *, timeout: float) -> str: ...
  ```

  `RetrievedChunk`, `ContextItem` and `ChatMessage` match the shapes in
  [phase3_plan.md](phase3_plan.md); until 302 and 304 are merged, 303 declares
  structurally identical minimal dataclasses in `ports.py` and does not import
  their packages. Wave 3 swaps in the real ones. `IngestionResult` is imported
  from `app.ingestion`, which already exists.
- **Response schema (the plan's 303 contract).**

  ```json
  POST /api/query
  { "workspace_id": "demo", "question": "…", "process_id": "SWE.1", "mode": "general", "k": 5 }
  →
  { "answer": "…[1]…[2]",
    "sources": [ { "label": 1, "doc_id": "…", "source_filename": "req.docx",
                   "heading_path": "3 > 3.2 > Braking", "chunk_type": "text",
                   "score": 0.83, "text": "…" } ] }
  ```

  Pydantic models `QueryRequest`, `Source`, `QueryResponse` in
  `app/api/schemas.py`. Only `workspace_id` and `question` are required.
  `heading_path` is the chunk's heading path joined with ` > `. `score` is the
  retriever's final score, higher is better. `mode` maps one-to-one to the
  template name passed to `PromptRenderer.render`.
- **Upload response.** File record fields (`file_id`, `original_filename`,
  `content_type`, `size_bytes`, `workspace_id`, `process_id`, `uploaded_at`)
  plus `document_id`, `format`, `chunk_count`, `counts_by_type`, `warnings`.
  A superset of the teammate's `UploadResponse`, so their UI code keeps
  working.
- **Id validation.** `workspace_id`: `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`. `process_id`:
  `^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$` (dots allowed for `SWE.1`), optional on both
  endpoints. This is the same rule `app.ingestion.pipeline` enforces
  (`_validate_ids`), applied **early** at the boundary and rejected with 400,
  so an invalid id never reaches the file system or the store. Ids are
  **rejected, not silently rewritten**: the teammate's `sanitize_workspace_id`
  replaces bad characters with `_`, which would make `a/b` and `a_b` the same
  workspace.
- **Ingestion off the event loop.** Endpoints that call the `Ingestor`,
  `Retriever` or `LLMClient` are plain `def` (run by FastAPI in its
  threadpool) or wrap the call in `run_in_threadpool`. The event loop only
  handles routing, validation and the streaming read of the upload.
  Concurrency of ingests per workspace is not managed here (see *Out of
  scope*).
- **Where uploaded files are stored.** `backend/data/raw_docs/<workspace_id>/
  <uuid>__<safe_name>`, with a per-workspace metadata index
  `backend/data/metadata/<workspace_id>.json`, exactly the layout in the
  README and the teammate's `storage.py`. Paths come from `Settings`
  (`DATA_DIR`), so tests use a temporary directory. A file whose ingestion
  fails is deleted and not added to the index.
- **Alignment with `task201_api-upload-file-endpoint`.** That branch has
  `app/main.py` (a module-level `app` with CORS, `/`, `/api/health`,
  `/api/upload`, `/api/files`, `/api/files/{id}/download`), `config.py`
  (`RAW_DOCS_DIR`, `METADATA_DIR`, `ALLOWED_EXTENSIONS = {.pdf, .docx}`,
  `MAX_UPLOAD_SIZE_MB` = 20, `CORS_ORIGINS`), `storage.py`
  (`save_upload_file`, `list_files`, metadata JSON, 1 MB streaming, UUID
  prefix, 413 on size) and `schemas.py` (`FileInfo`, `UploadResponse`). It
  only **stores** the file; it does not ingest, and it accepts PDF and DOCX
  only. TASK-303 keeps its endpoint paths, form field names, response fields,
  folder layout, size limit and environment variable names, and its
  streaming and UUID-prefix logic, and changes these:
  - the module-level `app` becomes `create_app(deps)` (same routes), so
    ports can be injected;
  - `ALLOWED_EXTENSIONS` grows to `.pdf .docx .txt .md` (the ingestion
    pipeline and the README support them);
  - the upload calls the `Ingestor` after saving, and `HTTPException` details
    become the error contract above (English messages, machine codes);
  - invalid ids are rejected (400) instead of sanitised (see above).

  That branch is **not merged** and this task does not edit its files. Both
  branches add `app/main.py` and `config.py`, so a conflict is expected at
  Wave 3. Resolution: 303 puts its code in `app/api/` and keeps
  `app/main.py` minimal; when the branches meet, `storage.py` and
  `config.py` from the teammate's branch are kept and reused (303's
  `Settings` reads the same names), and only `main.py` is taken from 303.
  Until then 303 ships its own small `app/api/storage.py` following the same
  behaviour and moves to the teammate's module at merge.
- **Configuration.** One `Settings` dataclass read from environment
  (`backend/.env`): `DATA_DIR`, `MAX_UPLOAD_SIZE_MB` (20), `CORS_ORIGINS`
  (`http://localhost:3000`), `OPENAI_API_KEY`, `LLM_MODEL` (`gpt-4o-mini`),
  `LLM_TIMEOUT_S` (60), `DEFAULT_K` (5). Names match the README and the
  teammate's `config.py` where they overlap.
- **Logging.** One log line per request with endpoint, workspace, status and
  duration (feeds TASK-305), and full exception detail server-side only.

Package: `backend/app/api/` (new: `ports.py`, `schemas.py`, `errors.py`,
`app.py`, `routes/`, `storage.py`) plus `backend/app/main.py`; tests in
`backend/tests/api/`. Dependencies added to `backend/requirements.txt`
(`fastapi`, `uvicorn`, `python-multipart`, `httpx` for the test client, and
`openai` only in the real LLM adapter).

# Subtasks

Each subtask = one objective = one commit (`Task-ID: TASK-303`), tests
alongside. Status marks stay `[ ]` until the code is implemented and its tests
pass.

## [x] Subtask 0 — Ports and schemas

**Objective:** fix the interfaces and the wire format before any endpoint.

- [x] Add `fastapi`, `uvicorn`, `python-multipart`, `httpx` to
  `backend/requirements.txt`; install locally.
- [x] `app/api/ports.py`: `Retriever`, `PromptRenderer`, `Ingestor`,
  `LLMClient` protocols; minimal `RetrievedChunk`, `ContextItem`,
  `ChatMessage` shapes matching the plan; `LLMError`.
- [x] `app/api/schemas.py`: `QueryRequest`, `Source`, `QueryResponse`,
  `UploadResponse`, `FileInfo`, `HealthResponse`, `ErrorResponse`.
- [x] Id validation helpers (`validate_workspace_id`, `validate_process_id`)
  with the rules above.
- [x] `Settings` and `Deps` dataclasses.
- [x] Tests: schema validation (defaults, `k` bounds, empty question), id
  helpers (`SWE.1` ok as process, `a.b` bad as workspace, `../x` bad).

## [x] Subtask 1 — App factory and health

**Objective:** a runnable app skeleton that `run.py` can start.

- [x] `create_app(deps=None)` in `app/api/app.py`: CORS from settings,
  routers, `app.state.deps`.
- [x] `GET /api/health` returning `{"status": "ok", "llm_configured": bool}`.
- [x] `app/main.py`: `app = create_app()` with lazy real dependencies;
  importing it needs no key, database or network.
- [x] Tests with `fastapi.testclient.TestClient`: health, CORS header for an
  allowed origin, `/docs` reachable, `/openapi.json` lists the routes.

Parallel-safe after this subtask: 2 and 3 (they touch different route
modules and share only `ports.py`/`schemas.py`).

## [x] Subtask 2 — Upload endpoint

**Objective:** accept a file, ingest it, report what was stored.

- [x] `POST /api/upload` (`Form` ids, `UploadFile`), 1 MB streaming with the
  size cap (413), extension check (415), id validation (400).
- [x] Save under `raw_docs/<workspace_id>/<uuid>__<safe_name>`; append to the
  metadata index; delete the file on any failure.
- [x] Call `Ingestor.ingest` in the threadpool; `IngestionError` becomes 422.
- [x] `GET /api/files?workspace_id=` from the metadata index.
- [x] Tests with a fake `Ingestor`: happy path response fields, oversized
  file, `.exe`, `../evil.pdf` file name stays inside the folder, ingestor
  raising `IngestionError`, invalid ids, files listed after upload.

## [x] Subtask 3 — Query endpoint

**Objective:** question in, cited answer out.

- [x] `POST /api/query` following the lifecycle above: retrieve (with the
  optional `process_id` filter), no-evidence short circuit, `ContextItem`
  labels, render, complete, build `sources`.
- [x] Blocking calls in the threadpool.
- [x] `sources[i].label == i + 1`, fields copied from the retrieved chunk;
  `heading_path` joined with ` > `.
- [x] Tests with fake `Retriever`, `PromptRenderer`, `LLMClient`: response
  shape equals the contract, `k` and `process_id` reach the retriever, the
  labels in the rendered contexts equal the labels in `sources`, no chunks
  gives no LLM call and empty `sources`.

## [x] Subtask 4 — Error handling

**Objective:** one error contract for every failure.

- [x] `errors.py`: `ApiError(status, code, message)`; handlers for
  `ApiError`, `RequestValidationError` (422 in the contract body),
  `IngestionError` (422), `LLMError` (502) and a catch-all (500, generic
  message, logged).
- [x] `llm_not_configured`: 500 from `POST /api/query` when no key is set;
  app still starts and other routes work.
- [x] LLM timeout and empty completion map to 502.
- [x] Workspace with no indexed documents on query and unknown `file_id` map
  to 404.
- [x] Tests: every status in the table is produced by at least one test;
  the body always has `error.code` and `error.message`; the 500 body leaks no
  exception text or path.

## [x] Subtask 5 — Tests and integration hook

**Objective:** confirm the whole layer without network access.

- [x] Shared fixtures in `tests/api/conftest.py`: temporary `DATA_DIR`, fake
  ports, `TestClient` over `create_app(Deps(...))`.
- [x] A flow test on fakes: upload then query returns an answer whose
  `sources` match the ingested chunks.
- [x] Nothing in `tests/api/` needs a network, key or model (imports of the
  real Qdrant/OpenAI adapters only inside lazily built defaults).
- [x] `python -m pytest backend/tests/api` passes and the full backend suite
  still passes.
- [x] Manual check: `python run.py`, open `/docs`, call health.
- [x] Wave 3 (primary session, not this task's agent): wire the real
  store, retriever and registry into the default `Deps` and add the
  end-to-end test with fake embedder and LLM.

**Order and parallelism:** 0 → 1 → (2 ‖ 3) → 4 → 5. Subtasks 2 and 3 are
independent once the app factory exists and can be built in parallel (helpers
write files only; the task agent commits). Subtask 4 comes after both because
it maps errors raised by them; subtask 5 last.

# Out of scope

- Workspace create/list/delete and the workspace selector (TASK-402); the UI
  (TASK-403, TASK-404).
- Authentication, per-user access, rate limiting, request quotas.
- Streaming answers (server-sent events) and conversation history; each query
  is stateless.
- Background job queue for large uploads; ingestion is synchronous within the
  request and its duration is bounded by the file size limit.
- Locking against concurrent ingests of the same workspace.
- Deleting documents through the API (the store supports it; no endpoint).
- Latency logging and dashboards (TASK-305); this task only emits log lines.
- Retrieval quality, prompt wording and chunking behaviour (TASK-302/304/201-a).
- Reconciling the FAISS/Chroma branches with the Qdrant decision (see the
  plan's *Risks*).

# Suggested order and commits

Documents first, then one subtask per commit, all with `Task-ID: TASK-303`,
per [.claude/commit-template.md](../../.claude/commit-template.md). Do not push
and do not merge into other task branches; integration is Wave 3 of
[phase3_plan.md](phase3_plan.md).
