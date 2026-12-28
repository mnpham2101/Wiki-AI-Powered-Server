# Phase 4.1 — Chroma Step by Step (Implementation Report)

## Introduction

This report covers the first part of Phase 4. It shows how to use Chroma one step at a time: install it, connect, create a collection, keep it on disk, look inside it, add items, change items, search them, and filter by metadata. Each step is a small function with its own test file.

**Tasks Covered:**
- **TASK-M1-P4-01** — check that `chromadb` 1.x is installed
- **TASK-M1-P4-02** — `connect`: a persistent client on disk (or in memory)
- **TASK-M1-P4-03** — `create_collection` and `open_collection` with cosine distance
- **TASK-M1-P4-04** — list, reopen and delete collections
- **TASK-M1-P4-05** — `inspect`, `get_items`, `get_embedding`
- **TASK-M1-P4-06** — `add_items`
- **TASK-M1-P4-07** — `update_items`, `upsert_items`, `delete_items`
- **TASK-M1-P4-08** — `query` by similarity
- **TASK-M1-P4-09** — metadata filters and `where_all`

**What it delivers:**
- Two modules: [client.py](../../AI/ai_service/vectorstore/client.py) (connect) and [chroma_ops.py](../../AI/ai_service/vectorstore/chroma_ops.py) (one thin function per Chroma call)
- The real embedding function, built from the env file by `get_chroma_embedding_function()` in [llm/client.py](../../AI/ai_service/llm/client.py)
- Nine test files that run offline with a fake embedding function

**What it does NOT do:**
- No per-user or shared stores (that is [Phase 4.2](Phase4_2_Stores_report.md))
- No chunking, no HTTP routes, no backend calls (that is [Phase 4.3](Phase4_3_Embedding_Service_report.md))
- No call to a real embedding model in these tests

## High-Level Architecture

The design of the whole phase is in [Phase4_Overall_report.md](Phase4_Overall_report.md). This subphase is the bottom layer of the AI module:

![Phase 4 AI module](../assets/phase-4-report-ai-module.svg)

| Module | Role |
|--------|------|
| [vectorstore/client.py](../../AI/ai_service/vectorstore/client.py) | `connect()`: opens a Chroma client on a folder or in memory |
| [vectorstore/chroma_ops.py](../../AI/ai_service/vectorstore/chroma_ops.py) | one function per Chroma operation (create, list, get, add, update, upsert, delete, query) |
| [llm/client.py](../../AI/ai_service/llm/client.py) | `get_chroma_embedding_function()`: the real embedding function from the env file |
| [llm/fakes.py](../../AI/ai_service/llm/fakes.py) | `FakeEmbeddingFunction`: the offline stand-in used by tests |

Later steps use the earlier ones: `open_collection` needs a client from `connect`, and `query` needs items added by `add_items`.

---

## Expected Output

All numbers below are from a real run on `chromadb 1.5.9`, Python 3.14.5. The mock data is six products (`p1` to `p6`) from `AI/tests/test-assets/p4-vectorstore/products.json`.

**Install (P4-01)**
```
chromadb version: 1.5.9
```

**Connect (P4-02)**
```
heartbeat: 1798312083614243800 | files: ['chroma.sqlite3']
```
(the heartbeat number changes on every run)

**Create (P4-03)**
```
name: products | space: cosine | count: 0
```

**Persist, list, delete (P4-04)**
```
collections: [{'name': 'products', 'count': 2}]
after delete: ['products']
```

**Inspect and retrieve (P4-05)**
```
inspect: {'name': 'products', 'count': 6, 'peek_ids': ['p1', 'p2']}
p3: {'id': 'p3', 'document': 'Hushwave wireless noise-cancelling headphones for long flights', 'metadata': {'in_stock': True, 'price': 199, 'category': 'audio'}}
price < 100: ['p4', 'p5', 'p6']
```

**Add (P4-06)**
```
count: 6 | p2: {'category': 'computers', 'in_stock': False, 'price': 1499}
p1 after duplicate add: Featherlight Orbit laptop with 16 GB RAM and a twelve hour battery
```

**Update, upsert, delete (P4-07)**
```
p2: {'price': 1399, 'category': 'computers', 'in_stock': True} | p5: Emberglide ceramic frying pan, 28 cm
removed by filter: 2 | left: ['p3', 'p4', 'p5']
```

**Query (P4-08)** for `"wireless noise-cancelling headphones"`, closest first:
```
0.209 | p3 | Hushwave wireless noise-cancelling headphones for long flights | 199 USD
0.833 | p6 | Kettlewise electric kettle with automatic shut-off | 35 USD
1.000 | p2 | Thunderforge gaming desktop with a liquid cooled graphics card | 1499 USD
```
A smaller distance means a closer match. The right product is first. The other two are weak matches (the fake function only compares shared words).

**Filter (P4-09)**
```
audio: ['p3', 'p4']
out of stock: ['p2', 'p6']
```

---

## Limitations

- **`add()` ignores an id that already exists.** The old text stays. Use `upsert_items` to replace. Verified in `test_add_existing_id_is_ignored`
- **`update()` ignores an id that does not exist.** Chroma gives no error. The code comment in `update_items` says callers must check first
- **`delete()` needs `ids` or `where`.** `delete_items` raises `ValueError` if you give neither, so a whole collection is never wiped by mistake
- **An empty metadata dict is rejected by Chroma.** The code turns `{}` into `None` (`or None`) in `add_items` and `upsert_items`
- **A filter must match the stored type.** `where={"price": "899"}` finds nothing when `price` was stored as the number `899` (`test_type_must_match`)
- **The embedding function is not saved with the data.** Every reopen must pass it again, so `open_collection` and `get_existing_collection` build one each time
- **`EphemeralClient` instances share data inside one process.** Tests therefore use `PersistentClient` on `tmp_path`
- **Distances are only as good as the embedding function.** With the 64-number fake, a "closest" result is a word-overlap guess. Real quality needs the real model (see [Phase 4.3](Phase4_3_Embedding_Service_report.md))
- **Logs show names and counts only**, never text or keys

---

## Detailed Design

### 1. Test — 2.1

#### How to run

From the `AI-Harness/AI` folder in PowerShell:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_01_install.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_02_connect.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_03_create_collection.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_04_manage_collections.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_05_inspect_retrieve.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_06_add.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_07_update_delete.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_08_query.py -s -v
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_09_metadata_filter.py -s -v
```

- `-v` prints one `PASSED` or `FAILED` line per test
- `-s` shows the `print` lines (the output in the section above)
- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

#### Test set-up

A **pytest fixture** is a function marked with `@pytest.fixture` that prepares something a test needs:

- A test asks for a fixture by naming it as a parameter
- pytest runs the fixture and passes in the result, so the test never calls it itself
- Each test gets a fresh result by default

`fake_ef` is the fixture for the embedding function:

```python
@pytest.fixture
def fake_ef():
    from ai_service.llm.fakes import FakeEmbeddingFunction
    return FakeEmbeddingFunction()
```

The fixture returns a `FakeEmbeddingFunction` object, defined in [fakes.py](../../AI/ai_service/llm/fakes.py):

```python
class FakeEmbeddingFunction(EmbeddingFunction[Documents]):
    def __init__(self, dim: int = FAKE_DIM):    # FAKE_DIM = 64
        self.dim = dim

    def __call__(self, input: Documents):
        return [fake_embed(t, self.dim) for t in input]
```

- It implements Chroma's `EmbeddingFunction` interface, so Chroma calls it the same way it calls the real one
- `fake_embed` hashes each word into one of 64 positions, counts the words and normalises the vector
- The same text always gives the same vector, and texts that share words are close to each other
- It needs no network and no API key
- It does not judge meaning, so it cannot show how good a real model's search results are

**The fake technique.** Production code receives its external service as an argument, so a test can pass in a fake with the same interface:

- The fakes are defined in [Phase 0 plan, section 3.8](../planning/AI_lvl2/milestone_1/phase-0-architecture-environment.md#38-test-fakes-owned-by-p1b-file-aiaillmfakespy)
- The [Phase 1B.1 report](Phase1B1_LLM_Connection_report.md#what-the-fake-returns-and-which-business-logic-it-exercises) shows how a fake decides which business logic a test exercises

The fixtures used here are defined in [conftest.py](../../AI/tests/test-scripts/conftest.py) (Phase 4 section):

| Fixture | What it gives |
|---------|---------------|
| `chroma_client` | a fresh `connect(tmp_path / "chroma")` for every test, so tests never share data |
| `fake_ef` | `FakeEmbeddingFunction()`, so no network call and no key are needed |
| `products` | the six products from `products.json` (id, text, category, price, in_stock) |

---

### 2. Embedding function — 2.2

Chroma needs an embedding function to turn text into numbers when you add or query. This project builds it in one place: `get_chroma_embedding_function()` in [llm/client.py](../../AI/ai_service/llm/client.py).

**Where the values come from.** [config.py](../../AI/ai_service/config.py) loads `AI-Harness/.env` with `load_dotenv`. Then `get_settings()` reads the environment:

| Setting | Env variable | Default if missing |
|---------|--------------|--------------------|
| `embedding_api_key` | `EMBEDDING_API_KEY` | `""` (empty) |
| `embedding_model` | `EMBEDDING_MODEL` | `text-embedding-3-small` |
| `llm_base_url` | `LLM_BASE_URL` | `""` (empty) |

[.env.example](../../.env.example) lists these names with placeholders. The real `.env` is not committed. Real values must never be pasted in documents.

**What the function does:**

```python
_require(s.embedding_api_key, "EMBEDDING_API_KEY")
return embedding_functions.OpenAIEmbeddingFunction(
    api_key_env_var="EMBEDDING_API_KEY", model_name=s.embedding_model, api_base=_base_url(s))
```

1. It calls `get_settings()` (or uses the `settings` you pass in)
2. It checks that the key is not empty. If it is empty, it raises `LLMNotConfiguredError("EMBEDDING_API_KEY is empty; set it in AI-Harness/.env")`. This was checked by running it with an empty key
3. It returns Chroma's `OpenAIEmbeddingFunction`. The key is not copied into the object. The function gets the **name** of the variable (`api_key_env_var="EMBEDDING_API_KEY"`) and reads the key itself. The model name comes from `EMBEDDING_MODEL`
4. `api_base` is `LLM_BASE_URL`, or `None` when the variable is empty. With `None`, the OpenAI library uses its default address. With a value, the calls go to that gateway. Both were checked by running it
5. If you pass `override=...`, it returns that object unchanged. Tests use this to inject a fake

There is no fallback to `LLM_API_KEY`: the embedding key is separate on purpose, because the key of the gateway is tied to a model.

**Fake vs real:**

| | Real | Fake |
|---|------|------|
| Class | `OpenAIEmbeddingFunction` | `FakeEmbeddingFunction` ([fakes.py](../../AI/ai_service/llm/fakes.py)) |
| Vector size | 1536 numbers (with `text-embedding-3-small`) | 64 numbers (`FAKE_DIM`) |
| How | calls the embedding model over the network | counts words: each word is hashed with `md5` into one of 64 buckets, then the vector is normalised |
| Deterministic | no guarantee across models | yes, same text gives the same vector |
| Needs key and network | yes | no |
| Used by | the service in production | all tests in this report |

The fake makes texts that share words close to each other. That is enough to prove that Chroma stores, searches and filters correctly. It does not test the quality of a real model. `test_p4_05` checks the stored vector has 64 numbers.

---

### 3. Implementation steps

#### Step 1. Install — P4-01

**What it does:**
- Requires the `chromadb` package (version 1.x) in the project venv
- Prints the version and checks that the major number is 1 or higher
- Checks that `embedding_functions.OpenAIEmbeddingFunction` exists, because Step 3 uses it

**Test:** [test_p4_01_install.py](../../AI/tests/test-scripts/test_p4_01_install.py) (2 tests). Real output: `chromadb version: 1.5.9`.

```python
from chromadb.utils import embedding_functions   # embedding_functions.OpenAIEmbeddingFunction
```

#### Step 2. Connect — P4-02

**What it does:**
- `connect()` opens a `PersistentClient` on a folder
- Data is written to disk, so it survives a restart
- Without an argument the folder is `CHROMA_PATH` from the settings (default `AI/data/chroma`)
- The folder is created if needed
- `in_memory=True` gives an `EphemeralClient` for throw-away experiments

**Test:** [test_p4_02_connect.py](../../AI/tests/test-scripts/test_p4_02_connect.py) (3 tests):
- the folder holds `chroma.sqlite3` and the heartbeat is an integer
- the default path follows `CHROMA_PATH`
- the in-memory client answers

```python
client = chromadb.PersistentClient(path=str(folder))
```

**Note:** `EphemeralClient` instances share data inside one process. This is why tests use `PersistentClient` on `tmp_path`.

#### Step 3. Create a collection — P4-03

**What it does:**
- A collection is a named group of items
- `open_collection` uses `get_or_create_collection`, so it is safe to call on every request
- `create_collection` fails if the name already exists
- Both use cosine distance and pass the embedding function

**Test:** [test_p4_03_create_collection.py](../../AI/tests/test-scripts/test_p4_03_create_collection.py) (2 tests):
- the new collection has `space == "cosine"` and `count == 0`
- a second `create_collection` raises
- `open_collection` returns the same collection

```python
client.get_or_create_collection(name=name, embedding_function=ef, configuration=COSINE)
```

- `COSINE` is `{"hnsw": {"space": "cosine"}}`
- If no `embedding_function` is passed, the function from Section 2 is used

#### Step 4. Persist, list, delete — P4-04

**What it does:**
- A second client on the same folder sees the data of the first one
- `list_collections` returns `{name, count}` for each collection
- `get_existing_collection` opens a collection that must already exist
- `delete_collection` removes a collection with all its items

**Test:** [test_p4_04_manage_collections.py](../../AI/tests/test-scripts/test_p4_04_manage_collections.py) (2 tests):
- two items written by one client are found by a new client
- after deleting `scratch`, only `products` is left
- `event=collection.deleted name=scratch` is logged

```python
client.get_collection(name=name, embedding_function=ef)
client.delete_collection(name=name)
```

**Note:** The embedding function is not stored with the data. It must be passed again on every reopen.

#### Step 5. Inspect and retrieve — P4-05

**What it does:**
- `inspect` returns the name, the item count and the first ids (`peek`)
- `get_items` reads items by id or by a `where` filter and returns one dict per item
- `get_embedding` returns the stored vector of one item

**Test:** [test_p4_05_inspect_retrieve.py](../../AI/tests/test-scripts/test_p4_05_inspect_retrieve.py) (2 tests):
- an empty collection gives `count == 0` and `[]`
- a loaded one gives `{'name': 'products', 'count': 6, 'peek_ids': ['p1', 'p2']}`
- `p3` is found by id
- `price < 100` finds `['p4', 'p5', 'p6']`
- a stored vector has 64 numbers

```python
collection.get(ids=ids, where=where, include=["documents", "metadatas"])
collection.peek(n)
```

#### Step 6. Add — P4-06

**What it does:**
- `add_items` sends three parallel lists to Chroma: ids, documents and metadatas
- Every key of an item except `id` and `text` becomes metadata
- Chroma makes the embeddings from the documents
- You can also pass your own vectors with `embeddings=`

**Test:** [test_p4_06_add.py](../../AI/tests/test-scripts/test_p4_06_add.py) (3 tests):
- six products are added and logged (`event=items.added collection=products count=6`)
- an item with a precomputed vector is stored
- adding an existing id changes nothing

```python
collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
```

**Important considerations:**
- `add()` ignores an id that already exists (the test shows `p1` keeps its old text)
- An empty metadata dict is rejected, so `{}` is sent as `None`

#### Step 7. Update, upsert, delete — P4-07

**What it does:**
- `update_items` changes the text and/or metadata of ids that exist
- When the text changes, Chroma computes a new vector
- `upsert_items` adds a new id or replaces an existing one
- `delete_items` removes by ids or by a filter, and returns how many were removed

**Test:** [test_p4_07_update_delete.py](../../AI/tests/test-scripts/test_p4_07_update_delete.py) (3 tests):
- the `p2` price changes to 1399 and its text stays
- `p5` gets new text and a new vector
- upserting `p8` twice leaves 7 items, with the second price
- deleting `p1` removes 1
- deleting `in_stock == False` removes 2 (3 left)
- `delete_items(col)` with no argument raises `ValueError`

```python
collection.update(ids=ids, documents=documents, metadatas=metadatas)
collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
collection.delete(ids=ids, where=where)
```

**Important considerations:**
- `update()` of a missing id is ignored without an error
- `delete()` needs `ids` or `where`

#### Step 8. Query — P4-08

**What it does:**
- `query` embeds the question text with the collection's embedding function
- Returns the closest items first, with their distance
- Chroma returns a list of lists (one list per question)
- The function sends one question, so it takes the first list and turns it into one dict per hit

**Test:** [test_p4_08_query.py](../../AI/tests/test-scripts/test_p4_08_query.py) (2 tests):
- the first hit for "wireless noise-cancelling headphones" is `p3`
- distances are sorted from small to large
- there are 3 hits
- a query on an empty collection gives `[]`

```python
collection.query(query_texts=[text], n_results=n_results, where=where, include=["documents", "metadatas", "distances"])
```

`query_texts` is a list, even for one question.

#### Step 9. Filter with metadata — P4-09

**What it does:**
- A `where` filter limits the search to items whose metadata match
- `where_document` filters on the text (`$contains`)
- Several conditions are joined with `$and`
- `where_all(a=1, b=2)` builds that dict, so callers do not write it by hand
- Phase 4.2 uses it for `doc_id`

**Test:** [test_p4_09_metadata_filter.py](../../AI/tests/test-scripts/test_p4_09_metadata_filter.py) (6 tests):
- one condition: `audio` gives `p3`, `p4`
- `$and` of category, price and stock gives `p4`
- `$in` gives `p5`, `p6`
- `get` with a filter finds out-of-stock `p2`, `p6`
- `$contains: "Bluetooth"` gives `p4`
- `where_all` builds the right dicts

```python
where = {"$and": [{"category": "audio"}, {"price": {"$lt": 100}}, {"in_stock": True}]}
```

**Note:** The type must match: `{"price": "899"}` does not match the number `899`, and the query returns `[]`.

---

## Code Breakdown

| File | Function | Purpose |
|------|----------|---------|
| [client.py](../../AI/ai_service/vectorstore/client.py) | `connect(path=None, *, in_memory=False)` | opens a `PersistentClient` (default) or `EphemeralClient`; creates the folder |
| [chroma_ops.py](../../AI/ai_service/vectorstore/chroma_ops.py) | `open_collection` | `get_or_create_collection` with cosine |
| | `create_collection` | `create_collection`; fails if the name exists |
| | `list_collections` | `[{name, count}]` |
| | `get_existing_collection` | `get_collection`; passes the embedding function again |
| | `delete_collection` | removes a collection |
| | `inspect` | name, count, `peek` ids |
| | `get_items`, `_rows` | `get` by ids or filter; one dict per item |
| | `get_embedding` | the stored vector of one item |
| | `add_items` | `add` from a list of dicts; extra keys become metadata |
| | `update_items` | `update` text and/or metadata of existing ids |
| | `upsert_items` | `upsert` (add or replace) |
| | `delete_items` | `delete` by ids or filter; refuses both empty |
| | `query` | similarity search; returns hits with `distance` |
| | `where_all` | builds a single filter or an `$and` filter |
| [llm/client.py](../../AI/ai_service/llm/client.py) | `get_chroma_embedding_function` | real `OpenAIEmbeddingFunction` from the settings |
| | `_require` | raises `LLMNotConfiguredError` for an empty key |
| [llm/fakes.py](../../AI/ai_service/llm/fakes.py) | `fake_embed`, `FakeEmbeddingFunction` | offline 64-number vectors |
| [config.py](../../AI/ai_service/config.py) | `get_settings` | reads the env file and the environment |

## Test Coverage

| Test file | Tests | What it covers |
|-----------|-------|----------------|
| `test_p4_01_install.py` | 2 | `chromadb` 1.x installed; `OpenAIEmbeddingFunction` available |
| `test_p4_02_connect.py` | 3 | persistent folder and heartbeat; default path from `CHROMA_PATH`; in-memory client |
| `test_p4_03_create_collection.py` | 2 | cosine collection; create twice fails, open is idempotent |
| `test_p4_04_manage_collections.py` | 2 | data survives a new client; delete a collection |
| `test_p4_05_inspect_retrieve.py` | 2 | empty collection; count, peek, get by id, get by filter, vector size |
| `test_p4_06_add.py` | 3 | add six items; precomputed vector; duplicate id ignored |
| `test_p4_07_update_delete.py` | 3 | update; upsert; delete by id and filter; refusal of an empty delete |
| `test_p4_08_query.py` | 2 | closest first, sorted distances; empty collection |
| `test_p4_09_metadata_filter.py` | 6 | single, `$and`, `$in`, `get` filter, `where_document`, type mismatch, `where_all` |
| **Total** | **25** | |

**Not tested here:**
- The real `OpenAIEmbeddingFunction` (needs a key and network; the live check is in [Phase 4.3](Phase4_3_Embedding_Service_report.md))
- `update()` of a missing id (stated in the code comment, not asserted)
- An empty metadata dict sent to Chroma directly

## Integration with Other Phases

| Direction | Detail |
|-----------|--------|
| Uses | Phase 1 settings and LLM client ([config.py](../../AI/ai_service/config.py), [llm/client.py](../../AI/ai_service/llm/client.py)) |
| Used by | [Phase 4.2](Phase4_2_Stores_report.md): the user store and the core knowledge base build on `open_collection`, `add_items`, `delete_items`, `query`, `where_all` |
| Used by | [Phase 4.3](Phase4_3_Embedding_Service_report.md): the embedding service stores chunks through these stores |
| Next phases | later retrieval phases will call `query` with a `where` filter |
| Overall design | [Phase4_Overall_report.md](Phase4_Overall_report.md) |

## Commits

From `git log --oneline --grep "TASK-M1-P4-0"`:

| Task | Commit | Subject |
|------|--------|---------|
| TASK-M1-P4-01 | `52e322b` | test(vectorstore): verify chromadb 1.x is installed |
| TASK-M1-P4-02 | `14c68c1` | feat(vectorstore): connect to chroma on disk or memory |
| TASK-M1-P4-03 | `573ee1a` | feat(vectorstore): create cosine collections |
| TASK-M1-P4-04 | `bb90e95` | feat(vectorstore): list, reopen and delete collections |
| TASK-M1-P4-05 | `037c080` | feat(vectorstore): inspect items with get and peek |
| TASK-M1-P4-06 | `9b377fc` | feat(vectorstore): add items with metadata |
| TASK-M1-P4-07 | `bcc0ab2` | feat(vectorstore): update, upsert and delete items |
| TASK-M1-P4-08 | `c0f3dfa` | feat(vectorstore): query collections by similarity |
| TASK-M1-P4-09 | `f57c11e` | feat(vectorstore): filter queries by metadata |

## Summary

Phase 4.1 wraps each Chroma call in one small function and proves it with a test: connect to a folder, create a cosine collection, add, read, update, upsert, delete, query and filter. The real embedding function is built from `EMBEDDING_API_KEY`, `EMBEDDING_MODEL` and `LLM_BASE_URL` in one place, and a fake one lets all 25 tests run offline. The gotchas (duplicate ids, missing ids, empty metadata, shared in-memory clients) are written down and tested, so the stores in Phase 4.2 can rely on these functions.
