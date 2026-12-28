# Phase 4.2 — Per-User and Core-KB Stores (Implementation Report)

## Introduction

This report covers the classes that sit on top of the Chroma helpers from 4.1. They give each user a private collection, give the company one shared collection, and make sure a user only reads their own data plus the shared data.

**Tasks Covered:**
- **TASK-M1-P4-10** — `UserDocumentStore`: create, add, inspect, retrieve (`ai_service/vectorstore/store.py`)
- **TASK-M1-P4-11** — update, delete and replace a document version
- **TASK-M1-P4-12** — `query`, `CoreKBStore` and `readable_stores`
- **TASK-M1-P4-13** — cross-user isolation test

**Key Implementation Details:**
- One store object wraps one Chroma collection. The collection name is derived from the user id, so a store cannot point at another user's data
- Every chunk gets an id `doc_id:vN:index` and a fixed set of metadata keys
- `replace_document` deletes the old version and then adds the new one
- `CoreKBStore` is the same class with a fixed name (`core_kb`) and owner type `core`
- `readable_stores(client, user_id)` returns the only two stores a user may search: `user_<id>` and `core_kb`

## Knowledge Isolation Principle

**The rule:** a user can read their own documents and the shared Core KB, and nothing else. Another user's documents must never appear in search results or in an answer built from them.

| Reader | `user_alice` | `user_bob` | `core_kb` |
|---|---|---|---|
| Alice | yes | **no** | yes |
| Bob | **no** | yes | yes |

**Why it matters.** Retrieved chunks are shown to the user as sources and put into the model's prompt. A chunk from the wrong owner is therefore a data leak, even if the answer only paraphrases it.

**How it is enforced:**

1. **One collection per owner.** Each user's chunks live in `user_<id>`, shared chunks in `core_kb`. A query runs against one collection and cannot return items from another. This is the main protection.
2. **The name is derived, never passed in.** `user_collection_name` builds it from a validated user id, so a value such as `../bob` is rejected.
3. **The search scope is a fixed list of two.** Retrieval (Phase 5) uses `scope_collections` ([scope.py](../../AI/ai_service/retrieval/scope.py)) to list the user's collection and `core_kb`. It uses `get_collection` so that a search never creates a collection.
4. **Owner tags on every chunk.** `owner_type` and `owner_id` are written by the store and cannot be changed through `update_chunk`. They are a record of ownership, not the barrier itself.

A `where` filter alone would be weaker: one missing or wrong filter in the search code would expose every user's chunks.

**Proof:** `test_p4_13_isolation.py` searches as Alice with words from Bob's document and gets nothing of Bob's, checks the reverse, and checks that both can read `core_kb`. The code is explained in [How Knowledge Isolation is implemented](#how-knowledge-isolation-is-implemented).

**What the principle does not cover yet:**

- **The user id is trusted.** The store and `POST /ai/retrieve` accept the `user_id` they are given. The backend identifies users by the `X-User-Id` header only, with no password or token.
- **`GET /ai/collections/{name}/items` has no owner check.** Anyone who can reach the AI service can read any collection by name, including another user's.
- **Writing is not restricted.** Nothing in the store limits who may change `core_kb`.

## High-Level Architecture

The full design (what Chroma is, the hierarchy, the three HLD diagrams) is in [Phase4_Overall_report.md](Phase4_Overall_report.md). This report only details the store layer.

The diagram below shows what this phase created, the purpose of each item, and how it connects to code from other phases.

![Phase 4.2 store layer](../assets/phase-4-report-stores.svg)

Which collection each user reads and writes:

![Phase 4 collection assignment](../assets/phase-4-report-collections.svg)

| Collection | Class | `owner_type` | `owner_id` | Who writes | Who reads |
|---|---|---|---|---|---|
| `user_<id>` (e.g. `user_alice`) | `UserDocumentStore` | `user` | the user id | that user's uploads | that user only |
| `core_kb` | `CoreKBStore` | `core` | `""` (empty) | admin or system loading the shared knowledge | every user |

**Collection name.** `user_collection_name` builds `user_<id>`. The id must match this regex:

```
^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$
```

That means 3 to 40 characters, lowercase letters, digits, `_` and `-`, starting and ending with a letter or digit. Chroma needs names that start and end with a letter or digit. Anything else raises `ValueError`.

**Chunk id.** `chunk_id(doc_id, version, index)` gives `doc_id:vN:index`, for example `docA:v1:2`. The version is part of the id, so version 1 and version 2 never collide.

**Metadata the store adds to every chunk:**

| Key | Value |
|---|---|
| `chunk_index` | position of the chunk in the whole document, `0..n-1` |
| `doc_id` | the document id |
| `version` | the version number |
| `owner_type` | `user` or `core` |
| `owner_id` | the user id, or `""` for the core KB |

Two more rules in `_metadata`:
- Metadata that is not a string, int, float or bool is **dropped** (Chroma metadata must be scalar). A list, or `None`, never reaches Chroma
- `chunk_index` is **renumbered** by the store. Chunks from the chunker may restart at 0 on every page. The store overwrites the key so the index runs 0 to n-1 across the whole document

## Limitations

These are verified against the code and the tests.

- **Replace is not atomic.** `replace_document` calls `delete_document` and then `add_chunks`, with no try/except and no rollback. If `add_chunks` fails after the delete (for example an embedding error), the old version is already gone and the document has no chunks. The caller must retry the add. If `chunks` is empty, `add_chunks` returns `[]`, so replace with an empty list simply deletes the document
- **Test splitter is not the real chunker.** The tests use `md_sections` from `conftest.py`: one chunk per `## ` section. It keeps the 4.2 tests independent of Phase 3. Real uploads are cut by the Phase 3 strategies, so real chunk counts and metadata differ
- **User id is restricted.** Ids must match the regex above. An id with an uppercase letter, a dot, a slash, a trailing `_`, or fewer than 3 or more than 40 characters is rejected. A real user id from the backend must be mapped to this form before it reaches the store
- **No authentication in the store.** The store trusts the `user_id` it is given. Isolation comes only from the derived collection name and from search using just two collections. If the caller passes the wrong user id, the store happily opens that user's collection
- **No write guard on `core_kb`.** `CoreKBStore` has the same `add_chunks`, `delete_document` and `replace_document` as a user store. Nothing in the store limits who may call them
- **`update_chunk` ignores ownership keys.** A caller cannot change `owner_type` or `owner_id` through `update_chunk`: they are forced back to the store's own values. It raises `KeyError` for an unknown id
- **A flaky failure was seen once.** In four separate runs of `test_p4_13_isolation.py` alone, one run failed in `test_both_users_read_core_kb` with `chromadb.errors.InternalError: Error creating hnsw segment reader: Nothing found on disk`. The next three runs, and the run of all four files together, passed. The cause was not investigated

## Detailed Design

### 1. Test — 2.1

Run from `AI-Harness/AI` in PowerShell:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_10_user_store.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_11_store_replace.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_12_core_kb.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_13_isolation.py -s -v
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

**Test setup** ([conftest.py](../../AI/tests/test-scripts/conftest.py), Phase 4 section):
- `chroma_client`: a fresh on-disk Chroma folder per test, under pytest's `tmp_path`. `EphemeralClient` is not used because it shares data across a process
- `fake_ef`: `FakeEmbeddingFunction`, so no network call or API key is needed. See the [Phase 4.1 report, Test set-up](Phase4_1_Chroma_Steps_report.md#test-set-up) for how the fixture and the fake work, and the [Phase 0 plan, section 3.8](../planning/AI_lvl2/milestone_1/phase-0-architecture-environment.md#38-test-fakes-owned-by-p1b-file-aiaillmfakespy) for the definition of the test fakes
- `md_chunks(path)`: the test splitter `md_sections`. It cuts a markdown file at every `## ` heading and sets the `section` metadata

**Test data** (fictional files in [test-assets/p4-vectorstore](../../AI/tests/test-assets/p4-vectorstore)):

| File | Owner | Chunks from `md_sections` | Content |
|---|---|---|---|
| `alice/greenhouse-policy-v1.md` | alice | 4 (title + 3 sections) | watering 06:30, Hydra-7 sensor, manager Orin Castellano |
| `alice/greenhouse-policy-v2.md` | alice | 4 | watering 05:15, Hydra-9 sensor, manager Petra Vlasic |
| `bob/harbor-ferry-schedule.md` | bob | 4 | MV Quillon ferry, Pier 9, captain Ysolde Marrick |
| `core-kb/tessellate-holidays.md` | core | 3 | Founders' Day 14 March, Lantern Week |

Each file has unique made-up facts (Hydra-7, Quillon, Founders' Day), so a test can search for a fact and know which owner it must come from.

**What each test proves:**

| Test | Proves |
|---|---|
| `test_collection_name_rules` | `alice` becomes `user_alice`. `""`, `ab`, `Alice`, `bob_`, `../bob`, `alice;bob` and a 41-character id all raise `ValueError` |
| `test_create_add_inspect_retrieve` | A new store is empty. Adding 4 chunks gives ids `docA:v1:0..3`, correct metadata, and `list_documents` shows one document with 4 chunks |
| `test_chunk_index_renumbered_across_pages` | Chunks that restart their index per page get ids and `chunk_index` 0 to 3 |
| `test_non_scalar_metadata_is_dropped` | A list and a `None` in metadata are removed. A string is kept |
| `test_replace_removes_v1_and_adds_v2` | Replace returns `removed=4, added=4`. Only version 2 remains. Old facts (`06:30`, `Orin Castellano`) are gone. The delete log line comes before the add log line |
| `test_replace_with_fewer_chunks_leaves_no_stale_chunks` | Replacing 4 chunks with 2 leaves exactly 2 |
| `test_update_chunk_keeps_ownership` | Changing `owner_id` to `bob` through `update_chunk` has no effect. An unknown id raises `KeyError` |
| `test_delete_document_and_drop` | Deleting a missing doc returns 0. Deleting `docA` returns 4. `drop()` removes the collection |
| `test_core_store_metadata` | The core store has name `core_kb`, 3 chunks, owner `('core', '')` |
| `test_query_user_store` | Searching for the soil moisture sensor returns `docA:v1:2` first, tagged `user_alice` |
| `test_readable_stores_for_alice` | Alice reads `['user_alice', 'core_kb']` in that order |
| `test_alice_never_sees_bob` | See below |
| `test_bob_never_sees_alice` | The same check from bob's side |
| `test_both_users_read_core_kb` | Both users find the `14 March` holiday chunk in `core_kb` |
| `test_store_cannot_target_another_collection` | A user id like `user_bob/../bob` raises `ValueError` |

**The isolation test.** The fixture `populated` puts alice's v1 document, bob's ferry document and the core holidays document into one Chroma folder. `search_as(client, "alice", ...)` asks every store in `readable_stores` for 10 results. The query text is all about bob's ferry (`MV Quillon ferry Pier 9 captain Ysolde Marrick fare crowns`). The test then checks:
- alice still gets hits (her own 4 chunks and the 3 core chunks), so the empty result is not the reason it passes
- every hit has `owner_id` in `{"alice", ""}` and a collection in `{user_alice, core_kb}`
- no returned document contains the word `Quillon`

Searching for bob's exact words returns nothing of bob's, because bob's collection is never queried for alice. The same is checked for bob with alice's `Hydra-7` facts.

### 2. Implementation steps

#### P4-10 — Create, add, inspect, retrieve

- **Constructor** `UserDocumentStore(client, user_id, embedding_function)`:
  - builds the collection name from the user id
  - opens it with `get_or_create_collection` (through `chroma_ops.open_collection` from 4.1)
  - is safe to call on every request
- **`add_chunks`**:
  - builds the chunk ids
  - drops non-scalar metadata
  - renumbers `chunk_index`
  - writes all chunks in one call
- **`get_document`** reads the chunks of one document, sorted by `chunk_index`
- **`list_documents`** groups the chunk metadata by `doc_id`
- **Proved by:**
  - `test_create_add_inspect_retrieve`
  - `test_chunk_index_renumbered_across_pages`
  - `test_non_scalar_metadata_is_dropped`

Key Chroma calls in [store.py](../../AI/ai_service/vectorstore/store.py):

```python
self.collection.add(ids=ids, documents=[c.page_content for c in chunks], metadatas=[...])
self.collection.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
```

- The `add` call passes no embeddings
- The collection's embedding function turns the documents into vectors

#### P4-11 — Update, delete, replace

- **`update_chunk`**:
  - checks that the id exists and raises `KeyError` if not, because Chroma ignores a missing id silently
  - merges the new metadata over the old
  - forces `owner_type` and `owner_id` back to the store's values
  - calls `chroma_ops.update_items`
- **`delete_document`**:
  - counts the chunks of the document
  - deletes them by filter
  - returns the count
- **`replace_document`** runs `delete_document`, then `add_chunks`

Why delete-then-add and not `upsert`:

- An upsert only overwrites ids that exist
- Version 2 can have **fewer** chunks than version 1, so upsert would leave the extra old chunks as stale data
- The version is part of the id (`docA:v2:0` is not `docA:v1:0`), so an upsert would not overwrite version 1 at all
- Deleting by `doc_id` removes every old chunk, whatever its version
- `test_replace_with_fewer_chunks_leaves_no_stale_chunks` proves it

Key Chroma call:

```python
self.collection.delete(where={"doc_id": doc_id})
```

- **Cost:** delete-then-add is not atomic (see Limitations)
- **Proved by:**
  - `test_replace_removes_v1_and_adds_v2`
  - `test_update_chunk_keeps_ownership`
  - `test_delete_document_and_drop`

#### P4-12 — Query, CoreKBStore, readable_stores

- **`query`**:
  - calls the `chroma_ops.query` helper
  - tags every hit with the collection name, so the caller knows where a chunk came from
  - returns hits as dicts with `id`, `document`, `metadata` and `distance`
  - uses cosine distance, so a smaller distance is a closer match
- **`CoreKBStore`** inherits everything from `UserDocumentStore` and changes only:
  - `owner_type` to `core`
  - `owner_id` to `""`
  - the collection name to `core_kb`
- **`readable_stores`**:
  - returns `[UserDocumentStore(user), CoreKBStore]`
  - states the store layer's rule for what a user may search (see [Knowledge Isolation Principle](#knowledge-isolation-principle) for how retrieval applies it)
- **Proved by** the three tests in `test_p4_12_core_kb.py`

Key call:

```python
hits = chroma_ops.query(self.collection, text, n_results=n_results, where=where)
```

#### How Knowledge Isolation is implemented

Built in tasks P4-10 to P4-12 and applied to search in Phase 5. It enforces the [Knowledge Isolation Principle](#knowledge-isolation-principle): a user reaches their own collection and `core_kb`, and nothing else.

By default, Chroma does not protect collections:

- It has no users or permissions in this setup
- Any code that holds the client can open and query any collection by name (proven in test `test_embed_list_items_delete`)

So the application has to enforce the rule itself:

- It limits **which collections a search can reach**
- It does not search everything and filter the results afterwards

Below are the four steps that do this. The code is in [store.py](../../AI/ai_service/vectorstore/store.py) unless noted.

**Step 1. Build the collection name from the user id.**

```python
USER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$")

def user_collection_name(user_id: str) -> str:
    if not USER_ID_RE.match(user_id or ""):
        raise ValueError(f"invalid user_id {user_id!r}")
    return f"user_{user_id}"
```

- The caller passes a user id, never a collection name
- The `user_` prefix means no user id can produce the name `core_kb`
- An id with `/`, `.` or `;` is rejected before Chroma is called

**Step 2. Bind each store to one collection.**

```python
self.name = user_collection_name(user_id)
self.collection = chroma_ops.open_collection(client, self.name, embedding_function)
```

- Every method (`add_chunks`, `query`, `delete_document` and the others) works on `self.collection`
- No method takes a collection name, so Alice's store cannot read or change `user_bob`
- `CoreKBStore` sets the fixed name `core_kb` instead

**Step 3. Search two collections only (Phase 5).** Retrieval builds its list of collections with `scope_collections` in [scope.py](../../AI/ai_service/retrieval/scope.py):

```python
wanted = [("user", user_id, user_collection_name(user_id)), ("core", "", CORE_KB_COLLECTION)]
for owner_type, owner_id, name in wanted:
    try:
        col = client.get_collection(name=name, embedding_function=embedding_function)
    except (ValueError, ChromaError):
        continue  # missing collection: skipped, never created
```

- Dense and sparse search receive only the collections returned here, so another user's collection is never queried
- The owner fields on each hit are set from the collection that produced it, not from stored metadata
- A `where` filter from the caller can only narrow the results inside these two collections

**Step 4. Protect the owner tags.**

```python
meta = {**current["metadatas"][0], **metadata,
        "owner_type": self.owner_type, "owner_id": self.owner_id}
```

- `_metadata` writes `owner_type` and `owner_id` after copying the chunk metadata, so a chunk cannot bring its own values
- `update_chunk` puts the store's values back after merging the caller's metadata

The gaps that remain are listed under [What the principle does not cover yet](#knowledge-isolation-principle).

## Code Breakdown

| Class / method | Purpose |
|---|---|
| `USER_ID_RE`, `CORE_KB_COLLECTION` | The id rule and the shared collection name |
| `user_collection_name(user_id)` | Validates the id, returns `user_<id>`, raises `ValueError` otherwise |
| `chunk_id(doc_id, version, index)` | Builds `doc_id:vN:index` |
| `UserDocumentStore.__init__` | Opens (or creates) the user's collection |
| `UserDocumentStore.info` | Name and chunk count |
| `UserDocumentStore._metadata` | Drops non-scalar keys, adds `chunk_index`, `doc_id`, `version`, `owner_type`, `owner_id` |
| `UserDocumentStore.add_chunks` | Writes a list of chunks, returns their ids |
| `UserDocumentStore.get_document` | Chunks of one document, ordered by `chunk_index` |
| `UserDocumentStore.list_documents` | One summary per document: source, versions, chunk count |
| `UserDocumentStore.update_chunk` | Change text or metadata of one chunk, keep ownership |
| `UserDocumentStore.delete_document` | Delete all chunks of a document, return the count |
| `UserDocumentStore.replace_document` | Delete the old chunks, add the new version |
| `UserDocumentStore.query` | Semantic search in this collection, hits tagged with the collection name |
| `UserDocumentStore.drop` | Delete the whole collection |
| `CoreKBStore` | Same API on the shared `core_kb` collection |
| `readable_stores(client, user_id)` | The user's store plus the core store |

## Test Coverage

| Test file | Tests | Result |
|---|---|---|
| `test_p4_10_user_store.py` | 4 | 4 passed |
| `test_p4_11_store_replace.py` | 4 | 4 passed |
| `test_p4_12_core_kb.py` | 3 | 3 passed |
| `test_p4_13_isolation.py` | 4 | 4 passed (one failed run seen once, see Limitations) |
| **Total** | **15** | **15 passed** |

All tests use the fake embedding function and a temporary on-disk Chroma. No network is needed.

## Integration with Other Phases

- **Phase 4.1:** the stores call `chroma_ops.open_collection`, `update_items`, `query` and `delete_collection`, and get the client from `vectorstore.client.connect`
- **Phase 3 (chunking):** the real chunks (`Document` with `source`, `section`, `page` and so on) are what `add_chunks` receives. Only scalar metadata is kept
- **Phase 4.3 (embedding service):** the embedding service (`vectorstore/service.py`) calls `replace_document` when a file is embedded. `readable_stores` is not called by any production code yet. See [Phase4_3_Embedding_Service_report.md](Phase4_3_Embedding_Service_report.md)
- **Phase 5 (query and answers):** retrieval builds collection names with `user_collection_name` and applies the isolation rule in `scope_collections`

## Commits

| Hash | Subject |
|---|---|
| `0c35e6c` | feat(vectorstore): add UserDocumentStore [TASK-M1-P4-10] |
| `507db23` | feat(vectorstore): replace document versions in store [TASK-M1-P4-11] |
| `388c51a` | feat(vectorstore): add core KB store and readable stores [TASK-M1-P4-12] |
| `d86f9b2` | test(vectorstore): prove cross-user store isolation [TASK-M1-P4-13] |

## Summary

Phase 4.2 adds the store layer. A user store maps one user to one collection (`user_<id>`). The core store is the shared collection `core_kb`. Chunk ids carry the document id, the version and the position. Metadata always has the owner. Replace deletes the whole old document and adds the new one, so a shorter version leaves nothing stale. The isolation tests prove that alice and bob never see each other's chunks. 15 tests pass. The known weak points are the non-atomic replace, no authentication inside the store, and one unexplained flaky failure of the isolation file.
