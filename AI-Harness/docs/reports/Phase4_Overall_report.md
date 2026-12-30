# Phase 4 — Chroma for Embeddings and Vectors (Overall Report)

## Objective

Phase 4 stores the chunks from Phase 3 in **Chroma**, a local vector database, so that later phases can search them by meaning. It adds the package `AI/ai_service/vectorstore/`, a client for reading files from the backend, four routes under `/ai`, and one backend route, `POST /api/files/{doc_id}/approve-embedding`. After approval, a user's file is fetched, parsed, chunked, embedded and stored in that user's own collection.

**Key deliverables:**
- A Chroma connection on disk and thin helper functions for each Chroma call ([client.py](../../AI/ai_service/vectorstore/client.py), [chroma_ops.py](../../AI/ai_service/vectorstore/chroma_ops.py))
- `get_chroma_embedding_function()`, which builds the real embedding function from the env file ([llm/client.py](../../AI/ai_service/llm/client.py))
- `UserDocumentStore` (collection `user_<id>`), `CoreKBStore` (collection `core_kb`) and `readable_stores` ([store.py](../../AI/ai_service/vectorstore/store.py))
- `EmbeddingService`, which wraps fetch, parse, chunk, replace and verify ([service.py](../../AI/ai_service/vectorstore/service.py))
- `BackendClient`, so the AI service reads files only through the backend API ([backend_client.py](../../AI/ai_service/backend_client.py))
- Routes `POST /ai/documents/embed`, `DELETE /ai/documents/{doc_id}`, `GET /ai/collections`, `GET /ai/collections/{name}/items` ([routes_documents.py](../../AI/ai_service/api/routes_documents.py))
- Backend `AIClient.embed_document` and the approve-embedding route ([ai_client.py](../../backend/app/ai_client.py), [routes_embedding.py](../../backend/app/ai_proxy/routes_embedding.py))
- Optional `chunk_size` and `chunk_overlap` on the embed request

**What it does NOT do:**
- No search endpoint and no answer path (Phase 5)
- No embedding into `core_kb` from the backend (Phase 6)
- No frontend change; the Approve button is not part of this phase
- No removal of vectors when a file is deleted in the backend (see Known Limitations)

---

## Concepts

### What Chroma is and why it is used here

Chroma is a **vector database**. It stores text together with a list of numbers (a vector) that describes its meaning. Given a question, it turns the question into a vector too and returns the stored texts whose vectors are closest. This is called **similarity search**.

Here Chroma runs **inside the AI service process**, in a folder on disk. There is no separate server to start. The data survives a restart. This keeps the local harness simple, and it is enough for one machine.

### What one Chroma item holds

One item in Chroma is one chunk. It has four kinds of data:

| Part | Data kind | What it is used for |
|---|---|---|
| **id** | string | The unique name of the item in its collection. Here it is `doc_id:vN:index`. Used to read, update and delete one chunk, and to see the document, version and position |
| **document** | string | The chunk text. It is returned to the user as the source text and later put into the prompt. The embedding is made from it |
| **metadata** | flat JSON-like dictionary | Facts about the chunk. Used to **filter** queries with `where`, to **cite** the source, and to **tag the owner** |
| **embedding** | list of floats | The data that similarity search compares. Produced from the document text by the embedding function |

Rules for metadata. Values must be `str`, `int`, `float` or `bool`. No `None`, no lists, no nested dictionaries. An empty dictionary is rejected by Chroma. The store drops any value that is not one of the four scalar types ([store.py](../../AI/ai_service/vectorstore/store.py), `_metadata`). That is why the keys `image_refs` and `inline_svgs` from the chunker are stored as JSON strings, not lists.

**A real stored chunk.** Taken by running a throw-away script: `greenhouse-policy-v1.md`, strategy `recursive_section`, `chunk_size=200`, stored for user `alice` with the offline fake embedding function.

| Part | Value |
|---|---|
| id | `docA:v1:1` |
| document | `## Watering schedule\n\nThe Lumen Greenhouse waters the tomato beds every day at 06:30.\nEach tomato bed receives 12 litres of water per cycle.` |
| metadata | `source='greenhouse-policy-v1.md'`, `file_type='md'`, `content_type='text'`, `strategy='recursive_section'`, `chunk_index=1`, `section='## Watering schedule'`, `language=''`, `page=0`, `title='Lumen Greenhouse Irrigation Policy (version 1)'`, `image_count=0`, `inline_svg_count=0`, `image_refs='[]'`, `inline_svgs='[]'`, `doc_id='docA'`, `version=1`, `owner_type='user'`, `owner_id='alice'` |
| embedding | 64 floats from the fake function (first four: `0.0, 0.0, 0.0, 0.0`). With the real model `text-embedding-3-small` it has **1536** floats |

**Metadata keys this project relies on:**

| Key | Meaning | Set by |
|---|---|---|
| `source` | file name, for citation | parser |
| `file_type` | `md`, `pdf`, `html`, ... | parser |
| `content_type` | `text`, `image`, `table`, `code` | chunker |
| `strategy` | the chunk strategy used | chunker |
| `chunk_index` | position in the whole document, `0..n-1` | store (renumbered) |
| `section` | heading the chunk belongs to | chunker |
| `language` | code language, empty for prose | chunker |
| `doc_id` | the document id | store |
| `version` | the document version | store |
| `owner_type` | `user` or `core` | store |
| `owner_id` | the user id, or `""` for the core KB | store |

`source`, `file_type`, `content_type`, `strategy`, `section` and `language` come from Phases 2 and 3. `chunk_index`, `doc_id`, `version`, `owner_type` and `owner_id` are written by the store, so the caller cannot forge them.

### Chroma hierarchy

Chroma organises data in four levels:

```
tenant  >  database  >  collection  >  records (items)
```

| Level | What it is | Default here (checked with `chromadb.EphemeralClient()`) |
|---|---|---|
| tenant | the top owner | `default_tenant` |
| database | a group of collections | `default_database` |
| collection | a named set of items that share one embedding function and one distance metric | `user_<id>`, `core_kb` |
| record | one item: id, document, metadata, embedding | `docA:v1:1` |

This project never creates a second tenant or database. Everything lives in `default_tenant` / `default_database`, stored in the folder `AI/data/chroma` (the setting `CHROMA_PATH`, read in [config.py](../../AI/ai_service/config.py)). That folder is git-ignored.

**There is no "namespace" object in Chroma.** Some vector databases have one. Chroma does not. This project uses the **collection name as the namespace**: `user_alice`, `user_bob`, `core_kb`. A name is cheap, and one name maps to exactly one set of items.

**What a collection fixes:**
- **The embedding function**, and so the vector size. All items in a collection must have vectors of the same size, from the same model
- **The distance metric.** Every collection here is created with cosine distance (`{"hnsw": {"space": "cosine"}}`)

**Why a collection is the unit of isolation.** A query runs against one collection. It cannot see items in another one. Putting each user in their own collection means a query for Alice cannot return Bob's chunks, even if the search code has a bug in a `where` filter. The owner metadata is a second line of defence, not the first.

### The embedding function

An **embedding function** turns text into a vector: a list of numbers, such as 1536 floats. Texts with similar meaning get vectors that are close to each other. Chroma calls the function when you add documents and when you query with text.

Rules that follow from this:
- **The same function must be used for chunks and for questions.** A vector from model A and a vector from model B live in different spaces. Comparing them gives meaningless numbers
- **If the model changes, the old vectors are useless.** Every chunk must be embedded again. Changing `EMBEDDING_MODEL` is therefore a re-embedding job, not a setting change
- **The function is not saved inside the collection data.** It must be given again every time a collection is opened

**Cosine distance in one paragraph.** Cosine distance compares the *direction* of two vectors, not their length. Two vectors that point the same way have distance 0. Unrelated ones are near 1. **Smaller distance means more similar.** That is why a query returns hits with the smallest distance first.

How this project builds the function from the env file is described in [Phase 4.1](Phase4_1_Chroma_Steps_report.md).

### BaseModel: validation at API boundaries

**BaseModel** (from Pydantic) is a base class that adds automatic validation, type conversion and serialization to Python data classes. In Phase 4, it is used to validate all HTTP requests entering the AI service routes before the handler runs.

**Purpose:** When untrusted data (a JSON request) arrives at an API route, BaseModel validates it against declared field types and constraints. Invalid requests are rejected with a 422 status code before any processing occurs.

**Example from Phase 4:**

```python
from pydantic import BaseModel

class EmbedRequest(BaseModel):
    owner_type: str                    # Required string
    doc_id: str                        # Required string
    version: int                       # Required integer
    filename: str                      # Required string
    source_user_id: str | None = None  # Optional

# Valid request
req = EmbedRequest(owner_type="user", doc_id="D1", version=1, filename="doc.md")  # ✅

# Invalid request
req = EmbedRequest(owner_type="user", doc_id="D1", version="not-a-number", filename="doc.md")
# ❌ ValidationError: 'version' field requires an integer
```

**Example with constraints (Phase 4.3e):**

```python
from pydantic import BaseModel, Field

class EmbedRequest(BaseModel):
    chunk_size: int | None = Field(default=None, ge=1)      # ≥ 1 if provided
    chunk_overlap: int | None = Field(default=None, ge=0)   # ≥ 0 if provided
```

**Without BaseModel** (manual validation, error-prone):

```python
class EmbedRequest:  # No BaseModel inheritance
    def __init__(self, owner_type, doc_id, version, filename, source_user_id=None):
        # Manual validation (easy to forget or get wrong)
        if not isinstance(owner_type, str):
            raise ValueError("owner_type must be a string")
        if not isinstance(doc_id, str):
            raise ValueError("doc_id must be a string")
        if not isinstance(version, int):
            raise ValueError("version must be an integer")
        if not isinstance(filename, str):
            raise ValueError("filename must be a string")
        
        # Every validation has to be written and tested manually
        # Every error is a custom string
        # No automatic type conversion (string "1" stays string, not converted to int)
        
        self.owner_type = owner_type
        self.doc_id = doc_id
        self.version = version
        self.filename = filename
        self.source_user_id = source_user_id
```

**Why BaseModel is better:**
- ✅ Declarative: declare fields once, validation is automatic
- ✅ Consistent errors: all validation errors follow the same format and are automatically 422
- ✅ Type conversion: `'1'` (string) → `1` (int) automatically
- ✅ FastAPI integration: invalid requests return 422 without any handler code
- ✅ Self-documenting: field types and bounds are visible in the code

---

## Architecture Scope Overview (HLD)

### 1.1 AI module view

![Phase 4 AI module view](../assets/phase-4-report-ai-module.svg)

Arrows point from caller to callee. The routes call `EmbeddingService`. `deps.py` builds it. `EmbeddingService` calls the backend client, the parser (Phase 2), the chunker (Phase 3) and the store. The store calls `chroma_ops`, which opens the Chroma database. The embedding function from Phase 1B is given to `chroma_ops`. The orange bar marks the secret it needs, `EMBEDDING_API_KEY`.

| Module | Role |
|---|---|
| [api/routes_documents.py](../../AI/ai_service/api/routes_documents.py) | The four `/ai` routes; error codes 502 (backend), 422 (bad input) |
| [api/deps.py](../../AI/ai_service/api/deps.py) | `get_chroma_client`, `get_backend_client`, `get_embedding_service`; override points for tests |
| [vectorstore/service.py](../../AI/ai_service/vectorstore/service.py) | **`EmbeddingService`**: the wrapper. It does not store or chunk by itself. It runs fetch, parse, chunk, replace, verify, and picks the chunk strategy by file type |
| [backend_client.py](../../AI/ai_service/backend_client.py) | `BackendClient.get_file_content`: reads a file over HTTP as the owner |
| [vectorstore/store.py](../../AI/ai_service/vectorstore/store.py) | `UserDocumentStore`, `CoreKBStore`, `readable_stores`: ids, owner metadata, replace |
| [vectorstore/chroma_ops.py](../../AI/ai_service/vectorstore/chroma_ops.py) | One logged helper per Chroma call |
| [vectorstore/client.py](../../AI/ai_service/vectorstore/client.py) | `connect()`: `chromadb.PersistentClient(path)` |
| Chroma database | The folder `AI/data/chroma`, tenant `default_tenant`, database `default_database` |

`EmbeddingService` takes every collaborator as a constructor argument (backend client, parser, chunker, embedding function). Tests replace each one with a fake.

### 1.2 Creating the Chroma database and collections

![Activity diagram: creating the Chroma database and collections](../assets/phase-4-system-sequence-create-chroma.svg)

Nothing creates the database at install or start-up. It is created by the first request that needs a Chroma client.

| What is created | When | By |
|---|---|---|
| Database folder `AI/data/chroma` | First request that needs a client | `get_chroma_client()` calls `connect()` |
| User workspace `user_<id>` | First embed for that user | `UserDocumentStore`, then `get_or_create_collection` |
| Core KB `core_kb` | First embed with `owner_type=core` | `CoreKBStore`, then `get_or_create_collection` |

- **Entry point.** Both collections are created on the `POST /ai/documents/embed` path. The user workspace flow starts at the backend approve-embedding route. The Core KB flow starts when a curator accepts a document (added in Phase 6).
- **`POST /ai/retrieve` is not an entry point.** It uses `get_collection`, so a search never creates a collection. A missing collection is skipped.
- **Created before the file is fetched.** If the fetch, parse or chunk step fails, an empty collection can remain.
- **Delete also creates.** `DELETE /ai/documents/{doc_id}` builds the same store, so it creates an empty collection if none exists (not drawn).

### 1.3 Embedding path

![Phase 4 embedding path](../assets/phase-4-system-sequence-embedding-doc.svg)

The diagram has three columns: frontend, backend and AI service. Green boxes carry a "Phase 4" pill. Grey boxes are earlier phases, drawn only for context. Every request carries the header `X-User-Id`.

| Step | From | To | What happens |
|---|---|---|---|
| 1 | Caller (a test or API client; no frontend change in this phase) | Backend `POST /api/files/{doc_id}/approve-embedding` | The owner approves a file |
| 2 | Backend (`AIClient.embed_document`) | AI `POST /ai/documents/embed` | Sends `owner_type`, `owner_id`, `doc_id`, `version`, `filename` |
| 3 | AI `BackendClient` | Backend `GET /api/files/{doc_id}/content` (a Phase 1A route, first used here) | Fetches the file bytes as the owner |
| 4 | `EmbeddingService` | Chroma store (`AI/data/chroma`) | Parses and chunks, then embeds and stores in `user_<id>` or `core_kb` |
| 5 | AI routes | Backend | Returns `{collection, doc_id, version, chunk_count}` |
| 6 | Backend | Caller | Returns `{doc_id, version, status, chunk_count}`; status is `embedded` or, on error, `failed` |

The three other AI routes (`DELETE /ai/documents/{doc_id}`, `GET /ai/collections`, `GET /ai/collections/{name}/items`) are drawn inside the "Document routes" box. They are not called by the backend in this phase.

### 1.4 Users, knowledge and collections

**Knowledge Isolation Principle.** A user may read only their own collection and the shared one. For how this is enforced, how it is tested and what it does not cover yet, see [Knowledge Isolation Principle in the Phase 4.2 report](Phase4_2_Stores_report.md#knowledge-isolation-principle).

![Phase 4 collection assignment](../assets/phase-4-report-collections.svg)

The diagram shows the tenant and database on top and three collections below: `user_alice`, `core_kb`, `user_bob`. Alice reads and writes `user_alice` and reads `core_kb`. Bob does the same with `user_bob`. There is **no arrow** from Alice to `user_bob`.

| Who / what | Collection | Namespace (collection name) | Owner metadata | Who can read |
|---|---|---|---|---|
| Alice's approved documents | `user_alice` | `user_alice` | `owner_type=user`, `owner_id=alice` | Alice only |
| Bob's approved documents | `user_bob` | `user_bob` | `owner_type=user`, `owner_id=bob` | Bob only |
| Shared company knowledge | `core_kb` | `core_kb` | `owner_type=core`, `owner_id=""` | Every user |

**Rules:**
- **Collection name.** `user_<id>`. The user id must match `^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$` (3 to 40 characters). Anything else raises `ValueError`, so a name like `../bob` can never be built
- **Item id.** `doc_id:vN:index`, for example `docA:v1:2`. The version is part of the id, so version 1 and version 2 never collide
- **Replace.** Approving a new version deletes all chunks of the document and adds the new ones

### Logging

New event names (all are plain `event=<name>` lines):

| Event | Emitted by | Meaning |
|---|---|---|
| `chroma.connected` | `connect` | A client was opened (path or in memory) |
| `collection.created` / `opened` / `listed` / `deleted` / `inspected` / `queried` | `chroma_ops` | One Chroma collection call |
| `items.added` / `got` / `updated` / `upserted` / `deleted` | `chroma_ops` | One Chroma item call |
| `embedding.started` | `EmbeddingService` | A document embed began |
| `embedding.chunked` | `EmbeddingService` | Strategy, chunk count, `chunk_size`, `chunk_overlap` |
| `embedding.deleted` | store | Old chunks removed (`removed=0` for the first version) |
| `embedding.added` | store | New chunks stored |
| `embedding.verified` | `EmbeddingService` | The document was read back: count, versions, ids |
| `backend.file_fetched` / `file_fetch_failed` / `unreachable` | `BackendClient` | File fetch result |
| `embedding.requested` / `embedding.failed` | backend `AIClient` | Backend asked the AI service / it failed |
| `file.embedding_approved` / `file.embedded` / `file.embedding_failed` | backend route | Approve flow and its result |

Logs show names and counts, never text or keys.

---

## Subphases and Implementation Status

| Subphase | Tasks | What | Report | Status |
|---|---|---|---|---|
| 4.1 Chroma step by step | TASK-M1-P4-01 to 09 | Install, connect, create collection, persist, inspect, add, update, query, filter; the embedding function from the env file | [Phase4_1_Chroma_Steps_report.md](Phase4_1_Chroma_Steps_report.md) | Done, 25 tests pass |
| 4.2 Stores | TASK-M1-P4-10 to 13 | `UserDocumentStore`, replace, `CoreKBStore`, `readable_stores`, isolation | [Phase4_2_Stores_report.md](Phase4_2_Stores_report.md) | Done, 15 tests pass; one flaky failure open |
| 4.3a BackendClient | TASK-M1-P4-14 | Fetch file bytes from the backend | [Phase4_3_Embedding_Service_report.md](Phase4_3_Embedding_Service_report.md) | Done |
| 4.3b EmbeddingService and routes | TASK-M1-P4-15, 16, 20 | The wrapper, the `/ai` routes, the live test | same | Done |
| 4.3c Backend side | TASK-M1-P4-17, 18 | `AIClient.embed_document`, approve-embedding route | same | Done |
| 4.3d | TASK-M1-P4-19 | Log-sequence integration test | not described | Done, 1 test passes |
| 4.3e Chunk size | TASK-M1-P4-21, 22, 23 | Optional `chunk_size` / `chunk_overlap`, tests on stored chunks | same | Done |

---

## Objectives Achieved

- A user's file can be approved and ends up as chunks in `user_<id>`, with owner metadata on every chunk
- Approving a new version replaces the old chunks. A shorter new version leaves no stale chunks
- A user's search stores are only their own collection and `core_kb`
- The AI service reads files only through the backend API, as the owner
- Chunk size and overlap can be chosen per request; invalid values give 422
- All tests run offline. One live test with the real embedding gateway passed

## Key Architectural Principles

- **One collection per user**, named from the user id by a fixed rule. The name is the namespace
- **Derived names.** The caller never types a collection name for a store; it is built from the id
- **Replace is delete then add, not upsert.** A new version may have fewer chunks. Upsert would leave the extra old ones
- **Fetch, parse and chunk before delete.** If any of them fails, the old version stays searchable
- **The backend never imports AI code.** It calls the AI service over HTTP (checked: no `ai_service` import in `backend/app`)
- **The AI service reads files only through the backend API** (`BackendClient`), never from the backend's folders
- **Everything is injectable** (backend client, parser, chunker, embedding function), so tests need no network

---

## Known Limitations

Each point was checked against the code.

- **Deleting a file does not remove its vectors.** `files/service.py` `delete` removes the file, its archive and the database row. It never calls `DELETE /ai/documents/{doc_id}`. The chunks stay in `user_<id>`
- **Replace is not atomic.** It is delete then add, with no rollback. If the add fails after the delete (for example an embedding error), the old version is already gone
- **Embedding is synchronous.** The backend waits for the AI service. `AIClient` has a 60 s timeout. A large file or a slow gateway can hit it, and the status becomes `failed`
- **The backend does not pass `chunk_size` / `chunk_overlap`.** `AIClient.embed_document` sends only five fields (no chunk parameters), so the approve route always uses the strategy defaults. Only a direct call to the AI route can set them
- **`core_kb` embedding via the backend is Phase 6.** The AI route accepts `owner_type=core`, but the backend always sends `user`
- **No live-URL embedding.** Only stored files are fetched
- **Switching `EMBEDDING_MODEL` needs re-embedding** of all stored chunks. Nothing in the code detects a mismatch
- **`readable_stores` is not used by production code yet.** Phase 5 will query Chroma with its own dependencies, so the isolation rule has to be applied there too
- **Short documents give one chunk with the default sizes** (1000 characters). Retrieval is then as coarse as whole-document search. Chunk counts: `greenhouse-policy-v1.md` gives 1 chunk by default, 4 with `chunk_size=200`, 11 with `chunk_size=100`
- **No authentication inside the store, and no write guard on `core_kb`.** The store trusts the `user_id` it is given
- **Open issue: one flaky failure.** In four separate runs of `test_p4_13_isolation.py` alone, one run failed in `test_both_users_read_core_kb` with `chromadb.errors.InternalError: Error creating hnsw segment reader: Nothing found on disk`. The next three runs passed. The cause is **not known**. It did not happen in the runs for this report, but it is not fixed (see [Phase 4.2](Phase4_2_Stores_report.md))
- **The manual check is not done.** `AI/data/chroma` does not exist on this machine yet. Installing `chromadb` does not create it: `connect()` makes the folder (`mkdir`) on the first real request, through `get_chroma_client()`. Every test uses a temporary folder, so no run has created it. A run of the real service against the folder (`GET /ai/collections`) was not done. The matching item in the plan's "done when" list is unticked

---

## Test Coverage Summary

Run on 2026-12-27.

**AI service, offline** (from `AI-Harness\AI`):

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts -k p4 -q
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

**Backend** (from `AI-Harness\backend`):

```powershell
..\.venv\Scripts\python -m pytest tests\test_ai_client_embed.py tests\test_approve_embedding.py -q
..\.venv\Scripts\python -m pytest tests\test_isolation.py -q
```

**Integration** (from `AI-Harness\integration_tests`):

```powershell
..\.venv\Scripts\python -m pytest test_p4_embedding_flow.py -q
```

**Live** (from `AI-Harness\AI`; needs `LLM_BASE_URL` and `EMBEDDING_API_KEY` in `AI-Harness\.env`):

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_20_live_embedding.py -m live -q
```

| Subphase | Test files | Tests | Result |
|---|---|---|---|
| 4.1 | `test_p4_01` to `test_p4_09` | 2+3+2+2+2+3+3+2+6 = 25 | all pass |
| 4.2 | `test_p4_10` to `test_p4_13` | 4+4+3+4 = 15 | all pass |
| 4.3 AI | `test_p4_14`, `15`, `16`, `21`, `22`, `23` | 3+5+2+6+7+10 = 33 | all pass |
| **AI offline total** | | **73** | matches `-k p4` |
| 4.3 backend | `test_ai_client_embed.py`, `test_approve_embedding.py` | 2+3 = 5 | all pass |
| Backend isolation | `test_isolation.py` | 1 | pass |
| 4.3d | `test_p4_embedding_flow.py` | 1 | pass |
| 4.3b live | `test_p4_20_live_embedding.py` | 1 | pass (real gateway) |

---

## Phase 4 "done when" status

From section 8 of [phase-4-chroma-vector-store.md](../planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md). The boxes in the plan file are not ticked; this is the real status.

- [x] AI offline tests pass: 73 selected by `-k p4`, all pass (printed output was not compared line by line with the plan samples)
- [x] Backend tests pass (5 embedding tests and `test_isolation.py`); the backend imports no AI package
- [x] Integration test `test_p4_embedding_flow.py` passes (1 test; the log text was not compared line by line here)
- [x] Live test passes with the real gateway
- [x] Chunk-size tests P4-21 to 23 pass; counts 1 / 4 / 11 match the plan table
- [x] Isolation test P4-13 passes (but see the flaky failure above)
- [ ] `AI/data/chroma/` exists after a manual run and `GET /ai/collections` lists the collections: the folder does not exist on this machine, so this was not done. The git-ignore rule for it does work (`git check-ignore` confirms)
- [x] One commit per task, each subject ending in `[TASK-M1-P4-nn]` (25 numbered task commits; P4-15 has a planning commit and a code commit)

---

## Outputs for Later Phases

**Phase 5 (query and search)** can use:
- Collections `user_<id>` and `core_kb`, filled by the approve flow
- `readable_stores(client, user_id)` to decide what a user may search, and `UserDocumentStore.query` / `chroma_ops.query` for similarity search with distance
- Metadata filters with `where_all`, and the metadata keys above for citations (`source`, `section`, `page`, `chunk_index`)
- Chunk ids `doc_id:vN:index`, to join with BM25 results

**Phase 6 (curator and core KB)** can use:
- `EmbeddingService.store_for("core", ...)` and the AI route with `owner_type=core`
- The injectable `BackendClient` (it accepts any object with `.request`, such as a FastAPI `TestClient`)
- `CoreKBStore`, which has no write guard yet

## Commits

From `git log --oneline --grep "TASK-M1-P4"`.

**Planning**
- `f2266d5` docs(planning): choose chunk strategy by file type in phase 4 [TASK-M1-P4-15]
- `2bb3565` docs(planning): document configurable chunk size and real chunk counts [TASK-M1-P4-24]

**4.1**
- `52e322b` P4-01 verify chromadb 1.x is installed
- `14c68c1` P4-02 connect to chroma on disk or memory
- `573ee1a` P4-03 create cosine collections
- `bb90e95` P4-04 list, reopen and delete collections
- `037c080` P4-05 inspect items with get and peek
- `9b377fc` P4-06 add items with metadata
- `bcc0ab2` P4-07 update, upsert and delete items
- `c0f3dfa` P4-08 query collections by similarity
- `f57c11e` P4-09 filter queries by metadata

**4.2**
- `0c35e6c` P4-10 add UserDocumentStore
- `507db23` P4-11 replace document versions in store
- `388c51a` P4-12 add core KB store and readable stores
- `d86f9b2` P4-13 prove cross-user store isolation

**4.3**
- `319a28c` P4-14 add backend client to fetch file content
- `bea9526` P4-15 add embedding service
- `386e340` P4-16 add document embed and collection routes
- `f89794d` P4-17 add ai_client embed_document call
- `4599a69` P4-18 add approve-embedding route
- `972539c` P4-19 show upload-approve-embed log flow (4.3d, log-sequence integration test)
- `142fbee` P4-20 add live embedding test
- `7e10c0f` P4-21 forward chunk size and overlap to chunker
- `a55b54a` P4-22 accept chunk size and overlap in embed request
- `364d43e` P4-23 check stored chunks for size, overlap and order

**Reports**
- `de55f1e` TASK-M1-P4-REPORT-PLAN, `913e40c` TASK-M1-P4-REPORT-SVG, `58fb3ca` TASK-M1-P4-REPORT-41, `cc08fbc` TASK-M1-P4-REPORT-42, `abc1da9` TASK-M1-P4-REPORT-43
- This report: TASK-M1-P4-REPORT-OVERALL

## Status

Phase 4 is implemented and tested. All 73 offline AI tests, 6 backend tests, the integration test and the live test pass. Open items: the flaky isolation failure seen once (cause unknown), deleting a file does not delete its vectors, replace is not atomic, and the manual run against `AI/data/chroma` was not done.
