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

## High-Level Architecture

The full design (what Chroma is, the hierarchy, the three HLD diagrams) is in [Phase4_Overall_report.md](Phase4_Overall_report.md). This report only details the store layer.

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

## Expected Output

All results below are real runs of the four test files (`-s -v`, warnings trimmed).

**test_p4_10_user_store.py** — 4 passed

```
test_collection_name_rules PASSED
test_create_add_inspect_retrieve ids: ['docA:v1:0', 'docA:v1:1', 'docA:v1:2', 'docA:v1:3']
docA:v1:0 | (title) | Owner: alice. Fictional test document for Phase 4 (vector store). Version 1.
docA:v1:1 | ## Watering schedule | Each tomato bed receives 12 litres of water per cycle.
docA:v1:2 | ## Sensors | The Hydra-7 sensor reports every 20 minutes.
docA:v1:3 | ## Responsible people | Valve faults are reported to Orin Castellano before 09:00.
documents: [{'doc_id': 'docA', 'source': 'greenhouse-policy-v1.md', 'versions': [1], 'chunks': 4}]
PASSED
test_chunk_index_renumbered_across_pages ids: ['docP:v1:0', 'docP:v1:1', 'docP:v1:2', 'docP:v1:3']
PASSED
test_non_scalar_metadata_is_dropped PASSED
============================== 4 passed in 2.87s ==============================
```

**test_p4_11_store_replace.py** — 4 passed

```
test_replace_removes_v1_and_adds_v2 result: {'removed': 4, 'added': 4, 'ids': ['docA:v2:0', 'docA:v2:1', 'docA:v2:2', 'docA:v2:3']}
versions: [2] | watering: The Lumen Greenhouse waters the tomato beds every day at 05:15.
PASSED
test_replace_with_fewer_chunks_leaves_no_stale_chunks PASSED
test_update_chunk_keeps_ownership PASSED
test_delete_document_and_drop PASSED
============================== 4 passed in 3.24s ==============================
```

**test_p4_12_core_kb.py** — 3 passed

```
test_core_store_metadata core: {'name': 'core_kb', 'count': 3} | owner: ('core', '')
PASSED
test_query_user_store 0.631 | user_alice | docA:v1:2 | ## Sensors
0.864 | user_alice | docA:v1:3 | ## Responsible people
PASSED
test_readable_stores_for_alice alice reads: ['user_alice', 'core_kb']
PASSED
============================== 3 passed in 2.98s ==============================
```

**test_p4_13_isolation.py** — 4 passed

```
test_alice_never_sees_bob alice -> user_alice docA:v1:3 alice
alice -> user_alice docA:v1:0 alice
alice -> user_alice docA:v1:1 alice
alice -> user_alice docA:v1:2 alice
alice -> core_kb coreH:v1:0 (core)
alice -> core_kb coreH:v1:1 (core)
alice -> core_kb coreH:v1:2 (core)
PASSED
test_bob_never_sees_alice PASSED
test_both_users_read_core_kb alice core top: ['coreH:v1:0', 'coreH:v1:1', 'coreH:v1:2']
bob core top: ['coreH:v1:0', 'coreH:v1:1', 'coreH:v1:2']
PASSED
test_store_cannot_target_another_collection PASSED
============================== 4 passed in 3.31s ==============================
```

**All four files together:** `15 passed in 4.22s`.

Notes on the numbers: the distances `0.631` and `0.864` come from the fake embedding function used in tests (see Detailed Design), so only their order matters, not their size. The order of the alice hits in the isolation test is not meaningful for the same reason.

## Limitations

These are verified against the code and the tests.

- **Replace is not atomic.** `replace_document` calls `delete_document` and then `add_chunks`, with no try/except and no rollback. If `add_chunks` fails after the delete (for example an embedding error), the old version is already gone and the document has no chunks. The caller must retry the add. If `chunks` is empty, `add_chunks` returns `[]`, so replace with an empty list simply deletes the document
- **Test splitter is not the real chunker.** The tests use `md_sections` from `conftest.py`: one chunk per `## ` section. It keeps the 4.2 tests independent of Phase 3. Real uploads are cut by the Phase 3 strategies, so real chunk counts and metadata differ
- **User id is restricted.** Ids must match the regex above. An id with an uppercase letter, a dot, a slash, a trailing `_`, or fewer than 3 or more than 40 characters is rejected. A real user id from the backend must be mapped to this form before it reaches the store
- **No authentication in the store.** The store trusts the `user_id` it is given. Isolation comes only from the derived collection name and from `readable_stores` returning just two collections. If the caller passes the wrong user id, the store happily opens that user's collection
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

All four together:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_10_user_store.py tests\test-scripts\test_p4_11_store_replace.py tests\test-scripts\test_p4_12_core_kb.py tests\test-scripts\test_p4_13_isolation.py -q
```

Expected: `15 passed`. The real output is in the Expected Output section.

**Test setup** ([conftest.py](../../AI/tests/test-scripts/conftest.py), Phase 4 section):
- `chroma_client`: a fresh on-disk Chroma folder per test, under pytest's `tmp_path`. `EphemeralClient` is not used because it shares data across a process
- `fake_ef`: `FakeEmbeddingFunction`, so no network call or API key is needed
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

`UserDocumentStore(client, user_id, embedding_function)` builds the collection name and opens the collection with `get_or_create_collection` (through `chroma_ops.open_collection` from 4.1). It is safe to construct on every request. `add_chunks` builds the ids, drops non-scalar metadata, renumbers `chunk_index`, and writes all chunks in one call. `get_document` reads back the chunks of one document sorted by `chunk_index`. `list_documents` groups the chunk metadata by `doc_id`. Proved by `test_create_add_inspect_retrieve`, `test_chunk_index_renumbered_across_pages` and `test_non_scalar_metadata_is_dropped`.

Key Chroma calls in [store.py](../../AI/ai_service/vectorstore/store.py):

```python
self.collection.add(ids=ids, documents=[c.page_content for c in chunks], metadatas=[...])
self.collection.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
```

The `add` call does not pass embeddings. The collection's embedding function turns the documents into vectors.

#### P4-11 — Update, delete, replace

`update_chunk` checks that the id exists, merges new metadata over the old, forces `owner_type` and `owner_id` back to the store's values, and calls `chroma_ops.update_items`. Chroma ignores a missing id silently, so the store checks first and raises `KeyError`. `delete_document` counts the chunks of the document, deletes them by filter, and returns the count. `replace_document` runs `delete_document` and then `add_chunks`.

Why delete-then-add and not `upsert`: an upsert only overwrites ids that exist. Version 2 can have **fewer** chunks than version 1. Upsert would leave the extra old chunks in the collection as stale data. Also, the version is part of the id (`docA:v2:0` is not `docA:v1:0`), so an upsert would not overwrite version 1 at all. Deleting by `doc_id` removes every old chunk, whatever its version. `test_replace_with_fewer_chunks_leaves_no_stale_chunks` proves it.

Key Chroma call:

```python
self.collection.delete(where={"doc_id": doc_id})
```

The cost of delete-then-add is that it is not atomic (see Limitations). Proved by `test_replace_removes_v1_and_adds_v2`, `test_update_chunk_keeps_ownership` and `test_delete_document_and_drop`.

#### P4-12 — Query, CoreKBStore, readable_stores

`query` calls the `chroma_ops.query` helper and tags every hit with the collection name, so the caller knows where a chunk came from. A hit is a dict with `id`, `document`, `metadata` and `distance`. A smaller distance means a closer match (the collections use the cosine space). `CoreKBStore` inherits everything from `UserDocumentStore`. It only changes `owner_type` to `core`, `owner_id` to `""` and the name to `core_kb`. `readable_stores` returns `[UserDocumentStore(user), CoreKBStore]`. This is the one place that decides what a user may search. Proved by the three tests in `test_p4_12_core_kb.py`.

Key call:

```python
hits = chroma_ops.query(self.collection, text, n_results=n_results, where=where)
```

#### P4-13 — Cross-user isolation

No new production code. The task adds the tests in `test_p4_13_isolation.py`. They show that the design from P4-10 and P4-12 holds: a user's name maps to one collection, and the search layer only receives `readable_stores`. The tests cover both directions (alice to bob, bob to alice), the shared core KB, and an attempt to inject a path into the user id.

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
- **Later phases (query and answers):** retrieval is expected to read through `readable_stores`, so the isolation rule is applied in one place (not wired yet in this phase)

## Commits

| Hash | Subject |
|---|---|
| `0c35e6c` | feat(vectorstore): add UserDocumentStore [TASK-M1-P4-10] |
| `507db23` | feat(vectorstore): replace document versions in store [TASK-M1-P4-11] |
| `388c51a` | feat(vectorstore): add core KB store and readable stores [TASK-M1-P4-12] |
| `d86f9b2` | test(vectorstore): prove cross-user store isolation [TASK-M1-P4-13] |

## Summary

Phase 4.2 adds the store layer. A user store maps one user to one collection (`user_<id>`). The core store is the shared collection `core_kb`. Chunk ids carry the document id, the version and the position. Metadata always has the owner. Replace deletes the whole old document and adds the new one, so a shorter version leaves nothing stale. `readable_stores` is the single rule for what a user may read, and the isolation tests prove that alice and bob never see each other's chunks. 15 tests pass. The known weak points are the non-atomic replace, no authentication inside the store, and one unexplained flaky failure of the isolation file.
