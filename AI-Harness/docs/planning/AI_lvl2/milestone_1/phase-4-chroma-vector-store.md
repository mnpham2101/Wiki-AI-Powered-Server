# Phase 4 — Chroma for Embeddings and Vectors

Plan: `store-approved-documents-as-isolated-chroma-vectors`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-16)
Course scope: `AI_Study_Notes/.../working-with-chroma-vector-database.md` (cited below as **Chroma §1.x**) and `working-with-openai-embeddings.md`.

> **Implementation note:** the AI package is named `ai_service`; read `ai.` in the snippets below as `ai_service.` (the tasks added in §5 "Configurable chunk size" already use the real name).

---

## 1. Introduction

### What this phase does

Phase 4 turns parsed, chunked documents into embeddings stored in **Chroma**, and gives the backend a single call to trigger it.

1. **M1-R14:** learns and wraps Chroma one step at a time, in the order of the course note: install → connect → create a collection → persist, manage and delete collections → inspect and retrieve → add → update and delete → query → filter with metadata. Each step is one task with its own test.
2. **M1-R15:** builds the multi-collection model from decision D6: one collection `user_<user_id>` per user, plus one `core_kb` collection every user can read. `class UserDocumentStore` (and its subclass `CoreKBStore`) wraps create, inspect, retrieve, add, update, delete and query for one collection. An isolation test proves that Alice's stores never return Bob's chunks.
3. **M1-R16:** adds the backend-facing wrappers for two use cases:
   - **UC-1:** the user uploads a document, then approves it for embedding. Version 1 chunks are stored.
   - **UC-2:** the user replaces the document, then approves it for embedding. Version 1 chunks are deleted, version 2 chunks are added, and every stored chunk has `version = 2` (D8).

   The logs show the upload, then the embedding events, then a read-back (`collection.get`) of the stored chunks with ids, count and versions.

### Inputs from other phases

| From | What Phase 4 uses |
|---|---|
| **P0** | Folder layout §3.1, `CHROMA_PATH` §3.2, backend API §3.3, AI API §3.4, `documents.status` §3.5, log format §3.6, chunk ids and metadata §3.7, `ai/config.py`, `logging_setup.py`, pytest config with the `live` marker |
| **P1A** | `POST /api/files` (upload), `PUT /api/files/{doc_id}` (replace → `version+1`, `status="uploaded"`), `GET /api/files/{doc_id}/content` (raw bytes for the owner), `backend/app/deps.py` (`current_user` → dict row or 401, `get_db`, `require_roles`) |
| **P1B** | `AI/ai/llm/client.py::get_chroma_embedding_function()` (real `OpenAIEmbeddingFunction` with `EMBEDDING_API_KEY` + `LLM_BASE_URL`), `AI/ai/llm/fakes.py::FakeEmbeddingFunction`, `backend/app/ai_client.py` (`AIClient(base_url, http=requests, timeout=60.0)` with `_post(path, user_id, payload)`, `get_ai_client`, `AIServiceError(status_code, detail)`), `backend/tests/fake_ai_http.py` (`FakeHttp`, `FakeResponse`) |
| **P2** | `ai.parsers.parse(path_or_url: str \| Path) -> list[Document]` (Markdown, PDF, HTML, SVG, website) |
| **P3** | `ai.chunking.chunk(documents: list[Document], strategy: str, **params) -> list[Document]` with strategy `recursive_section` (md, html, web) or `recursive_paragraph` (pdf, svg), chosen by `file_type` (see P4-15); `chunk_index` restarts at 0 for each input Document |

### Outputs of this phase

| Output | Used by |
|---|---|
| `AI/ai/vectorstore/client.py::connect()` | P5, P6 |
| `AI/ai/vectorstore/chroma_ops.py`: thin, logged helpers for every taught Chroma call | P4 stores, P5 |
| `AI/ai/vectorstore/store.py`: `UserDocumentStore`, `CoreKBStore`, helper `readable_stores(client, user_id)` | P6; P5 reads the same collections with plain chromadb calls (its own `get_chroma_client` / `get_embedding_function`) |
| `AI/ai/vectorstore/service.py::EmbeddingService` (fetch → parse → chunk → replace → verify) | AI routes, P6 |
| `AI/ai/backend_client.py::BackendClient(base_url=None, http=requests, timeout=30).get_file_content()` | P4, P6 (injects a `TestClient` as `http`) |
| `AI/ai/api/deps.py`: `get_chroma_client`, `get_backend_client`, `get_embedding_service` | P6 harness overrides |
| AI routes `POST /ai/documents/embed`, `DELETE /ai/documents/{doc_id}`, `GET /ai/collections`, `GET /ai/collections/{name}/items` | backend, P6 |
| Backend `AIClient.embed_document()` + `POST /api/files/{doc_id}/approve-embedding` | frontend Approve button, **P6 UC-1 / UC-2** |

### Data flow and API calls

![Phase 4 approve-for-embedding flow](../../../assets/phase-4-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **4.1 Chroma step by step** (M1-R14) | P4-01 install → 02 connect → 03 create collection → 04 persist/manage/delete → 05 inspect & retrieve → 06 add → 07 update & delete → 08 query → 09 metadata filters | sequential: each step extends `chroma_ops.py` and reuses the previous fixtures |
| **4.2 Per-user and Core-KB stores** (M1-R15) | P4-10 `UserDocumentStore` create/add/inspect → 11 update/delete/replace → 12 query + `CoreKBStore` + `readable_stores` → 13 isolation test | sequential, after 4.1 |
| **4.3a AI → backend client** (M1-R16) | P4-14 `BackendClient` | independent: needs only P0 |
| **4.3b AI embedding wrapper** (M1-R16) | P4-15 `EmbeddingService` → 16 AI routes → 20 live test | after 4.2, 4.3a, P2, P3 |
| **4.3c Backend wrapper** (M1-R16) | P4-17 `AIClient.embed_document` → 18 approve-embedding route | after P1A and P1B; no AI code needed |
| **4.3d End-to-end log proof** (M1-R16) | P4-19 in-process UC-1/UC-2 integration test | after 4.3b and 4.3c |
| **4.3e Configurable chunk size** (M1-R16) | P4-21 service forwards `chunk_size` / `chunk_overlap` → 22 embed route accepts them → 23 result tests → 24 plan update | sequential, after 4.3b (P4-15, P4-16) |

**Can run in parallel:** 4.1 → 4.2 (one chain), **4.3a** and **4.3c** run alongside that chain because they touch different files and different packages. 4.3b waits for 4.2 + 4.3a (+ P2, P3). 4.3d is last.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P4-01 | Install Chroma (pin 1.x) | M1-R14 | AI-20 (M1: local Chroma) |
| TASK-M1-P4-02 | Connect: persistent and in-memory client | M1-R14 | AI-20, CORE-09 |
| TASK-M1-P4-03 | Create a collection (cosine, embedding function) | M1-R14 | AI-21 |
| TASK-M1-P4-04 | Persist, list and delete collections | M1-R14 | AI-20 |
| TASK-M1-P4-05 | Inspect and retrieve (`count`, `peek`, `get`) | M1-R14 | AI-20 |
| TASK-M1-P4-06 | Add data (`add`, precomputed embeddings) | M1-R14 | AI-20, AI-21 |
| TASK-M1-P4-07 | Update, upsert and delete | M1-R14 | AI-16 (M1 simplification) |
| TASK-M1-P4-08 | Query by similarity | M1-R14 | AI-20 |
| TASK-M1-P4-09 | Filter with metadata and document text | M1-R14 | AI-20, AI-23.6 |
| TASK-M1-P4-10 | `UserDocumentStore`: create, add, inspect, retrieve | M1-R15 | AI-20, AI-23.6, CORE-08 |
| TASK-M1-P4-11 | `UserDocumentStore`: update, delete, replace | M1-R15 | AI-16 (D8), AI-16.3 deferred |
| TASK-M1-P4-12 | Query, `CoreKBStore`, `readable_stores` | M1-R15 | AI-16.1 (simplified), AI-23.6, Knowledge Isolation Principle |
| TASK-M1-P4-13 | Cross-user isolation test | M1-R15 | AI-23.6, Knowledge Isolation Principle, CORE-08 |
| TASK-M1-P4-14 | `BackendClient.get_file_content` | M1-R16 | BE-05 §5.2, D3 |
| TASK-M1-P4-15 | `EmbeddingService` (UC-1 / UC-2 pipeline) | M1-R16 | AI-16 (D8), AI-21, AI-23.6 |
| TASK-M1-P4-16 | AI routes `/ai/documents/*`, `/ai/collections*` | M1-R16 | AI-20, CORE-02 |
| TASK-M1-P4-17 | Backend `AIClient.embed_document` | M1-R16 | D3, CORE-08 |
| TASK-M1-P4-18 | Backend `POST /api/files/{doc_id}/approve-embedding` | M1-R16 | BE-05 §5.2, AI-23.6 |
| TASK-M1-P4-19 | In-process UC-1 / UC-2 log-sequence test | M1-R16 | AI-16 (D8), BE-14 (simplified) |
| TASK-M1-P4-20 | Live embedding test (`-m live`) | M1-R16 | AI-21 |
| TASK-M1-P4-21 | `EmbeddingService` forwards optional `chunk_size` / `chunk_overlap` | M1-R16 | AI-16 (D8), AI-21 |
| TASK-M1-P4-22 | `POST /ai/documents/embed` accepts `chunk_size` / `chunk_overlap` (422 when invalid) | M1-R16 | AI-20, CORE-02 |
| TASK-M1-P4-23 | Chunk-result tests (size, overlap, order, ids, completeness, retrieval) | M1-R16 | AI-21, AI-23.6 |
| TASK-M1-P4-24 | Plan update: configurable chunk size and real chunk counts (docs only) | M1-R16 | — |

### Mock test data (created with this plan)

All under `AI-Harness/AI/tests/test-assets/p4-vectorstore/`. Every fact is fictional and appears in exactly one document, so a hit is unambiguous.

| File | Owner | Distinctive facts |
|---|---|---|
| `products.json` | — (step-by-step tasks) | 6 fictional products `p1…p6`: `category` (computers/audio/kitchen), `price` (int), `in_stock` (bool) — same shape as Chroma §1.6 |
| `alice/greenhouse-policy-v1.md` | alice | Lumen Greenhouse: watering **06:30**, **12 litres**, sensor **Hydra-7** every 20 min, manager **Orin Castellano**, faults before 09:00 |
| `alice/greenhouse-policy-v2.md` | alice | same headings; watering **05:15**, **18 litres**, sensor **Hydra-9** every 5 min, manager **Petra Vlasic**, faults before 08:00 |
| `bob/harbor-ferry-schedule.md` | bob | MV **Quillon**, Pier 9 at 07:40 / 16:10, 55 min to Gullrock Island, fare **14 crowns**, captain **Ysolde Marrick** |
| `core-kb/tessellate-holidays.md` | core | Tessellate Labs: **Founders' Day 14 March**, **Lantern Week** 2–6 November, People Desk 10 working days |

Each greenhouse file has a `#` title paragraph plus three `##` sections, and `tessellate-holidays.md` has a title plus two `##` sections. The **test-only** `md_sections` splitter (§2, used by P4-10…13) therefore gives **4 chunks** per greenhouse file and **3 chunks** for the holidays file. The **real** P3 `recursive_section` splitter used by the service (P4-15, 16, 19, 20) keeps each of these short files in **1 chunk** with the default size (1000), see the table below.

#### Chunk counts (verified by running the code, 2026-12-27)

`default` = the strategy's own default size/overlap (`recursive_section` 1000/0, `recursive_paragraph` 1000/200). Counts come from `ai_service.parsers.parse` + `ai_service.chunking.dispatcher.chunk` (the same calls `EmbeddingService` makes) and from `pytest -s` on `test_p4_21/22/23`.

| File | Splitter / strategy | Params | Chunks | Longest chunk |
|---|---|---|---|---|
| `greenhouse-policy-v1.md` | test-only `md_sections` (P4-10…13) | n/a | 4 | n/a |
| `greenhouse-policy-v1.md` | real P3 `recursive_section` | default | **1** | 521 chars |
| `greenhouse-policy-v1.md` | `recursive_section` | `chunk_size=200`, `chunk_overlap=0` | **4** | 140 chars |
| `greenhouse-policy-v1.md` | `recursive_section` | `chunk_size=100`, `chunk_overlap=0` | **11** | 76 chars |
| `greenhouse-policy-v2.md` | real P3 `recursive_section` | default | **1** | 534 chars |
| `greenhouse-policy-v2.md` | `recursive_section` | `chunk_size=200`, `chunk_overlap=0` | **4** | 145 chars |
| `greenhouse-policy-v2.md` | `recursive_section` | `chunk_size=100`, `chunk_overlap=0` | **10** | 95 chars |
| `quarterly-safety-report.pdf` (3 pages) | `recursive_paragraph` | default | **3** (one per page) | 169 chars |
| `quarterly-safety-report.pdf` | `recursive_paragraph` | `chunk_size=100`, `chunk_overlap=0` | **6** | 84 chars |
| `core-kb/tessellate-holidays.md` | test-only `md_sections` (P4-12, 13) | n/a | **3** | n/a |
| `core-kb/tessellate-holidays.md` | real P3 `recursive_section` | default | **1** | 370 chars |

Consequences: with defaults the files embed as a single chunk, so "default = 1 chunk" for the greenhouse documents (`ids == ['D1:v1:0']`, `chunk_count == 1`). The multi-chunk behaviour is exercised by passing `chunk_size` (P4-21…23). Checks that need several chunks per document in the *stores* (P4-10…13) use `md_sections`.

### Verified against chromadb 1.5.9 (during planning)

The snippets below were checked in a scratch environment. These behaviours shape the code:

| Behaviour | Consequence in this plan |
|---|---|
| `configuration={"hnsw": {"space": "cosine"}}` works; `collection.configuration["hnsw"]["space"] == "cosine"` | pin `chromadb>=1.0,<2` (P4-01) |
| `list_collections()` returns `Collection` objects | use `c.name` |
| `create_collection()` on an existing name raises (`InternalError`) | test with `pytest.raises(Exception)` |
| `add()` with an existing id is silently ignored; `update()` with a missing id is silently ignored | stores check existence themselves |
| `delete()` with no `ids` / `where` raises `ValueError` | helper raises first, with a clear message |
| `query()` with `n_results` > count returns all items; on an empty collection returns `[[]]` | no special-casing needed |
| Metadata `None` raises `TypeError` | stores keep only `str/int/float/bool` values (§3.7) |
| **P4-06 gotcha:** Chroma rejects an **empty** metadata dict (`{}`) | `add_items` / `upsert_items` pass `None` instead of `{}` when an item has no extra fields (`... or None`) |
| **`EphemeralClient()` instances in one process share data** | tests use `PersistentClient` on `tmp_path`, never the in-memory client for data |
| Collection names: 3–512 chars `[a-zA-Z0-9._-]`, must **start and end** alphanumeric | `user_<id>` is invalid when the id ends in `_` or `-` → the store rejects such ids (see open questions) |
| `OpenAIEmbeddingFunction(api_key=..., model_name=..., api_base=...)` | P1B factory `get_chroma_embedding_function()` passes `api_key=settings.embedding_api_key` (`EMBEDDING_API_KEY`), `model_name=settings.embedding_model` (`text-embedding-3-small`), `api_base=settings.llm_base_url` (`LLM_BASE_URL`, shared with chat) — Phase 0 §3.2 update, D7 |

---

## 2. Shared test fixtures (added in TASK-M1-P4-02)

Appended to `AI/tests/test-scripts/conftest.py` under a `# --- Phase 4 ---` header. Other phases append their own sections; do not reorder.

```python
# --- Phase 4 ---
import json
import pathlib
import re

import pytest
from langchain_core.documents import Document

P4_ASSETS = pathlib.Path(__file__).resolve().parents[1] / "test-assets" / "p4-vectorstore"


@pytest.fixture
def chroma_client(tmp_path):
    """A fresh on-disk Chroma per test. EphemeralClient is NOT used: it shares data across a process."""
    from ai.vectorstore.client import connect
    return connect(tmp_path / "chroma")


@pytest.fixture
def fake_ef():
    from ai.llm.fakes import FakeEmbeddingFunction
    return FakeEmbeddingFunction()


@pytest.fixture
def products():
    return json.loads((P4_ASSETS / "products.json").read_text(encoding="utf-8"))


def md_sections(path: pathlib.Path) -> list[Document]:
    """Test-only splitter: one chunk per '## ' section. Keeps P4 store tests independent of P3."""
    text = path.read_text(encoding="utf-8")
    parts = [p.strip() for p in re.split(r"\n(?=## )", text) if p.strip()]
    return [
        Document(
            page_content=p,
            metadata={"source": path.name, "file_type": "md", "content_type": "text",
                      "strategy": "test_sections", "section": p.splitlines()[0] if p.startswith("## ") else ""},
        )
        for p in parts
    ]


@pytest.fixture
def md_chunks():
    return lambda rel: md_sections(P4_ASSETS / rel)


class FakeBackendClient:
    """Serves file bytes by doc_id like GET /api/files/{doc_id}/content; records the X-User-Id used."""

    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.calls: list[tuple[str, str]] = []

    def get_file_content(self, doc_id: str, user_id: str) -> bytes:
        from ai.backend_client import BackendError
        self.calls.append((doc_id, user_id))
        if doc_id not in self.files:
            raise BackendError(f"GET /api/files/{doc_id}/content -> 404")
        return self.files[doc_id]


@pytest.fixture
def asset_bytes():
    return lambda rel: (P4_ASSETS / rel).read_bytes()
```

`FakeBackendClient` depends on `BackendError` (P4-14) only when a missing id is requested, so it can be added in P4-02 safely.

**Run convention** (PowerShell, starting in `AI-Harness/`; `-s` shows the printed results):

```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_02_connect.py -s -v
```

---

## 3. Tasks — Subphase 4.1: Chroma step by step (M1-R14)

All helpers go into `AI/ai/vectorstore/chroma_ops.py`, one group per task. Each helper does one taught Chroma call, logs one `event=` line on logger `ai.vectorstore`, and returns plain Python data. No other Chroma API is used.

### TASK-M1-P4-01 — Install Chroma

- **Objective:** make sure `chromadb` 1.x and its OpenAI embedding function are installed in `.venv` (Chroma §1.1).
- **Files:** modify `AI/requirements.txt`: replace `chromadb>=0.5` with `chromadb>=1.0,<2`. Create `AI/tests/test-scripts/test_p4_01_install.py`.

```text
# AI/requirements.txt
chromadb>=1.0,<2              # configuration={"hnsw": {...}} (Chroma §1.3) needs 1.x
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_01_install.py
import chromadb
from chromadb.utils import embedding_functions


def test_chromadb_1x_installed():
    print("chromadb version:", chromadb.__version__)
    assert int(chromadb.__version__.split(".")[0]) >= 1


def test_openai_embedding_function_available():
    # Chroma §1.3 uses this class; the real one is built by P1B's get_chroma_embedding_function()
    assert hasattr(embedding_functions, "OpenAIEmbeddingFunction")
```

- **Run:**

```powershell
.\.venv\Scripts\python -m pip install -r AI\requirements.txt
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_01_install.py -s -v
```

- **Expected output:**

```
chromadb version: 1.5.9
test_p4_01_install.py::test_chromadb_1x_installed PASSED
test_p4_01_install.py::test_openai_embedding_function_available PASSED
```

  If `pip` fails building `chroma-hnswlib`, use Python 3.12 x64 (Chroma §1.1 note).
- **Dependencies:** TASK-M1-P0-03 · **Parallel:** yes (with 4.3a, 4.3c)
- **Commit:** `chore(deps): pin chromadb 1.x for configuration [TASK-M1-P4-01]`

### TASK-M1-P4-02 — Connect to the database

- **Objective:** one function that opens Chroma on disk at `CHROMA_PATH`, or in memory (Chroma §1.2).
- **Files:** create `AI/ai/vectorstore/__init__.py` (empty), `AI/ai/vectorstore/client.py`; append the Phase 4 fixtures (§2) to `AI/tests/test-scripts/conftest.py`; create `AI/tests/test-scripts/test_p4_02_connect.py`.

```python
# AI/ai/vectorstore/client.py
import logging
from pathlib import Path

import chromadb
from chromadb.api import ClientAPI

from ai.config import get_settings

log = logging.getLogger("ai.vectorstore")


def connect(path: Path | str | None = None, *, in_memory: bool = False) -> ClientAPI:
    """Chroma §1.2. PersistentClient by default (D6); EphemeralClient only for throwaway experiments."""
    if in_memory:
        log.info("event=chroma.connected mode=memory")
        return chromadb.EphemeralClient()
    folder = Path(path) if path else get_settings().chroma_path
    folder.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(folder))
    log.info("event=chroma.connected mode=persistent path=%s", folder)
    return client
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_02_connect.py
from ai.vectorstore.client import connect


def test_persistent_client_writes_folder_and_heartbeats(tmp_path, caplog):
    caplog.set_level("INFO")
    client = connect(tmp_path / "chroma")
    beat = client.heartbeat()
    files = sorted(p.name for p in (tmp_path / "chroma").iterdir())
    print("heartbeat:", beat, "| files:", files)
    assert isinstance(beat, int)
    assert "chroma.sqlite3" in files
    assert "event=chroma.connected mode=persistent" in caplog.text


def test_default_path_comes_from_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "from_env"))
    connect()
    assert (tmp_path / "from_env" / "chroma.sqlite3").exists()


def test_in_memory_client_answers():
    assert isinstance(connect(in_memory=True).heartbeat(), int)
```

- **Expected output / log:**

```
heartbeat: 1765447200123456789 | files: ['chroma.sqlite3']
… | INFO  | ai.vectorstore | event=chroma.connected mode=persistent path=C:\…\pytest-of-…\chroma
3 passed
```

- **Dependencies:** P4-01, P0-02, P0-05 · **Parallel:** no
- **Commit:** `feat(vectorstore): connect to chroma on disk or memory [TASK-M1-P4-02]`

### TASK-M1-P4-03 — Create a collection

- **Objective:** create or open a collection with cosine distance and an embedding function (Chroma §1.3).
- **Files:** create `AI/ai/vectorstore/chroma_ops.py`; create `AI/tests/test-scripts/test_p4_03_create_collection.py`.

```python
# AI/ai/vectorstore/chroma_ops.py
import logging

from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from ai.llm.client import get_chroma_embedding_function

log = logging.getLogger("ai.vectorstore")
COSINE = {"hnsw": {"space": "cosine"}}   # Chroma §1.3: matches the OpenAI embeddings notes


def open_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """get_or_create_collection: safe to call on every request."""
    ef = embedding_function or get_chroma_embedding_function()
    col = client.get_or_create_collection(name=name, embedding_function=ef, configuration=COSINE)
    log.info("event=collection.opened name=%s count=%d", name, col.count())
    return col


def create_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """create_collection: fails if the name exists."""
    ef = embedding_function or get_chroma_embedding_function()
    col = client.create_collection(name=name, embedding_function=ef, configuration=COSINE)
    log.info("event=collection.created name=%s", name)
    return col
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_03_create_collection.py
import pytest
from ai.vectorstore.chroma_ops import create_collection, open_collection


def test_create_collection_uses_cosine(chroma_client, fake_ef):
    col = create_collection(chroma_client, "products", fake_ef)
    print("name:", col.name, "| space:", col.configuration["hnsw"]["space"], "| count:", col.count())
    assert col.name == "products"
    assert col.configuration["hnsw"]["space"] == "cosine"
    assert col.count() == 0


def test_create_twice_fails_but_open_is_idempotent(chroma_client, fake_ef):
    create_collection(chroma_client, "products", fake_ef)
    with pytest.raises(Exception):                      # chromadb InternalError: already exists
        create_collection(chroma_client, "products", fake_ef)
    assert open_collection(chroma_client, "products", fake_ef).name == "products"
```

- **Expected output:** `name: products | space: cosine | count: 0` · `2 passed`
- **Dependencies:** P4-02, P1B (`get_chroma_embedding_function`, `FakeEmbeddingFunction`) · **Parallel:** no
- **Commit:** `feat(vectorstore): create cosine collections [TASK-M1-P4-03]`

### TASK-M1-P4-04 — Persist, manage and delete collections

- **Objective:** list collections with their counts, reopen an existing collection, and delete one (Chroma §1.4).
- **Files:** modify `AI/ai/vectorstore/chroma_ops.py`; create `AI/tests/test-scripts/test_p4_04_manage_collections.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def list_collections(client: ClientAPI) -> list[dict]:
    rows = [{"name": c.name, "count": c.count()} for c in client.list_collections()]
    log.info("event=collection.listed total=%d", len(rows))
    return rows


def get_existing_collection(client: ClientAPI, name: str, embedding_function=None) -> Collection:
    """get_collection: the embedding function is not saved with the data, so pass it again (Chroma §1.4 tip)."""
    return client.get_collection(name=name, embedding_function=embedding_function or get_chroma_embedding_function())


def delete_collection(client: ClientAPI, name: str) -> None:
    client.delete_collection(name=name)
    log.info("event=collection.deleted name=%s", name)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_04_manage_collections.py
from ai.vectorstore.chroma_ops import delete_collection, get_existing_collection, list_collections, open_collection
from ai.vectorstore.client import connect


def test_data_survives_a_new_client(tmp_path, fake_ef, products):
    first = connect(tmp_path / "chroma")
    col = open_collection(first, "products", fake_ef)
    col.add(ids=[p["id"] for p in products[:2]], documents=[p["text"] for p in products[:2]])  # Chroma §1.6

    second = connect(tmp_path / "chroma")                       # "later, in a new program"
    reopened = get_existing_collection(second, "products", fake_ef)
    print("collections:", list_collections(second))
    assert reopened.count() == 2


def test_delete_collection_removes_it(chroma_client, fake_ef, caplog):
    caplog.set_level("INFO")
    open_collection(chroma_client, "products", fake_ef)
    open_collection(chroma_client, "scratch", fake_ef)
    delete_collection(chroma_client, "scratch")
    names = [c["name"] for c in list_collections(chroma_client)]
    print("after delete:", names)
    assert names == ["products"]
    assert "event=collection.deleted name=scratch" in caplog.text
```

- **Expected output:**

```
collections: [{'name': 'products', 'count': 2}]
after delete: ['products']
2 passed
```

- **Dependencies:** P4-03 · **Parallel:** no
- **Commit:** `feat(vectorstore): list, reopen and delete collections [TASK-M1-P4-04]`

### TASK-M1-P4-05 — Inspect and retrieve

- **Objective:** read items without similarity search: `count`, `peek`, `get` by id, by filter, with vectors (Chroma §1.5).
- **Files:** modify `chroma_ops.py`; create `AI/tests/test-scripts/test_p4_05_inspect_retrieve.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def _rows(res: dict) -> list[dict]:
    """get() returns flat lists (Chroma §1.5); turn them into one dict per item."""
    n = len(res["ids"])
    docs = res.get("documents") or [None] * n
    metas = res.get("metadatas") or [None] * n
    return [{"id": i, "document": d, "metadata": m} for i, d, m in zip(res["ids"], docs, metas)]


def inspect(collection: Collection, n: int = 2) -> dict:
    summary = {"name": collection.name, "count": collection.count(), "peek_ids": collection.peek(n)["ids"]}
    log.info("event=collection.inspected name=%s count=%d", summary["name"], summary["count"])
    return summary


def get_items(collection: Collection, ids: list[str] | None = None, where: dict | None = None) -> list[dict]:
    res = collection.get(ids=ids, where=where, include=["documents", "metadatas"])
    log.info("event=items.got collection=%s matched=%d", collection.name, len(res["ids"]))
    return _rows(res)


def get_embedding(collection: Collection, item_id: str) -> list[float]:
    return list(collection.get(ids=[item_id], include=["embeddings"])["embeddings"][0])
```

- **Tests:** the fixture loads the products with the raw `collection.add` from Chroma §1.6 (the wrapper comes in P4-06, matching the course order where 1.5 assumes 1.6's data).

```python
# AI/tests/test-scripts/test_p4_05_inspect_retrieve.py
import pytest
from ai.vectorstore.chroma_ops import get_embedding, get_items, inspect, open_collection


@pytest.fixture
def loaded(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    col.add(ids=[p["id"] for p in products], documents=[p["text"] for p in products],
            metadatas=[{k: p[k] for k in ("category", "price", "in_stock")} for p in products])
    return col


def test_empty_collection(chroma_client, fake_ef):
    col = open_collection(chroma_client, "empty_one", fake_ef)
    assert inspect(col)["count"] == 0
    assert get_items(col) == []


def test_count_peek_get(loaded):
    summary = inspect(loaded)
    print("inspect:", summary)
    assert summary == {"name": "products", "count": 6, "peek_ids": ["p1", "p2"]}

    item = get_items(loaded, ids=["p3"])[0]
    print("p3:", item)
    assert "Hushwave" in item["document"] and item["metadata"]["category"] == "audio"

    cheap = sorted(r["id"] for r in get_items(loaded, where={"price": {"$lt": 100}}))
    print("price < 100:", cheap)
    assert cheap == ["p4", "p5", "p6"]

    assert len(get_embedding(loaded, "p1")) == 64        # FakeEmbeddingFunction dims; 1536 with text-embedding-3-small
```

- **Expected output:**

```
inspect: {'name': 'products', 'count': 6, 'peek_ids': ['p1', 'p2']}
p3: {'id': 'p3', 'document': 'Hushwave wireless noise-cancelling headphones for long flights', 'metadata': {'category': 'audio', 'price': 199, 'in_stock': True}}
price < 100: ['p4', 'p5', 'p6']
2 passed
```

- **Dependencies:** P4-04 · **Parallel:** no
- **Commit:** `feat(vectorstore): inspect items with get and peek [TASK-M1-P4-05]`

### TASK-M1-P4-06 — Add data

- **Objective:** add items from a list of dicts, with Chroma creating the embeddings, or with precomputed vectors (Chroma §1.6).
- **Files:** modify `chroma_ops.py`; create `AI/tests/test-scripts/test_p4_06_add.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def add_items(collection: Collection, items: list[dict], *, id_key: str = "id", text_key: str = "text",
              embeddings: list[list[float]] | None = None) -> int:
    """Parallel lists ids/documents/metadatas; everything except id and text becomes metadata."""
    collection.add(
        ids=[it[id_key] for it in items],
        documents=[it[text_key] for it in items],
        metadatas=[{k: v for k, v in it.items() if k not in (id_key, text_key)} for it in items],
        embeddings=embeddings,
    )
    log.info("event=items.added collection=%s count=%d", collection.name, len(items))
    return len(items)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_06_add.py
from ai.vectorstore.chroma_ops import add_items, get_items, open_collection


def test_add_products(chroma_client, fake_ef, products, caplog):
    caplog.set_level("INFO")
    col = open_collection(chroma_client, "products", fake_ef)
    assert add_items(col, products) == 6
    print("count:", col.count(), "| p2:", get_items(col, ids=["p2"])[0]["metadata"])
    assert col.count() == 6
    assert "event=items.added collection=products count=6" in caplog.text


def test_add_with_precomputed_embedding(chroma_client, fake_ef):
    col = open_collection(chroma_client, "products", fake_ef)
    text = "Brightloom desk lamp with a warm light"
    add_items(col, [{"id": "p7", "text": text, "category": "home", "price": 42, "in_stock": True}],
              embeddings=fake_ef([text]))
    assert get_items(col, ids=["p7"])[0]["metadata"]["price"] == 42


def test_add_existing_id_is_ignored(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    add_items(col, products)
    add_items(col, [{"id": "p1", "text": "Replaced text"}])      # Chroma §1.7: add() does not replace
    doc = get_items(col, ids=["p1"])[0]["document"]
    print("p1 after duplicate add:", doc)
    assert doc.startswith("Featherlight Orbit")
```

- **Expected output:** `count: 6 | p2: {'category': 'computers', 'price': 1499, 'in_stock': False}` · `p1 after duplicate add: Featherlight Orbit laptop …` · `3 passed`
- **Dependencies:** P4-05 · **Parallel:** no
- **Commit:** `feat(vectorstore): add items with metadata [TASK-M1-P4-06]`

### TASK-M1-P4-07 — Update and delete

- **Objective:** change metadata or text of existing items, upsert, and delete by id or filter (Chroma §1.7).
- **Files:** modify `chroma_ops.py`; create `AI/tests/test-scripts/test_p4_07_update_delete.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def update_items(collection: Collection, ids: list[str], *, documents: list[str] | None = None,
                 metadatas: list[dict] | None = None) -> None:
    """update(): ids must exist. Chroma ignores missing ids silently, so callers check first."""
    collection.update(ids=ids, documents=documents, metadatas=metadatas)
    log.info("event=items.updated collection=%s ids=%s text_changed=%s", collection.name, ",".join(ids), documents is not None)


def upsert_items(collection: Collection, items: list[dict], *, id_key: str = "id", text_key: str = "text") -> int:
    collection.upsert(
        ids=[it[id_key] for it in items],
        documents=[it[text_key] for it in items],
        metadatas=[{k: v for k, v in it.items() if k not in (id_key, text_key)} for it in items],
    )
    log.info("event=items.upserted collection=%s count=%d", collection.name, len(items))
    return len(items)


def delete_items(collection: Collection, *, ids: list[str] | None = None, where: dict | None = None) -> int:
    if ids is None and where is None:
        raise ValueError("delete_items needs ids or where")      # Chroma refuses an unfiltered delete
    before = collection.count()
    collection.delete(ids=ids, where=where)
    removed = before - collection.count()
    log.info("event=items.deleted collection=%s removed=%d", collection.name, removed)
    return removed
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_07_update_delete.py
import pytest
from ai.vectorstore.chroma_ops import add_items, delete_items, get_items, open_collection, update_items, upsert_items


@pytest.fixture
def col(chroma_client, fake_ef, products):
    c = open_collection(chroma_client, "products", fake_ef)
    add_items(c, products)
    return c


def test_update_metadata_and_text(col, fake_ef):
    update_items(col, ["p2"], metadatas=[{"category": "computers", "price": 1399, "in_stock": True}])
    update_items(col, ["p5"], documents=["Emberglide ceramic frying pan, 28 cm"])
    p2, p5 = get_items(col, ids=["p2"])[0], get_items(col, ids=["p5"])[0]
    print("p2:", p2["metadata"], "| p5:", p5["document"])
    assert p2["metadata"]["price"] == 1399 and p2["document"].startswith("Thunderforge")   # text kept
    assert p5["document"] == "Emberglide ceramic frying pan, 28 cm"
    from ai.vectorstore.chroma_ops import get_embedding
    assert get_embedding(col, "p5") == pytest.approx(fake_ef(["Emberglide ceramic frying pan, 28 cm"])[0])  # re-embedded


def test_upsert_adds_then_replaces(col):
    upsert_items(col, [{"id": "p8", "text": "Quietkey mechanical keyboard", "category": "computers", "price": 89, "in_stock": True}])
    upsert_items(col, [{"id": "p8", "text": "Quietkey keyboard, silent switches", "category": "computers", "price": 79, "in_stock": True}])
    item = get_items(col, ids=["p8"])[0]
    assert col.count() == 7 and item["metadata"]["price"] == 79


def test_delete_by_id_and_by_filter(col):
    assert delete_items(col, ids=["p1"]) == 1
    removed = delete_items(col, where={"in_stock": False})               # p2, p6
    print("removed by filter:", removed, "| left:", sorted(r["id"] for r in get_items(col)))
    assert removed == 2 and col.count() == 3
    with pytest.raises(ValueError):
        delete_items(col)
```

- **Expected output:**

```
p2: {'category': 'computers', 'price': 1399, 'in_stock': True} | p5: Emberglide ceramic frying pan, 28 cm
removed by filter: 2 | left: ['p3', 'p4', 'p5']
3 passed
```

- **Dependencies:** P4-06 · **Parallel:** no
- **Commit:** `feat(vectorstore): update, upsert and delete items [TASK-M1-P4-07]`

### TASK-M1-P4-08 — Query

- **Objective:** nearest-neighbour search by text, returned as one flat list of hits, closest first (Chroma §1.8).
- **Files:** modify `chroma_ops.py`; create `AI/tests/test-scripts/test_p4_08_query.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def query(collection: Collection, text: str, n_results: int = 3, *,
          where: dict | None = None, where_document: dict | None = None) -> list[dict]:
    res = collection.query(
        query_texts=[text],                       # a list, even for one query
        n_results=n_results,
        where=where,
        where_document=where_document,
        include=["documents", "metadatas", "distances"],
    )
    hits = [
        {"id": i, "document": d, "metadata": m, "distance": dist}
        for i, d, m, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]                                             # [0] = results of the first (only) query
    log.info("event=collection.queried collection=%s hits=%d top=%s", collection.name, len(hits), hits[0]["id"] if hits else "-")
    return hits
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_08_query.py
from ai.vectorstore.chroma_ops import add_items, open_collection, query


def test_query_returns_closest_first(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    add_items(col, products)
    hits = query(col, "wireless noise-cancelling headphones", n_results=3)
    for h in hits:
        print(f"{h['distance']:.3f} | {h['id']} | {h['document']} | {h['metadata']['price']} USD")
    assert hits[0]["id"] == "p3"
    assert [h["distance"] for h in hits] == sorted(h["distance"] for h in hits)
    assert len(hits) == 3


def test_query_on_empty_collection_returns_nothing(chroma_client, fake_ef):
    assert query(open_collection(chroma_client, "empty_one", fake_ef), "anything") == []
```

- **Expected output** (fake embeddings: distances are illustrative):

```
0.209 | p3 | Hushwave wireless noise-cancelling headphones for long flights | 199 USD
0.833 | p6 | Kettlewise electric kettle with automatic shut-off | 35 USD
0.9xx | p… | …
2 passed
```

- **Dependencies:** P4-07 · **Parallel:** no
- **Commit:** `feat(vectorstore): query collections by similarity [TASK-M1-P4-08]`

### TASK-M1-P4-09 — Filter with metadata

- **Objective:** combine similarity search with `where` (`$eq`, `$lt`, `$in`, `$and`) and `where_document` (`$contains`), and build the `$and` filter the stores need (Chroma §1.9).
- **Files:** modify `chroma_ops.py`; create `AI/tests/test-scripts/test_p4_09_metadata_filter.py`.

```python
# AI/ai/vectorstore/chroma_ops.py  (append)
def where_all(**equals) -> dict:
    """{"a": 1} for one condition, {"$and": [{"a": 1}, {"b": 2}]} for several (Chroma §1.9)."""
    clauses = [{k: v} for k, v in equals.items()]
    if not clauses:
        raise ValueError("where_all needs at least one condition")
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_09_metadata_filter.py
import pytest
from ai.vectorstore.chroma_ops import add_items, get_items, open_collection, query, where_all


@pytest.fixture
def col(chroma_client, fake_ef, products):
    c = open_collection(chroma_client, "products", fake_ef)
    add_items(c, products)
    return c


def ids(hits):
    return [h["id"] for h in hits]


def test_single_condition(col):
    hits = query(col, "something to listen to music", n_results=5, where={"category": "audio"})
    print("audio:", ids(hits))
    assert sorted(ids(hits)) == ["p3", "p4"]


def test_and_condition(col):
    where = {"$and": [{"category": "audio"}, {"price": {"$lt": 100}}, {"in_stock": True}]}
    assert ids(query(col, "speaker", n_results=5, where=where)) == ["p4"]


def test_in_operator_and_get_with_filter(col):
    assert sorted(ids(query(col, "cooking", n_results=5, where={"category": {"$in": ["kitchen"]}}))) == ["p5", "p6"]
    out_of_stock = sorted(r["id"] for r in get_items(col, where={"in_stock": False}))
    print("out of stock:", out_of_stock)
    assert out_of_stock == ["p2", "p6"]


def test_where_document_contains(col):
    assert ids(query(col, "music", n_results=2, where_document={"$contains": "Bluetooth"})) == ["p4"]


def test_type_must_match(col):
    assert query(col, "laptop", n_results=5, where={"price": "899"}) == []      # str does not match int


def test_where_all_builder():
    assert where_all(doc_id="d1") == {"doc_id": "d1"}
    assert where_all(doc_id="d1", version=2) == {"$and": [{"doc_id": "d1"}, {"version": 2}]}
```

- **Expected output:** `audio: ['p3', 'p4']` · `out of stock: ['p2', 'p6']` · `6 passed`
- **Dependencies:** P4-08 · **Parallel:** no
- **Commit:** `feat(vectorstore): filter queries by metadata [TASK-M1-P4-09]`

---

## 4. Tasks — Subphase 4.2: per-user and Core-KB stores (M1-R15)

### Store design

| Collection | Class | `owner_type` / `owner_id` metadata | Who writes | Who reads |
|---|---|---|---|---|
| `user_<user_id>` | `UserDocumentStore(client, user_id)` | `user` / `<user_id>` | `EmbeddingService` for the owner's approved documents | only that user |
| `core_kb` | `CoreKBStore(client)` (subclass) | `core` / `""` | `EmbeddingService` with `owner_type="core"` | every user |

- The collection name is **derived** from `user_id`; there is no parameter to open another name, so Alice's store cannot be pointed at `user_bob`.
- `readable_stores(client, user_id)` returns `[UserDocumentStore(user_id), CoreKBStore()]`: a helper that encodes the Knowledge Isolation Principle (AI-23.6) for P4 tests and P6. Phase 5 does not depend on it; it queries `user_<id>` and `core_kb` with plain chromadb calls through its own dependencies, using the same naming rule.
- Chunk ids follow §3.7: `{doc_id}:v{version}:{chunk_index}`. P3 restarts `chunk_index` at 0 for each input Document, so a PDF parsed into pages yields several chunks with index 0. `add_chunks()` therefore overwrites `chunk_index` with `0…n-1` across the whole document (E5). The renumbering lives in the store, so `EmbeddingService` passes P3's output through unchanged.
- Replace (D8): `delete(where={"doc_id": doc_id})`, then `add` the new version. **Not** `upsert`: version 2 may have fewer chunks than version 1, and upsert would leave stale version 1 chunks behind.

### TASK-M1-P4-10 — `UserDocumentStore`: create, add, inspect, retrieve

- **Objective:** a class that owns one user's collection and can add a document's chunks, list documents and get a document's chunks.
- **Files:** create `AI/ai/vectorstore/store.py`; create `AI/tests/test-scripts/test_p4_10_user_store.py`.

```python
# AI/ai/vectorstore/store.py
import logging
import re

from chromadb.api import ClientAPI
from langchain_core.documents import Document

from ai.vectorstore import chroma_ops

log = logging.getLogger("ai.vectorstore")

# Chroma names must start and end with a letter or digit, so the id must end with one too.
USER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$")
CORE_KB_COLLECTION = "core_kb"
SCALAR = (str, int, float, bool)


def user_collection_name(user_id: str) -> str:
    if not USER_ID_RE.match(user_id or ""):
        raise ValueError(f"invalid user_id {user_id!r}")
    return f"user_{user_id}"


def chunk_id(doc_id: str, version: int, chunk_index: int) -> str:
    return f"{doc_id}:v{version}:{chunk_index}"


class UserDocumentStore:
    owner_type = "user"

    def __init__(self, client: ClientAPI, user_id: str, embedding_function=None):
        self.client = client
        self.owner_id = user_id
        self.name = user_collection_name(user_id)
        self.collection = chroma_ops.open_collection(client, self.name, embedding_function)

    def info(self) -> dict:
        return {"name": self.name, "count": self.collection.count()}

    def _metadata(self, chunk: Document, doc_id: str, version: int, index: int) -> dict:
        meta = {k: v for k, v in chunk.metadata.items() if isinstance(v, SCALAR)}   # §3.7: no None, no lists
        meta.update(chunk_index=index, doc_id=doc_id, version=version,
                    owner_type=self.owner_type, owner_id=self.owner_id)
        return meta

    def add_chunks(self, doc_id: str, version: int, chunks: list[Document]) -> list[str]:
        if not chunks:
            return []
        ids = [chunk_id(doc_id, version, i) for i in range(len(chunks))]
        self.collection.add(                                                   # Chroma §1.6
            ids=ids,
            documents=[c.page_content for c in chunks],
            metadatas=[self._metadata(c, doc_id, version, i) for i, c in enumerate(chunks)],
        )
        log.info("event=embedding.added collection=%s doc_id=%s version=%d chunks=%d",
                 self.name, doc_id, version, len(ids))
        return ids

    def get_document(self, doc_id: str) -> dict:
        res = self.collection.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])   # Chroma §1.5
        rows = sorted(zip(res["ids"], res["documents"], res["metadatas"]), key=lambda r: r[2]["chunk_index"])
        return {"ids": [r[0] for r in rows], "documents": [r[1] for r in rows], "metadatas": [r[2] for r in rows]}

    def list_documents(self) -> list[dict]:
        res = self.collection.get(include=["metadatas"])
        docs: dict[str, dict] = {}
        for m in res["metadatas"]:
            d = docs.setdefault(m["doc_id"], {"doc_id": m["doc_id"], "source": m.get("source", ""), "versions": set(), "chunks": 0})
            d["versions"].add(m["version"])
            d["chunks"] += 1
        return [{**d, "versions": sorted(d["versions"])} for d in sorted(docs.values(), key=lambda d: d["doc_id"])]
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_10_user_store.py
import pytest
from ai.vectorstore.store import UserDocumentStore, chunk_id, user_collection_name


def test_collection_name_rules():
    assert user_collection_name("alice") == "user_alice"
    for bad in ["", "ab", "Alice", "bob_", "../bob", "alice;bob", "x" * 41]:
        with pytest.raises(ValueError):
            user_collection_name(bad)


def test_create_add_inspect_retrieve(chroma_client, fake_ef, md_chunks):
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    assert store.info() == {"name": "user_alice", "count": 0}

    ids = store.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    print("ids:", ids)
    assert ids == [chunk_id("docA", 1, i) for i in range(4)] == ["docA:v1:0", "docA:v1:1", "docA:v1:2", "docA:v1:3"]

    got = store.get_document("docA")
    for i, d, m in zip(got["ids"], got["documents"], got["metadatas"]):
        print(i, "|", m["section"] or "(title)", "|", d.splitlines()[-1])
    m = got["metadatas"][1]
    assert (m["doc_id"], m["version"], m["owner_type"], m["owner_id"], m["chunk_index"]) == ("docA", 1, "user", "alice", 1)
    assert m["source"] == "greenhouse-policy-v1.md" and m["section"] == "## Watering schedule"
    assert "06:30" in got["documents"][1]

    print("documents:", store.list_documents())
    assert store.list_documents() == [{"doc_id": "docA", "source": "greenhouse-policy-v1.md", "versions": [1], "chunks": 4}]


def test_chunk_index_renumbered_across_pages(chroma_client, fake_ef):
    from langchain_core.documents import Document
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    pages = [Document(page_content=f"page {p} chunk {i}", metadata={"page": p, "chunk_index": i})
             for p in (0, 1) for i in (0, 1)]                      # P3 output: index restarts per page
    ids = store.add_chunks("docP", 1, pages)
    print("ids:", ids)
    assert ids == ["docP:v1:0", "docP:v1:1", "docP:v1:2", "docP:v1:3"]
    assert [m["chunk_index"] for m in store.get_document("docP")["metadatas"]] == [0, 1, 2, 3]


def test_non_scalar_metadata_is_dropped(chroma_client, fake_ef):
    from langchain_core.documents import Document
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    store.add_chunks("docB", 1, [Document(page_content="x", metadata={"tags": ["a"], "page": None, "source": "b.md"})])
    meta = store.get_document("docB")["metadatas"][0]
    assert "tags" not in meta and "page" not in meta and meta["source"] == "b.md"
```

- **Expected output:**

```
ids: ['docA:v1:0', 'docA:v1:1', 'docA:v1:2', 'docA:v1:3']
docA:v1:0 | (title) | Owner: alice. Fictional test document for Phase 4 (vector store). Version 1.
docA:v1:1 | ## Watering schedule | Each tomato bed receives 12 litres of water per cycle.
docA:v1:2 | ## Sensors | The Hydra-7 sensor reports every 20 minutes.
docA:v1:3 | ## Responsible people | Valve faults are reported to Orin Castellano before 09:00.
documents: [{'doc_id': 'docA', 'source': 'greenhouse-policy-v1.md', 'versions': [1], 'chunks': 4}]
… | INFO  | ai.vectorstore | event=embedding.added collection=user_alice doc_id=docA version=1 chunks=4
ids: ['docP:v1:0', 'docP:v1:1', 'docP:v1:2', 'docP:v1:3']
4 passed
```

- **Dependencies:** P4-09 · **Parallel:** no
- **Commit:** `feat(vectorstore): add UserDocumentStore [TASK-M1-P4-10]`

### TASK-M1-P4-11 — `UserDocumentStore`: update, delete, replace

- **Objective:** update one chunk, delete all chunks of a document, replace a document with a new version (D8), and drop the collection.
- **Files:** modify `AI/ai/vectorstore/store.py`; create `AI/tests/test-scripts/test_p4_11_store_replace.py`.

```python
# AI/ai/vectorstore/store.py  (methods added to UserDocumentStore)
    def update_chunk(self, item_id: str, *, text: str | None = None, metadata: dict | None = None) -> None:
        current = self.collection.get(ids=[item_id], include=["metadatas"])
        if not current["ids"]:
            raise KeyError(item_id)                                # Chroma would ignore it silently
        meta = None
        if metadata:
            meta = {**current["metadatas"][0], **metadata,
                    "owner_type": self.owner_type, "owner_id": self.owner_id}   # ownership cannot be edited
        chroma_ops.update_items(self.collection, [item_id],
                                documents=[text] if text is not None else None,
                                metadatas=[meta] if meta else None)

    def delete_document(self, doc_id: str) -> int:
        n = len(self.collection.get(where={"doc_id": doc_id}, include=["metadatas"])["ids"])
        if n:
            self.collection.delete(where={"doc_id": doc_id})        # Chroma §1.7
        log.info("event=embedding.deleted collection=%s doc_id=%s removed=%d", self.name, doc_id, n)
        return n

    def replace_document(self, doc_id: str, version: int, chunks: list[Document]) -> dict:
        removed = self.delete_document(doc_id)
        ids = self.add_chunks(doc_id, version, chunks)
        return {"removed": removed, "added": len(ids), "ids": ids}

    def drop(self) -> None:
        chroma_ops.delete_collection(self.client, self.name)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_11_store_replace.py
import pytest
from ai.vectorstore.store import UserDocumentStore


@pytest.fixture
def store(chroma_client, fake_ef, md_chunks):
    s = UserDocumentStore(chroma_client, "alice", fake_ef)
    s.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    return s


def test_replace_removes_v1_and_adds_v2(store, md_chunks, caplog):
    caplog.set_level("INFO")
    result = store.replace_document("docA", 2, md_chunks("alice/greenhouse-policy-v2.md"))
    got = store.get_document("docA")
    print("result:", result)
    print("versions:", sorted({m["version"] for m in got["metadatas"]}), "| watering:", got["documents"][1].splitlines()[-2])
    assert result["removed"] == 4 and result["added"] == 4
    assert {m["version"] for m in got["metadatas"]} == {2}
    assert all(i.startswith("docA:v2:") for i in got["ids"])
    text = "\n".join(got["documents"])
    assert "05:15" in text and "06:30" not in text and "Orin Castellano" not in text
    assert store.info()["count"] == 4
    assert caplog.text.index("event=embedding.deleted") < caplog.text.index("event=embedding.added")


def test_replace_with_fewer_chunks_leaves_no_stale_chunks(store, md_chunks):
    store.replace_document("docA", 2, md_chunks("alice/greenhouse-policy-v2.md")[:2])
    assert store.info()["count"] == 2


def test_update_chunk_keeps_ownership(store):
    store.update_chunk("docA:v1:1", metadata={"section": "## Watering", "owner_id": "bob"})
    meta = store.get_document("docA")["metadatas"][1]
    assert meta["section"] == "## Watering" and meta["owner_id"] == "alice"
    with pytest.raises(KeyError):
        store.update_chunk("docA:v9:0", text="nope")


def test_delete_document_and_drop(store, chroma_client):
    assert store.delete_document("missing") == 0
    assert store.delete_document("docA") == 4 and store.info()["count"] == 0
    store.drop()
    assert "user_alice" not in [c.name for c in chroma_client.list_collections()]
```

- **Expected output / log:**

```
result: {'removed': 4, 'added': 4, 'ids': ['docA:v2:0', 'docA:v2:1', 'docA:v2:2', 'docA:v2:3']}
versions: [2] | watering: The Lumen Greenhouse waters the tomato beds every day at 05:15.
… | INFO  | ai.vectorstore | event=embedding.deleted collection=user_alice doc_id=docA removed=4
… | INFO  | ai.vectorstore | event=embedding.added collection=user_alice doc_id=docA version=2 chunks=4
4 passed
```

- **Dependencies:** P4-10 · **Parallel:** no
- **Commit:** `feat(vectorstore): replace document versions in store [TASK-M1-P4-11]`

### TASK-M1-P4-12 — Query, `CoreKBStore` and `readable_stores`

- **Objective:** let a store answer similarity queries, add the shared `core_kb` store, and give Phase 5 the list of stores a user may read.
- **Files:** modify `AI/ai/vectorstore/store.py`; create `AI/tests/test-scripts/test_p4_12_core_kb.py`.

```python
# AI/ai/vectorstore/store.py  (append)
    # method on UserDocumentStore
    def query(self, text: str, n_results: int = 4, where: dict | None = None) -> list[dict]:
        hits = chroma_ops.query(self.collection, text, n_results=n_results, where=where)   # Chroma §1.8/1.9
        for h in hits:
            h["collection"] = self.name
        return hits


class CoreKBStore(UserDocumentStore):
    """The one shared collection. Same API; owner_type='core', owner_id='' (§3.7)."""
    owner_type = "core"

    def __init__(self, client: ClientAPI, embedding_function=None):
        self.client = client
        self.owner_id = ""
        self.name = CORE_KB_COLLECTION
        self.collection = chroma_ops.open_collection(client, self.name, embedding_function)


def readable_stores(client: ClientAPI, user_id: str, embedding_function=None) -> list[UserDocumentStore]:
    """Knowledge Isolation Principle: a user reads their own collection plus core_kb, nothing else."""
    return [UserDocumentStore(client, user_id, embedding_function), CoreKBStore(client, embedding_function)]
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_12_core_kb.py
from ai.vectorstore.store import CoreKBStore, UserDocumentStore, readable_stores


def test_core_store_metadata(chroma_client, fake_ef, md_chunks):
    core = CoreKBStore(chroma_client, fake_ef)
    core.add_chunks("coreH", 1, md_chunks("core-kb/tessellate-holidays.md"))
    m = core.get_document("coreH")["metadatas"][0]
    print("core:", core.info(), "| owner:", (m["owner_type"], m["owner_id"]))
    assert core.info() == {"name": "core_kb", "count": 3}      # title + two '##' sections
    assert (m["owner_type"], m["owner_id"]) == ("core", "")


def test_query_user_store(chroma_client, fake_ef, md_chunks):
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    store.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    hits = store.query("Which sensor measures soil moisture?", n_results=2)
    for h in hits:
        print(f"{h['distance']:.3f} | {h['collection']} | {h['id']} | {h['metadata']['section']}")
    assert hits[0]["id"] == "docA:v1:2" and hits[0]["collection"] == "user_alice"


def test_readable_stores_for_alice(chroma_client, fake_ef):
    names = [s.name for s in readable_stores(chroma_client, "alice", fake_ef)]
    print("alice reads:", names)
    assert names == ["user_alice", "core_kb"]
```

- **Expected output:**

```
core: {'name': 'core_kb', 'count': 3} | owner: ('core', '')
0.631 | user_alice | docA:v1:2 | ## Sensors
0.864 | user_alice | docA:v1:3 | ## Responsible people
alice reads: ['user_alice', 'core_kb']
3 passed
```

- **Dependencies:** P4-11 · **Parallel:** no
- **Commit:** `feat(vectorstore): add core KB store and readable stores [TASK-M1-P4-12]`

### TASK-M1-P4-13 — Cross-user isolation test

- **Objective:** prove that a user's readable stores never return another user's chunks, and that every user can read `core_kb` (AI-23.6, Knowledge Isolation Principle).
- **Files:** create `AI/tests/test-scripts/test_p4_13_isolation.py` (test only, no production change).

```python
# AI/tests/test-scripts/test_p4_13_isolation.py
import pytest
from ai.vectorstore.store import CoreKBStore, UserDocumentStore, readable_stores


@pytest.fixture
def populated(chroma_client, fake_ef, md_chunks):
    UserDocumentStore(chroma_client, "alice", fake_ef).add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    UserDocumentStore(chroma_client, "bob", fake_ef).add_chunks("docB", 1, md_chunks("bob/harbor-ferry-schedule.md"))
    CoreKBStore(chroma_client, fake_ef).add_chunks("coreH", 1, md_chunks("core-kb/tessellate-holidays.md"))
    return chroma_client


def search_as(client, user_id, ef, text):
    return [h for s in readable_stores(client, user_id, ef) for h in s.query(text, n_results=10)]


def test_alice_never_sees_bob(populated, fake_ef):
    hits = search_as(populated, "alice", fake_ef, "MV Quillon ferry Pier 9 captain Ysolde Marrick fare crowns")
    for h in hits:
        print("alice ->", h["collection"], h["id"], h["metadata"]["owner_id"] or "(core)")
    assert hits, "alice still gets her own and core chunks"
    assert {h["metadata"]["owner_id"] for h in hits} <= {"alice", ""}
    assert {h["collection"] for h in hits} <= {"user_alice", "core_kb"}
    assert not any("Quillon" in h["document"] for h in hits)


def test_bob_never_sees_alice(populated, fake_ef):
    hits = search_as(populated, "bob", fake_ef, "Hydra-7 sensor tomato beds Orin Castellano")
    assert {h["metadata"]["owner_id"] for h in hits} <= {"bob", ""}
    assert not any("Hydra" in h["document"] for h in hits)


def test_both_users_read_core_kb(populated, fake_ef):
    for user in ("alice", "bob"):
        top = [h for h in search_as(populated, user, fake_ef, "Founders' Day holiday Tessellate Labs") if h["collection"] == "core_kb"]
        print(user, "core top:", [h["id"] for h in top])
        assert any("14 March" in h["document"] for h in top)


def test_store_cannot_target_another_collection(populated, fake_ef):
    with pytest.raises(ValueError):
        UserDocumentStore(populated, "user_bob/../bob", fake_ef)
    assert UserDocumentStore(populated, "alice", fake_ef).name == "user_alice"
```

- **Expected output:**

```
alice -> user_alice docA:v1:3 alice
…                                            (4 alice chunks, 3 core chunks, no user_bob)
alice -> core_kb coreH:v1:2 (core)
alice core top: ['coreH:v1:0', 'coreH:v1:1', 'coreH:v1:2']
bob core top: ['coreH:v1:0', 'coreH:v1:1', 'coreH:v1:2']
4 passed
```

- **Dependencies:** P4-12 · **Parallel:** no (it can be written alongside P4-12, since it reads only the interface)
- **Commit:** `test(vectorstore): prove cross-user store isolation [TASK-M1-P4-13]`

---

## 5. Tasks — Subphase 4.3: backend-facing wrappers (M1-R16)

### Use-case contracts

```
UC-1  POST /api/files (alice, greenhouse-policy.md = v1 bytes)          → doc_id=D, version=1, status=uploaded
      POST /api/files/D/approve-embedding (alice)                         → {doc_id:D, version:1, status:"embedded", chunk_count:N}
UC-2  PUT  /api/files/D (alice, greenhouse-policy.md = v2 bytes)          → version=2, status=uploaded (v1 file archived by P1A)
      POST /api/files/D/approve-embedding (alice)                         → {doc_id:D, version:2, status:"embedded", chunk_count:N}
      user_alice now holds only ids D:v2:*, every metadata version == 2
```

Inside `POST /ai/documents/embed`, **fetch, parse and chunk happen before any delete**. If the backend fetch or parsing fails, the previous version stays searchable.

**Chunking strategy by file type.** The service picks the P3 strategy from the `file_type` that the P2 parser sets in each `Document`'s metadata (decision recorded in the Phase 3 plan, open question 3):

| `file_type` | Strategy | Why |
|---|---|---|
| `md`, `html`, `web` | `recursive_section` | These sources have headings; splitting at section boundaries keeps a fact together with its heading and fills the `section` metadata that P6 cites |
| `pdf`, `svg` | `recursive_paragraph` | Extracted PDF text and SVG summaries have no markdown headings, so `section` would stay empty; paragraph splitting is the plain, honest choice |
| anything else | `recursive_section` | fallback (`DEFAULT_STRATEGY`) |

Both are deterministic and offline. `semantic` would call the embedding model a second time at chunk time, and `token` ignores structure, so neither is a default. `EmbeddingService(strategy=...)` still overrides the choice for every file, so P6 can change it in one place. (Note: parsed `html` is a single line with no `#` headings, so for it `recursive_section` also gives an empty `section`; the Phase 2 parser would have to keep headings to change that.)

### Full expected log sequence (UC-1 then UC-2, from P4-19)

`D` = the 12-character `doc_id`; `N` = chunk count from the real P3 `recursive_section` splitter with the default size: **N = 1** for both greenhouse files (see "Chunk counts"). Pass `chunk_size` on the embed request (P4-21/22) to get more chunks; the log then shows `chunk_size=<n>`. Setup lines (`db.initialized`, `user.created`) are omitted. The test prints every line containing `event=`, so the real output also has `collection.opened`, `file.content_read` (backend), `parse.done` (P2) and `chunk.done` (P3); the assertion filters them out and checks only the `FLOW` events in order.

```
INFO  | backend.files     | event=file.uploaded user=alice doc_id=D filename=greenhouse-policy.md version=1 size=540 path=Knowledge/User-Workspace/alice/uploads/greenhouse-policy.md …
INFO  | backend.files     | event=file.embedding_approved user=alice doc_id=D version=1
INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=D version=1
INFO  | ai.vectorstore    | event=collection.opened name=user_alice count=0
INFO  | ai.vectorstore    | event=embedding.started collection=user_alice doc_id=D version=1 filename=greenhouse-policy.md
INFO  | backend.files     | event=file.content_read user=alice doc_id=D version=1 bytes=540
INFO  | ai.backend_client | event=backend.file_fetched doc_id=D user=alice bytes=540
INFO  | ai.parsers        | event=parse.done source=greenhouse-policy.md file_type=md documents=1 chars=522
INFO  | ai.chunking       | event=chunk.done strategy=recursive_section input_docs=1 chunks=1
INFO  | ai.vectorstore    | event=embedding.chunked doc_id=D strategy=recursive_section chunks=1 chunk_size=default chunk_overlap=default
INFO  | ai.vectorstore    | event=embedding.deleted collection=user_alice doc_id=D removed=0
INFO  | ai.vectorstore    | event=embedding.added collection=user_alice doc_id=D version=1 chunks=1
INFO  | ai.vectorstore    | event=embedding.verified collection=user_alice doc_id=D count=1 versions=[1] ids=D:v1:0
INFO  | backend.files     | event=file.embedded user=alice doc_id=D version=1 chunks=1
INFO  | backend.files     | event=file.replaced user=alice doc_id=D filename=greenhouse-policy.md version=2 … archived=Knowledge/User-Workspace/alice/archive/v1/greenhouse-policy.md …
INFO  | backend.files     | event=file.embedding_approved user=alice doc_id=D version=2
INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=D version=2
INFO  | ai.vectorstore    | event=collection.opened name=user_alice count=1
INFO  | ai.vectorstore    | event=embedding.started collection=user_alice doc_id=D version=2 filename=greenhouse-policy.md
INFO  | backend.files     | event=file.content_read user=alice doc_id=D version=2 bytes=553
INFO  | ai.backend_client | event=backend.file_fetched doc_id=D user=alice bytes=553
INFO  | ai.parsers        | event=parse.done source=greenhouse-policy.md file_type=md documents=1 chars=535
INFO  | ai.chunking       | event=chunk.done strategy=recursive_section input_docs=1 chunks=1
INFO  | ai.vectorstore    | event=embedding.chunked doc_id=D strategy=recursive_section chunks=1 chunk_size=default chunk_overlap=default
INFO  | ai.vectorstore    | event=embedding.deleted collection=user_alice doc_id=D removed=1
INFO  | ai.vectorstore    | event=embedding.added collection=user_alice doc_id=D version=2 chunks=1
INFO  | ai.vectorstore    | event=embedding.verified collection=user_alice doc_id=D count=1 versions=[2] ids=D:v2:0
INFO  | backend.files     | event=file.embedded user=alice doc_id=D version=2 chunks=1
```

`file.uploaded` and `file.replaced` are owned by P1A. Their exact keys may differ; P4-19 asserts only on `event=<name>` and `doc_id`.

### TASK-M1-P4-14 — `BackendClient.get_file_content` (AI → backend)

- **Objective:** the AI service reads an uploaded file's bytes through the backend API as the owner, never from the disk folders directly (D3).
- **Files:** create `AI/ai/backend_client.py`; create `AI/tests/test-scripts/test_p4_14_backend_client.py`.

```python
# AI/ai/backend_client.py
import logging

import requests

from ai.config import get_settings

log = logging.getLogger("ai.backend_client")


class BackendError(RuntimeError):
    pass


class BackendClient:
    """http is anything with .request(method, url, **kw): the requests module, a requests.Session,
    a fake, or a FastAPI TestClient (P6 injects one; TestClient.request takes the same arguments)."""

    def __init__(self, base_url: str | None = None, http=requests, timeout: float = 30):
        self.base_url = (base_url or get_settings().backend_url).rstrip("/")
        self.http = http
        self.timeout = timeout

    def get_file_content(self, doc_id: str, user_id: str) -> bytes:
        url = f"{self.base_url}/api/files/{doc_id}/content"
        try:
            r = self.http.request("GET", url, headers={"X-User-Id": user_id}, timeout=self.timeout)
        except requests.RequestException as exc:
            log.error("event=backend.unreachable doc_id=%s error=%s", doc_id, type(exc).__name__)
            raise BackendError(f"GET {url} -> unreachable") from exc
        if r.status_code != 200:
            log.warning("event=backend.file_fetch_failed doc_id=%s user=%s status=%d", doc_id, user_id, r.status_code)
            raise BackendError(f"GET {url} -> {r.status_code}")
        log.info("event=backend.file_fetched doc_id=%s user=%s bytes=%d", doc_id, user_id, len(r.content))
        return r.content
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p4_14_backend_client.py
import pytest
import requests
from ai.backend_client import BackendClient, BackendError


class FakeResponse:
    def __init__(self, status_code, content=b""):
        self.status_code, self.content = status_code, content


class FakeHttp:
    """Replaces the requests module: records calls, returns one response or raises `error`."""

    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if self.error is not None:
            raise self.error
        return self.response


def test_fetch_sends_owner_header(caplog):
    caplog.set_level("INFO")
    http = FakeHttp(FakeResponse(200, b"# Lumen Greenhouse"))
    data = BackendClient("http://be:8001/", http=http).get_file_content("abc123", "alice")
    print("request:", http.calls[0], "| bytes:", len(data))
    assert http.calls == [{"method": "GET", "url": "http://be:8001/api/files/abc123/content",
                           "headers": {"X-User-Id": "alice"}, "timeout": 30}]
    assert "event=backend.file_fetched doc_id=abc123 user=alice bytes=18" in caplog.text


def test_non_200_raises():
    with pytest.raises(BackendError):
        BackendClient("http://be:8001", http=FakeHttp(FakeResponse(404))).get_file_content("nope", "alice")


def test_unreachable_backend_raises():
    with pytest.raises(BackendError):
        BackendClient("http://be:8001", http=FakeHttp(error=requests.ConnectionError())).get_file_content("x", "alice")
```

- **Expected output:** `request: {'method': 'GET', 'url': 'http://be:8001/api/files/abc123/content', 'headers': {'X-User-Id': 'alice'}, 'timeout': 30} | bytes: 18` · `3 passed`
- **Dependencies:** P0-02, P0-05 · **Parallel:** **yes** (with 4.1, 4.2, 4.3c)
- **Commit:** `feat(ai): add backend client to fetch file content [TASK-M1-P4-14]`

### TASK-M1-P4-15 — `EmbeddingService` (fetch → parse → chunk → replace → verify)

- **Objective:** one AI-side wrapper that embeds an approved document version into the right collection and logs a read-back of what was stored.
- **Files:** create `AI/ai/vectorstore/service.py`; create `AI/tests/test-scripts/test_p4_15_service.py`.

```python
# AI/ai/vectorstore/service.py
import logging
import tempfile
from pathlib import Path

from chromadb.api import ClientAPI
from langchain_core.documents import Document

from ai.backend_client import BackendClient
from ai.vectorstore import chroma_ops
from ai.vectorstore.store import CoreKBStore, UserDocumentStore

log = logging.getLogger("ai.vectorstore")
DEFAULT_STRATEGY = "recursive_section"          # fallback for an unknown file_type
STRATEGY_BY_FILE_TYPE = {"md": "recursive_section", "html": "recursive_section", "web": "recursive_section",
                         "pdf": "recursive_paragraph", "svg": "recursive_paragraph"}


def strategy_for(documents: list[Document]) -> str:
    file_type = documents[0].metadata.get("file_type", "") if documents else ""
    return STRATEGY_BY_FILE_TYPE.get(file_type, DEFAULT_STRATEGY)


class EmptyDocumentError(ValueError):
    pass


def default_parse(path: Path) -> list[Document]:
    from ai.parsers import parse                       # Phase 2: parse(path_or_url) -> list[Document]
    return parse(str(path))


def default_chunk(documents: list[Document], strategy: str) -> list[Document]:
    from ai.chunking import chunk                      # Phase 3: chunk(documents, strategy, **params)
    return chunk(documents, strategy)
    # P3 restarts chunk_index at 0 for each input Document (each PDF page). E5: the store's
    # add_chunks() renumbers 0..n-1 across the whole document, so chunk ids stay unique.


class EmbeddingService:
    def __init__(self, client: ClientAPI, embedding_function=None, backend: BackendClient | None = None,
                 parse_fn=default_parse, chunk_fn=default_chunk, strategy: str | None = None):
        self.client = client
        self.ef = embedding_function
        self.backend = backend or BackendClient()
        self.parse_fn, self.chunk_fn, self.strategy = parse_fn, chunk_fn, strategy   # strategy=None: choose by file_type

    def store_for(self, owner_type: str, owner_id: str) -> UserDocumentStore:
        if owner_type == "user":
            return UserDocumentStore(self.client, owner_id, self.ef)
        if owner_type == "core":
            return CoreKBStore(self.client, self.ef)
        raise ValueError(f"unknown owner_type {owner_type!r}")

    def embed_document(self, owner_type: str, owner_id: str, doc_id: str, version: int, filename: str,
                       source_user_id: str | None = None) -> dict:
        store = self.store_for(owner_type, owner_id)
        log.info("event=embedding.started collection=%s doc_id=%s version=%d filename=%s",
                 store.name, doc_id, version, filename)
        data = self.backend.get_file_content(doc_id, source_user_id or owner_id)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / Path(filename).name        # keep the name so P2 sets metadata source=filename
            path.write_bytes(data)
            documents = self.parse_fn(path)
            strategy = self.strategy or strategy_for(documents)
            chunks = self.chunk_fn(documents, strategy)
        log.info("event=embedding.chunked doc_id=%s strategy=%s chunks=%d", doc_id, strategy, len(chunks))
        if not chunks:
            raise EmptyDocumentError(f"{filename}: no text to embed")
        result = store.replace_document(doc_id, version, chunks)     # D8: delete where doc_id, then add
        self.verify(store, doc_id)
        return {"collection": store.name, "doc_id": doc_id, "version": version, "chunk_count": result["added"]}

    def verify(self, store: UserDocumentStore, doc_id: str) -> dict:
        got = store.get_document(doc_id)                               # Chroma §1.5 get(where=...)
        versions = sorted({m["version"] for m in got["metadatas"]})
        log.info("event=embedding.verified collection=%s doc_id=%s count=%d versions=%s ids=%s",
                 store.name, doc_id, len(got["ids"]), versions, ",".join(got["ids"]))
        return {"count": len(got["ids"]), "versions": versions, "ids": got["ids"]}

    def delete_document(self, owner_type: str, owner_id: str, doc_id: str) -> int:
        return self.store_for(owner_type, owner_id).delete_document(doc_id)

    def list_collections(self) -> list[dict]:
        return chroma_ops.list_collections(self.client)

    def collection_items(self, name: str, doc_id: str | None = None) -> dict | None:
        if name not in [c.name for c in self.client.list_collections()]:
            return None
        col = chroma_ops.get_existing_collection(self.client, name, self.ef)
        res = col.get(where={"doc_id": doc_id} if doc_id else None, include=["documents", "metadatas"])
        return {"ids": res["ids"], "documents": res["documents"], "metadatas": res["metadatas"]}
```

- **Tests** (offline: fake backend + fake embeddings; the real P2 `parse` and P3 `chunk` run on the test Markdown):

```python
# AI/tests/test-scripts/test_p4_15_service.py
import re
from pathlib import Path

import pytest
from conftest import FakeBackendClient
from ai.backend_client import BackendError
from ai.vectorstore.service import EmbeddingService

EVENTS = ["embedding.started", "embedding.chunked",          # no backend.file_fetched: FakeBackendClient does not log it
          "embedding.deleted", "embedding.added", "embedding.verified"]


def events(caplog):
    return [m.group(1) for r in caplog.records if (m := re.search(r"event=(\S+)", r.getMessage()))]


@pytest.fixture
def backend(asset_bytes):
    return FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")})


def test_uc1_then_uc2(chroma_client, fake_ef, backend, asset_bytes, caplog):
    caplog.set_level("INFO")
    svc = EmbeddingService(chroma_client, fake_ef, backend)

    r1 = svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    items = svc.collection_items("user_alice", "D1")
    print("UC-1:", r1, "| versions:", {m["version"] for m in items["metadatas"]})
    assert r1["collection"] == "user_alice" and r1["chunk_count"] >= 1
    assert r1["chunk_count"] == len(items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {1}
    assert any("06:30" in d for d in items["documents"])
    assert items["metadatas"][0]["source"] == "greenhouse-policy.md"
    assert backend.calls == [("D1", "alice")]

    backend.files["D1"] = asset_bytes("alice/greenhouse-policy-v2.md")       # user replaced the file
    r2 = svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    items = svc.collection_items("user_alice", "D1")
    print("UC-2:", r2, "| ids:", items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {2}
    assert all(i.startswith("D1:v2:") for i in items["ids"])
    text = "\n".join(items["documents"])
    assert "05:15" in text and "Petra Vlasic" in text and "06:30" not in text

    seq = [e for e in events(caplog) if e in EVENTS]
    print("events:", seq)
    assert seq == EVENTS + EVENTS


P2_ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p2-parsers"


def test_strategy_follows_file_type(chroma_client, fake_ef):
    backend = FakeBackendClient({"P1": (P2_ASSETS / "quarterly-safety-report.pdf").read_bytes()})
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    svc.embed_document("user", "alice", "P1", 1, "quarterly-safety-report.pdf")
    items = svc.collection_items("user_alice", "P1")
    print("pdf ->", {m["strategy"] for m in items["metadatas"]}, sorted(items["ids"]))
    assert {m["strategy"] for m in items["metadatas"]} == {"recursive_paragraph"}      # pdf
    assert sorted(items["ids"]) == ["P1:v1:0", "P1:v1:1", "P1:v1:2"]                    # E5: unique across pages
    md = EmbeddingService(chroma_client, fake_ef, FakeBackendClient({"M1": (P2_ASSETS / "drone-maintenance-guide.md").read_bytes()}))
    md.embed_document("user", "alice", "M1", 1, "drone-maintenance-guide.md")
    assert {m["strategy"] for m in md.collection_items("user_alice", "M1")["metadatas"]} == {"recursive_section"}


def test_fetch_failure_keeps_previous_version(chroma_client, fake_ef, backend):
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    del backend.files["D1"]
    with pytest.raises(BackendError):
        svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    assert {m["version"] for m in svc.collection_items("user_alice", "D1")["metadatas"]} == {1}


def test_core_document_goes_to_core_kb(chroma_client, fake_ef, asset_bytes):
    backend = FakeBackendClient({"H1": asset_bytes("core-kb/tessellate-holidays.md")})
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    r = svc.embed_document("core", "", "H1", 1, "tessellate-holidays.md", source_user_id="carol")
    meta = svc.collection_items("core_kb", "H1")["metadatas"][0]
    assert r["collection"] == "core_kb" and (meta["owner_type"], meta["owner_id"]) == ("core", "")
    assert backend.calls == [("H1", "carol")]


def test_unknown_collection_and_bad_owner(chroma_client, fake_ef, backend):
    svc = EmbeddingService(chroma_client, fake_ef, backend)
    assert svc.collection_items("user_nobody") is None
    with pytest.raises(ValueError):
        svc.embed_document("team", "x", "D1", 1, "a.md")
```

- **Run / expected output:**

```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_15_service.py -s -v
```

```
UC-1: {'collection': 'user_alice', 'doc_id': 'D1', 'version': 1, 'chunk_count': 1} | versions: {1}
UC-2: {'collection': 'user_alice', 'doc_id': 'D1', 'version': 2, 'chunk_count': 1} | ids: ['D1:v2:0']
events: ['embedding.started', 'embedding.chunked', 'embedding.deleted', 'embedding.added', 'embedding.verified', 'embedding.started', 'embedding.chunked', 'embedding.deleted', 'embedding.added', 'embedding.verified']
pdf -> {'recursive_paragraph'} ['P1:v1:0', 'P1:v1:1', 'P1:v1:2']
5 passed
```

- **Dependencies:** P4-12, P4-14, P2 (`parse`), P3 (`chunk`; `recursive_section` and `recursive_paragraph`) · **Parallel:** no
- **Commit:** `feat(vectorstore): add embedding service [TASK-M1-P4-15]`

### TASK-M1-P4-16 — AI routes for documents and collections

- **Objective:** expose the §3.4 endpoints `POST /ai/documents/embed`, `DELETE /ai/documents/{doc_id}`, `GET /ai/collections`, `GET /ai/collections/{name}/items`.
- **Files:** create `AI/ai/api/deps.py` (FastAPI dependencies that P6 overrides), `AI/ai/api/routes_documents.py`; modify `AI/ai/api/app.py` (`app.include_router(routes_documents.router)`); create `AI/tests/test-scripts/test_p4_16_routes_documents.py`.

```python
# AI/ai/api/deps.py
from functools import lru_cache

from chromadb.api import ClientAPI
from fastapi import Depends

from ai.backend_client import BackendClient
from ai.vectorstore.client import connect
from ai.vectorstore.service import EmbeddingService


@lru_cache
def get_chroma_client() -> ClientAPI:
    return connect()                                    # one PersistentClient at CHROMA_PATH per process


def get_backend_client() -> BackendClient:
    return BackendClient()                              # P6 overrides: BackendClient(url, http=backend_testclient)


def get_embedding_service(client: ClientAPI = Depends(get_chroma_client),
                          backend: BackendClient = Depends(get_backend_client)) -> EmbeddingService:
    return EmbeddingService(client, backend=backend)    # embedding_function=None -> real factory (P1B)
```

```python
# AI/ai/api/routes_documents.py
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ai.api.deps import get_embedding_service
from ai.backend_client import BackendError
from ai.vectorstore.service import EmbeddingService, EmptyDocumentError

router = APIRouter(prefix="/ai")


class EmbedRequest(BaseModel):
    owner_type: Literal["user", "core"]
    owner_id: str = ""
    doc_id: str
    version: int
    filename: str
    source_user_id: str | None = None                   # contract extension: whose X-User-Id fetches the file


@router.post("/documents/embed")
def embed_document(req: EmbedRequest, svc: EmbeddingService = Depends(get_embedding_service)):
    try:
        return svc.embed_document(**req.model_dump())
    except BackendError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except (EmptyDocumentError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, owner_type: Literal["user", "core"], owner_id: str = "",
                    svc: EmbeddingService = Depends(get_embedding_service)):
    try:
        return {"deleted": svc.delete_document(owner_type, owner_id, doc_id)}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/collections")
def list_collections(svc: EmbeddingService = Depends(get_embedding_service)):
    return svc.list_collections()


@router.get("/collections/{name}/items")
def collection_items(name: str, doc_id: str | None = None, svc: EmbeddingService = Depends(get_embedding_service)):
    items = svc.collection_items(name, doc_id)
    if items is None:
        raise HTTPException(status_code=404, detail="collection not found")
    return items
```

  These routes are internal: only the backend calls them. The backend never forwards `/ai/collections*` to a user in M1.
  Tests override either `get_embedding_service` (whole service) or `get_chroma_client` / `get_backend_client` (pieces), as P6's harness does. `from ai.api.routes_documents import get_embedding_service` returns the same function object as `ai.api.deps`, so overrides work with either import path.
- **Tests:**

```python
# AI/tests/test-scripts/test_p4_16_routes_documents.py
import pytest
from fastapi.testclient import TestClient
from conftest import FakeBackendClient
from ai.api.app import create_app
from ai.api.deps import get_embedding_service
from ai.vectorstore.service import EmbeddingService


@pytest.fixture
def api(chroma_client, fake_ef, asset_bytes):
    app = create_app()
    svc = EmbeddingService(chroma_client, fake_ef, FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")}))
    app.dependency_overrides[get_embedding_service] = lambda: svc
    return TestClient(app)


BODY = {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 1, "filename": "greenhouse-policy.md"}


def test_embed_list_items_delete(api):
    r = api.post("/ai/documents/embed", json=BODY)
    print("embed:", r.status_code, r.json())
    assert r.status_code == 200 and r.json()["collection"] == "user_alice"
    n = r.json()["chunk_count"]

    cols = api.get("/ai/collections").json()
    print("collections:", cols)
    assert {"name": "user_alice", "count": n} in cols

    items = api.get("/ai/collections/user_alice/items", params={"doc_id": "D1"}).json()
    assert len(items["ids"]) == n and items["ids"][0] == "D1:v1:0"

    assert api.delete("/ai/documents/D1", params={"owner_type": "user", "owner_id": "alice"}).json() == {"deleted": n}


def test_errors(api):
    assert api.post("/ai/documents/embed", json={**BODY, "doc_id": "missing"}).status_code == 502
    assert api.post("/ai/documents/embed", json={**BODY, "owner_id": "Bad Id"}).status_code == 422
    assert api.post("/ai/documents/embed", json={**BODY, "owner_type": "team"}).status_code == 422
    assert api.get("/ai/collections/user_nobody/items").status_code == 404
```

- **Expected output:**

```
embed: 200 {'collection': 'user_alice', 'doc_id': 'D1', 'version': 1, 'chunk_count': 1}
collections: [{'name': 'user_alice', 'count': 1}]
2 passed
```

- **Dependencies:** P4-15, P0-06 · **Parallel:** no
- **Commit:** `feat(api): add document embed and collection routes [TASK-M1-P4-16]`

### TASK-M1-P4-17 — Backend `AIClient.embed_document`

- **Objective:** the backend's only outbound call for embedding: `POST {AI_SERVICE_URL}/ai/documents/embed`. No AI package is imported.
- **Files:** modify `backend/app/ai_client.py` (created by P1B); create `backend/tests/test_ai_client_embed.py`.

```python
# backend/app/ai_client.py  (method added to P1B's AIClient(base_url, http=requests, timeout=60.0))
    def embed_document(self, owner_id: str, doc_id: str, version: int, filename: str) -> dict:
        payload = {"owner_type": "user", "owner_id": owner_id, "doc_id": doc_id,
                   "version": version, "filename": filename}
        log.info("event=embedding.requested user=%s doc_id=%s version=%d", owner_id, doc_id, version)
        try:
            return self._post("/ai/documents/embed", owner_id, payload)   # self.http.request("POST", ...)
        except AIServiceError as exc:
            log.warning("event=embedding.failed user=%s doc_id=%s status=%d detail=%s",
                        owner_id, doc_id, exc.status_code, exc.detail)
            raise
```

  `_post` (P1B) sends `X-User-Id: <owner>`, uses `self.timeout` (60 s, enough for the M1 test documents), and turns non-200 responses and network errors into `AIServiceError(status_code, detail)`. Module-level `requests` is never called directly, so tests and P6 can inject `http`.
- **Tests:**

```python
# backend/tests/test_ai_client_embed.py
import pytest
from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse          # P1B test helper

OK = {"collection": "user_alice", "doc_id": "D1", "version": 2, "chunk_count": 4}


def test_embed_posts_contract_payload(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, OK)])
    out = AIClient("http://ai:8002", http=http).embed_document("alice", "D1", 2, "greenhouse-policy.md")
    call = http.calls[0]
    print("sent:", call, "| got:", out)
    assert call["method"] == "POST" and call["url"] == "http://ai:8002/ai/documents/embed"
    assert call["json"] == {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 2, "filename": "greenhouse-policy.md"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert out == OK
    assert "event=embedding.requested user=alice doc_id=D1 version=2" in caplog.text


def test_embed_error_keeps_status(caplog):
    http = FakeHttp([FakeResponse(502, {"detail": "GET /api/files/D1/content -> 404"})])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai:8002", http=http).embed_document("alice", "D1", 1, "a.md")
    assert e.value.status_code == 502
    assert "event=embedding.failed user=alice doc_id=D1 status=502" in caplog.text
```

- **Run:** `cd backend; ..\.venv\Scripts\python -m pytest tests\test_ai_client_embed.py -s -v` → `2 passed`. `tests/test_isolation.py` (P0-03) must still pass.
- **Dependencies:** P1B (`AIClient`), P0-03 · **Parallel:** **yes** (backend-only, with 4.1, 4.2, 4.3a)
- **Commit:** `feat(backend): add ai_client embed_document call [TASK-M1-P4-17]`

### TASK-M1-P4-18 — Backend `POST /api/files/{doc_id}/approve-embedding`

- **Objective:** the owner approves the current version of a document for embedding; the backend calls the AI service and records `documents.status`.
- **Files:** create `backend/app/ai_proxy/__init__.py` (if P1B has not), `backend/app/ai_proxy/routes_embedding.py`; modify `backend/app/main.py` (include the router); create `backend/tests/test_approve_embedding.py`.

```python
# backend/app/ai_proxy/routes_embedding.py
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user, get_db

log = logging.getLogger("backend.files")
router = APIRouter(prefix="/api")


def _set_status(db, doc_id: str, status: str) -> None:
    db.execute("UPDATE documents SET status=?, updated_at=? WHERE doc_id=?",
               (status, datetime.now(timezone.utc).isoformat(), doc_id))
    db.commit()


@router.post("/files/{doc_id}/approve-embedding")
def approve_embedding(doc_id: str, user: dict = Depends(current_user), db=Depends(get_db),
                      ai: AIClient = Depends(get_ai_client)):
    row = db.execute("SELECT doc_id, owner_id, filename, version FROM documents WHERE doc_id=? AND owner_id=?",
                     (doc_id, user["user_id"])).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="document not found")        # never reveal other users' docs
    log.info("event=file.embedding_approved user=%s doc_id=%s version=%d", row["owner_id"], doc_id, row["version"])
    try:
        result = ai.embed_document(row["owner_id"], doc_id, row["version"], row["filename"])
    except AIServiceError as e:
        _set_status(db, doc_id, "failed")
        log.warning("event=file.embedding_failed user=%s doc_id=%s error=%s", row["owner_id"], doc_id, e)
        raise HTTPException(status_code=502, detail="embedding failed")
    _set_status(db, doc_id, "embedded")
    log.info("event=file.embedded user=%s doc_id=%s version=%d chunks=%d",
             row["owner_id"], doc_id, row["version"], result["chunk_count"])
    return {"doc_id": doc_id, "version": row["version"], "status": "embedded", "chunk_count": result["chunk_count"]}
```

- **Tests** (fake AI client; real P1A upload and replace routes; inline file bytes, so no dependency on AI test assets):

```python
# backend/tests/test_approve_embedding.py
import pytest
from fastapi.testclient import TestClient
from app.ai_client import AIServiceError, get_ai_client

V1 = b"# Policy\n\n## Watering\n\nWater at 06:30.\n"
V2 = b"# Policy\n\n## Watering\n\nWater at 05:15.\n"


class FakeAIClient:
    def __init__(self):
        self.calls, self.fail = [], False

    def embed_document(self, owner_id, doc_id, version, filename):
        self.calls.append((owner_id, doc_id, version, filename))
        if self.fail:
            raise AIServiceError(503, "AI service unreachable")
        return {"collection": f"user_{owner_id}", "doc_id": doc_id, "version": version, "chunk_count": 2}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    from app.main import create_app
    app, fake = create_app(), FakeAIClient()
    app.dependency_overrides[get_ai_client] = lambda: fake
    c = TestClient(app)
    for uid in ("alice", "bob"):
        c.post("/api/users", json={"user_id": uid, "display_name": uid.title(), "role": "editor"}, headers={"X-User-Id": "admin"})
    return c, fake


def as_(uid):
    return {"X-User-Id": uid}


def test_uc1_and_uc2(env, caplog):
    c, fake = env
    caplog.set_level("INFO")
    doc = c.post("/api/files", files={"file": ("greenhouse-policy.md", V1)}, headers=as_("alice")).json()
    r1 = c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=as_("alice"))
    print("UC-1:", r1.json())
    assert r1.json() == {"doc_id": doc["doc_id"], "version": 1, "status": "embedded", "chunk_count": 2}
    assert c.get(f"/api/files/{doc['doc_id']}", headers=as_("alice")).json()["status"] == "embedded"

    replaced = c.put(f"/api/files/{doc['doc_id']}", files={"file": ("greenhouse-policy.md", V2)}, headers=as_("alice")).json()
    assert (replaced["version"], replaced["status"]) == (2, "uploaded")
    r2 = c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=as_("alice"))
    print("UC-2:", r2.json(), "| AI calls:", fake.calls)
    assert r2.json()["version"] == 2
    assert [call[2] for call in fake.calls] == [1, 2]
    events = [line.split("event=")[1].split()[0] for line in caplog.text.splitlines() if "backend.files" in line and "event=" in line]
    print("backend events:", events)
    assert events == ["file.uploaded", "file.embedding_approved", "file.embedded",
                      "file.replaced", "file.embedding_approved", "file.embedded"]


def test_other_user_gets_404_and_ai_not_called(env):
    c, fake = env
    doc = c.post("/api/files", files={"file": ("a.md", V1)}, headers=as_("alice")).json()
    assert c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=as_("bob")).status_code == 404
    assert fake.calls == []


def test_ai_failure_sets_failed(env):
    c, fake = env
    fake.fail = True
    doc = c.post("/api/files", files={"file": ("a.md", V1)}, headers=as_("alice")).json()
    assert c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=as_("alice")).status_code == 502
    assert c.get(f"/api/files/{doc['doc_id']}", headers=as_("alice")).json()["status"] == "failed"
```

- **Expected output:**

```
UC-1: {'doc_id': '3f9a1c2b7d0e', 'version': 1, 'status': 'embedded', 'chunk_count': 2}
UC-2: {'doc_id': '3f9a1c2b7d0e', 'version': 2, 'status': 'embedded', 'chunk_count': 2} | AI calls: [('alice', '3f9a1c2b7d0e', 1, 'greenhouse-policy.md'), ('alice', '3f9a1c2b7d0e', 2, 'greenhouse-policy.md')]
backend events: ['file.uploaded', 'file.embedding_approved', 'file.embedded', 'file.replaced', 'file.embedding_approved', 'file.embedded']
3 passed
```

- **Run:** `cd backend; ..\.venv\Scripts\python -m pytest tests\test_approve_embedding.py tests\test_isolation.py -s -v`
- **Dependencies:** P4-17, P1A (users, upload, replace, `deps.current_user`, `deps.get_db`) · **Parallel:** no
- **Commit:** `feat(backend): add approve-embedding route [TASK-M1-P4-18]`

### TASK-M1-P4-19 — In-process UC-1 / UC-2 log-sequence test

- **Objective:** run both services in one pytest process (each client gets the other service's `TestClient` as `http`) and print the full log sequence: upload → embedding events → read-back.
- **Files:** create `AI-Harness/integration_tests/test_p4_embedding_flow.py` (`integration_tests/pytest.ini` from P0 puts `../backend` and `../AI` on the path).

```python
# AI-Harness/integration_tests/test_p4_embedding_flow.py
import pathlib
import re

import pytest
from fastapi.testclient import TestClient

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "AI" / "tests" / "test-assets" / "p4-vectorstore"
FLOW = ["file.uploaded", "file.embedding_approved", "embedding.requested", "embedding.started",
        "backend.file_fetched", "embedding.chunked", "embedding.deleted", "embedding.added",
        "embedding.verified", "file.embedded"]


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    from app.ai_client import AIClient, get_ai_client
    from app.main import create_app as create_backend
    from ai.api.app import create_app as create_ai
    from ai.api.deps import get_embedding_service
    from ai.backend_client import BackendClient
    from ai.llm.fakes import FakeEmbeddingFunction
    from ai.vectorstore.client import connect
    from ai.vectorstore.service import EmbeddingService

    backend_app, ai_app = create_backend(), create_ai()
    backend, ai = TestClient(backend_app), TestClient(ai_app)

    # Both clients take `http=`: a TestClient has the same .request(method, url, **kw) as requests,
    # so backend → AI and AI → backend go through the in-process apps instead of the network.
    svc = EmbeddingService(connect(tmp_path / "chroma"), FakeEmbeddingFunction(),
                           BackendClient("http://backend", http=backend))
    ai_app.dependency_overrides[get_embedding_service] = lambda: svc
    backend_app.dependency_overrides[get_ai_client] = lambda: AIClient("http://ai", http=ai)
    backend.post("/api/users", json={"user_id": "alice", "display_name": "Alice", "role": "editor"}, headers={"X-User-Id": "admin"})
    return backend, ai


def event_lines(caplog):
    return [f"{r.levelname:<5} | {r.name:<17} | {r.getMessage()}" for r in caplog.records if "event=" in r.getMessage()]


def test_uc1_upload_approve_then_uc2_replace_approve(services, caplog):
    backend, ai = services
    caplog.set_level("INFO")
    alice = {"X-User-Id": "alice"}

    doc_id = backend.post("/api/files", files={"file": ("greenhouse-policy.md", (ASSETS / "alice/greenhouse-policy-v1.md").read_bytes())},
                          headers=alice).json()["doc_id"]
    assert backend.post(f"/api/files/{doc_id}/approve-embedding", headers=alice).json()["version"] == 1
    v1 = ai.get("/ai/collections/user_alice/items", params={"doc_id": doc_id}).json()

    backend.put(f"/api/files/{doc_id}", files={"file": ("greenhouse-policy.md", (ASSETS / "alice/greenhouse-policy-v2.md").read_bytes())},
                headers=alice)
    r2 = backend.post(f"/api/files/{doc_id}/approve-embedding", headers=alice).json()
    v2 = ai.get("/ai/collections/user_alice/items", params={"doc_id": doc_id}).json()

    lines = event_lines(caplog)
    print("\n".join(lines))
    assert {m["version"] for m in v1["metadatas"]} == {1} and any("06:30" in d for d in v1["documents"])
    assert r2["status"] == "embedded" and {m["version"] for m in v2["metadatas"]} == {2}
    assert not any("06:30" in d for d in v2["documents"]) and any("05:15" in d for d in v2["documents"])
    assert backend.get(f"/api/files/{doc_id}", headers=alice).json()["status"] == "embedded"

    seen = [re.search(r"event=(\S+)", l).group(1) for l in lines]
    flow = [e for e in seen if e in FLOW or e == "file.replaced"]
    assert flow == FLOW + ["file.replaced"] + FLOW[1:]          # UC-1 then UC-2, in order
    verified = [l for l in lines if "event=embedding.verified" in l]
    assert "versions=[1]" in verified[0] and "versions=[2]" in verified[1]
```

- **Run:**

```powershell
cd integration_tests
..\.venv\Scripts\python -m pytest test_p4_embedding_flow.py -s -v
```

- **Expected output:** the full sequence in §5 "Full expected log sequence" (N = 1 with the default chunk size; ids `D:v1:0` then `D:v2:0`), then `1 passed`. The test also prints `collection.opened`, `file.content_read`, `parse.done` and `chunk.done` lines; the `FLOW` assertion ignores them.
- **Dependencies:** P4-16, P4-18 · **Parallel:** no
- **Commit:** `test(integration): show upload-approve-embed log flow [TASK-M1-P4-19]`

### TASK-M1-P4-20 — Live embedding test (opt-in)

- **Objective:** prove that the real embedding function (`OpenAIEmbeddingFunction` via `get_chroma_embedding_function()`, D7) stores and retrieves the right version.
- **Key and endpoint:** embeddings use their own key `EMBEDDING_API_KEY` (`AISettings.embedding_api_key`) and model `EMBEDDING_MODEL=text-embedding-3-small`. They share `LLM_BASE_URL` (the course OpenAI-compatible gateway) with chat, which uses `LLM_API_KEY` / `gpt-4o-mini`. The test is **skipped** when `LLM_BASE_URL` or `EMBEDDING_API_KEY` is empty. Key values are never written in code, logs or this plan.
- **Files:** create `AI/tests/test-scripts/test_p4_20_live_embedding.py`.

```python
# AI/tests/test-scripts/test_p4_20_live_embedding.py
import os
import pytest
from conftest import FakeBackendClient
from ai.vectorstore.client import connect
from ai.vectorstore.service import EmbeddingService
from ai.vectorstore.store import UserDocumentStore

pytestmark = [pytest.mark.live,
              pytest.mark.skipif(not (os.getenv("LLM_BASE_URL") and os.getenv("EMBEDDING_API_KEY")),
                                 reason="LLM_BASE_URL or EMBEDDING_API_KEY not set")]
QUESTION = "What time are the tomato beds watered?"


def test_real_embeddings_follow_the_replaced_version(tmp_path, asset_bytes):
    client = connect(tmp_path / "chroma")
    backend = FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")})
    svc = EmbeddingService(client, None, backend)                     # None → real embedding function

    svc.embed_document("user", "alice", "D1", 1, "greenhouse-policy.md")
    store = UserDocumentStore(client, "alice")
    top1 = store.query(QUESTION, n_results=1)[0]
    dims = len(store.collection.get(ids=[top1["id"]], include=["embeddings"])["embeddings"][0])
    print(f"v1 top: {top1['distance']:.3f} | {top1['id']} | dims={dims}\n{top1['document']}")
    assert "06:30" in top1["document"]

    backend.files["D1"] = asset_bytes("alice/greenhouse-policy-v2.md")
    svc.embed_document("user", "alice", "D1", 2, "greenhouse-policy.md")
    top2 = store.query(QUESTION, n_results=1)[0]
    print(f"v2 top: {top2['distance']:.3f} | {top2['id']}\n{top2['document']}")
    assert "05:15" in top2["document"] and top2["metadata"]["version"] == 2
```

- **Run:** `cd AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_20_live_embedding.py -m live -s -v`
- **Expected output** (the live test **passed against the real gateway on 2026-12-27**; with the default chunk size each version is a single chunk, so the top hit is the whole document; `text-embedding-3-small` gives 1536 dims):

```
v1 top: 0.500 | D1:v1:0 | dims=1536
# Lumen Greenhouse Irrigation Policy (version 1)
…
## Watering schedule
The Lumen Greenhouse waters the tomato beds every day at 06:30.
…
v2 top: 0.510 | D1:v2:0
# Lumen Greenhouse Irrigation Policy (version 2)
…
## Watering schedule
The Lumen Greenhouse waters the tomato beds every day at 05:15.
…
1 passed
```

  Without `LLM_BASE_URL` / `EMBEDDING_API_KEY` the test is skipped, and the default run (`addopts = -m "not live"`) deselects it.
- **Dependencies:** P4-15, P0-07 (gateway URL + keys confirmed) · **Parallel:** yes (with P4-16…19)
- **Commit:** `test(vectorstore): add live embedding test [TASK-M1-P4-20]`

### Configurable chunk size per embed request — plan `configurable-chunk-size-per-embed-request`

Until P4-20 the service always used the splitter defaults, so each short test document became one chunk. This plan lets the caller choose the size per embed request without hardcoding a default in the API.

**Design rule.** `chunk_size` and `chunk_overlap` are optional and default to `None`, meaning "use the strategy's own default". A single API default would be wrong because the strategies differ: `recursive_section` is 1000/0 and `recursive_paragraph` is 1000/200. The service forwards only the values that are not `None`: `chunk_fn(documents, strategy, **params)`. The `embedding.chunked` log line gains `chunk_size=<n|default> chunk_overlap=<n|default>`. Expected chunk counts are in §1 "Chunk counts".

#### TASK-M1-P4-21 — `EmbeddingService` forwards `chunk_size` / `chunk_overlap`

- **Objective:** `embed_document(..., chunk_size=None, chunk_overlap=None)` passes only non-`None` values to the chunk function and logs them.
- **Files:** modify `AI/ai_service/vectorstore/service.py`; create `AI/tests/test-scripts/test_p4_21_service_chunk_params.py`.
- **Changes:**

```python
# AI/ai_service/vectorstore/service.py
def default_chunk(documents, strategy, **params):
    from ai_service.chunking.dispatcher import chunk
    return chunk(documents, strategy, **params)

    def embed_document(self, owner_type, owner_id, doc_id, version, filename, source_user_id=None,
                       chunk_size: int | None = None, chunk_overlap: int | None = None) -> dict:
        ...
        params = {k: v for k, v in (("chunk_size", chunk_size), ("chunk_overlap", chunk_overlap)) if v is not None}
        chunks = self.chunk_fn(documents, strategy, **params)
        log.info("event=embedding.chunked doc_id=%s strategy=%s chunks=%d chunk_size=%s chunk_overlap=%s",
                 doc_id, strategy, len(chunks), params.get("chunk_size", "default"), params.get("chunk_overlap", "default"))
```

- **Tests** (`test_p4_21_service_chunk_params.py`, 6 tests): no params forward nothing (`calls == [{}]`); a plain two-argument `chunk_fn` still works; `chunk_size=200, chunk_overlap=0` is forwarded and changes the chunk count; `None` values are dropped (`chunk_size=200` alone forwards `{"chunk_size": 200}`); the log shows `chunk_size=200 chunk_overlap=default` and `chunk_size=default chunk_overlap=default`; an invalid combination (`chunk_size=10, chunk_overlap=50`) raises `ValueError` and keeps the previous version.
- **Run:** `cd AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_21_service_chunk_params.py -s -v`
- **Expected output:** `default chunks: 1 | size=200 chunks: 4` · `6 passed`
- **Dependencies:** P4-15 · **Parallel:** no
- **Commit:** `feat(vectorstore): forward chunk size and overlap to chunker [TASK-M1-P4-21]` (7e10c0f)

#### TASK-M1-P4-22 — Embed route accepts `chunk_size` / `chunk_overlap`

- **Objective:** `POST /ai/documents/embed` takes the two optional fields, validates them and returns 422 when they are invalid.
- **Files:** modify `AI/ai_service/api/routes_documents.py`; create `AI/tests/test-scripts/test_p4_22_routes_chunk_params.py`.
- **Changes:**

```python
# AI/ai_service/api/routes_documents.py
class EmbedRequest(BaseModel):
    ...
    chunk_size: int | None = Field(default=None, ge=1)
    chunk_overlap: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _overlap_below_size(self):
        if self.chunk_size is not None and self.chunk_overlap is not None and self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self
```

  The route already passes `req.model_dump()` to the service. A splitter `ValueError` (for example a PDF with `chunk_size=100`, where the `recursive_paragraph` default overlap of 200 is not smaller than the size) is turned into 422 by the existing `(EmptyDocumentError, ValueError)` branch. The request is rejected **before** any delete, so the previous version stays stored.
- **Tests** (`test_p4_22_routes_chunk_params.py`, 7 cases): default and `chunk_size=200, chunk_overlap=0` both return 200 and the small one has more chunks; 422 for `chunk_size=0`, `chunk_overlap=-1`, `chunk_size=100` with `chunk_overlap=100`, and `chunk_size="abc"`; PDF with `chunk_size=100` only → 422; a rejected request leaves ids `D1:v1:*` stored.
- **Run:** `cd AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_22_routes_chunk_params.py -s -v`
- **Expected output:** `default: 1 small: 4` · `pdf: 422 {'detail': 'Got a larger chunk overlap (200) than chunk size (100), should be smaller.'}` · `7 passed`
- **Dependencies:** P4-21, P4-16 · **Parallel:** no
- **Commit:** `feat(api): accept chunk size and overlap in embed request [TASK-M1-P4-22]` (a55b54a)

The backend `approve-embedding` route (P4-18) and `AIClient.embed_document` (P4-17) do **not** expose these fields yet. Passing them from the backend is a follow-up and not part of this plan; until then the approve button always embeds with the default size.

#### TASK-M1-P4-23 — Chunk-result tests

- **Objective:** inspect the chunks that really end up in Chroma, not only their count. Test only, no production change.
- **Files:** create `AI/tests/test-scripts/test_p4_23_chunk_results.py`.
- **Tests** (10 cases): every stored chunk is within `chunk_size`; a smaller size never gives fewer chunks; each `##` section lands in its own chunk with the heading in `section`; ids and `chunk_index` are contiguous `0…n-1`, including the multi-page PDF; no key fact (`06:30`, `12 litres`, `Hydra-7`, `20 minutes`, `Orin Castellano`, `09:00`) is lost or cut; with overlap, neighbouring chunks on the same page share text; metadata (`source`, `file_type`, `strategy`, `doc_id`, `version`, `owner_*`) is on every chunk; with small chunks the query for the watering time retrieves the watering chunk.
- **Run:** `cd AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_p4_23_chunk_results.py -s -v` (`-s` prints one line per stored chunk: id, length, page, section, first 50 characters)
- **Expected output:** `--- g.md {'chunk_size': 200, 'chunk_overlap': 0}: 4 chunks` (longest 140 chars) · `--- g.md {'chunk_size': 100, 'chunk_overlap': 0}: 11 chunks` · `--- q.pdf {'chunk_size': 100, 'chunk_overlap': 0}: 6 chunks` · `10 passed`
- **Dependencies:** P4-22 · **Parallel:** no
- **Commit:** `test(vectorstore): check stored chunks for size, overlap and order [TASK-M1-P4-23]` (364d43e)

#### TASK-M1-P4-24 — Plan update (this document)

- **Objective:** record the configurable-chunk-size plan, the real chunk counts, and fix expected outputs that used the 4-chunk test splitter where the service actually produces 1 chunk.
- **Files:** modify `docs/planning/AI_lvl2/milestone_1/phase-4-chroma-vector-store.md` only (docs, no code).
- **Dependencies:** P4-21…23 · **Parallel:** no
- **Commit:** `docs(planning): document configurable chunk size and real chunk counts [TASK-M1-P4-24]`

---

## 6. Contract extensions (additive; nothing in Phase 0 is renamed)

| # | Extension | Why |
|---|---|---|
| E1 | `AI/requirements.txt`: `chromadb>=1.0,<2` (was `>=0.5`) | `configuration={"hnsw": {"space": "cosine"}}` (Chroma §1.3) is the 1.x API |
| E2 | `POST /ai/documents/embed` body gains optional `source_user_id` (default `owner_id`): the `X-User-Id` used to fetch content | `core` documents have `owner_id=""`, but the file is still fetched as its uploader |
| E3 | Error codes: `/ai/documents/embed` → **502** on backend fetch failure, **422** on invalid owner/user id or empty document; `/ai/collections/{name}/items` → **404** for an unknown collection; `/api/files/{doc_id}/approve-embedding` → **404** when not the owner, **502** (and `status="failed"`) on AI failure | §3.3/§3.4 listed only success shapes |
| E4 | New log events. `ai.vectorstore`: `chroma.connected`, `collection.opened/created/listed/deleted/inspected/queried`, `items.added/got/updated/upserted/deleted`, `embedding.started/chunked/deleted/added/verified`. `ai.backend_client`: `backend.file_fetched/file_fetch_failed/unreachable`. `backend.ai_client`: `embedding.requested/failed`. `backend.files`: `file.embedding_approved/embedded/embedding_failed` | §3.6 format, new names |
| E5 | `UserDocumentStore.add_chunks()` renumbers `chunk_index` `0…n-1` across the whole document. P3 restarts it for each input Document (each PDF page), and that value is overwritten | chunk ids `{doc_id}:v{version}:{chunk_index}` stay unique for multi-page PDFs |
| E6 | User ids used for collections must also **end** with a letter or digit (`^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$`) | Chroma collection-name rule; `user_bob_` is rejected by Chroma |
| E7 | `readable_stores(client, user_id)` helper (user collection + `core_kb`); P5 uses its own chromadb dependencies, not this helper | one tested expression of the Knowledge Isolation Principle for P4/P6 |
| E8 | Module names: `ai/vectorstore/{client,chroma_ops,store,service}.py`, `ai/api/deps.py`, `ai/api/routes_documents.py`, `backend/app/ai_proxy/routes_embedding.py` | §3.1 listed folders only |
| E9 | `BackendClient(base_url=None, http=requests, timeout=30)` calls `self.http.request("GET", url, headers=..., timeout=...)`, mirroring P1B's `AIClient(http=...)` | P6 injects a FastAPI `TestClient` as `http` |
| E10 | `POST /ai/documents/embed` body gains optional `chunk_size` (int ≥ 1) and `chunk_overlap` (int ≥ 0); `None` = the strategy's own default (`recursive_section` 1000/0, `recursive_paragraph` 1000/200); **422** when invalid (overlap ≥ size, or a splitter `ValueError`). The backend approve-embedding route does **not** expose them yet (follow-up, outside this plan) | tests and callers can choose the chunk size per request; no single API default fits both strategies |

## 7. Open questions and resolved assumptions

Resolved by the final upstream plans: P2 `parse(path_or_url)`; P3 `chunk(documents, strategy, **params)`; P1A `deps.current_user` / `get_db` / `require_roles` and event `file.replaced`; P1B `AIClient(base_url, http, timeout)` + `_post`, `AIServiceError(status_code, detail)`, `FakeEmbeddingFunction` (md5 hashing, deterministic across processes) and `make_echo_chat_model()` in `ai.llm.fakes`. **Core-KB embedding after curator accept is a Phase 6 task**; it calls `/ai/documents/embed` with `owner_type="core"` and `source_user_id` (E2).

All open questions are resolved by accepting the recommendations:

1. **P1A user-id validation: resolved.** P1A adopts E6 (`^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$`), so a valid user can never produce an invalid collection name (`user_bob_`).
2. **Gateway: resolved.** `LLM_BASE_URL` is set to the course gateway and both keys were verified (Phase 0 P0-07), so P4-20 can run with `-m live`. All other P4 tests are offline.
3. **Switching `EMBEDDING_MODEL`: resolved.** It changes the vector size, so existing collections are deleted (`AI/data/chroma`) and re-embedded. AI-21's migration script is a later milestone.
4. **Embed timeout: resolved.** `AIClient._post` keeps one default timeout (60 s). P1B accepts an optional per-call timeout, which the embed call raises for large PDFs with the real model.

## 8. Phase 4 done when

- [x] `cd AI; ..\.venv\Scripts\python -m pytest tests\test-scripts -k p4 -s` passes offline (P4-01…16 and P4-21…23; 73 tests selected by `-k p4` at the time of writing), and the printed output matches the samples above.
- [x] `cd backend; ..\.venv\Scripts\python -m pytest tests\test_ai_client_embed.py tests\test_approve_embedding.py tests\test_isolation.py` passes; the backend imports no AI package.
- [x] `cd integration_tests; ..\.venv\Scripts\python -m pytest test_p4_embedding_flow.py -s` prints the full UC-1 → UC-2 log sequence of §5 and passes.
- [x] With `LLM_BASE_URL` and `EMBEDDING_API_KEY` set: `pytest -m live tests\test-scripts\test_p4_20_live_embedding.py -s` returns the 06:30 chunk before the replace and the 05:15 chunk after it.
- [x] Chunk-size tests P4-21…23 pass: default = 1 chunk for the greenhouse files, `chunk_size=200` = 4, `chunk_size=100` = 11 (§1 "Chunk counts").
- [x] Isolation test P4-13 passes: Alice's readable stores return only `user_alice` and `core_kb` chunks.
- [x] Only the Chroma APIs taught in Chroma §1.1–1.9 are used: `PersistentClient`, `EphemeralClient`, `heartbeat`, `get_or_create_collection`, `create_collection`, `get_collection`, `list_collections`, `delete_collection`, `count`, `peek`, `get`, `add`, `update`, `upsert`, `delete`, `query`, `where`, `where_document`, `OpenAIEmbeddingFunction`.
- [ ] `AI/data/chroma/` exists after a manual run and is git-ignored; `GET /ai/collections` lists `user_<id>` collections with counts.
- [x] 24 commits, one per task, each subject ending in `[TASK-M1-P4-nn]`.

**Status: ✅ COMPLETE** (2026-12-27), except the manual-run item above: not done yet (`AI/data/chroma/` is created by `connect()` on the first real request; all tests use temporary folders).
