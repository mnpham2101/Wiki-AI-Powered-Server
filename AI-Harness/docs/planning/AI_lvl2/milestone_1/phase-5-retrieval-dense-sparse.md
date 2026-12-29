# Phase 5 — Retrieval: Dense and Sparse

Plan: `m1-isolated-dense-and-sparse-retrieval`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

---

## 1. Introduction

### What this phase does

Phase 5 adds the package `AI/ai_service/retrieval/`. It finds the chunks that best match a question, using one of two retrieval strategies:

| Strategy | How it ranks | Good at |
|---|---|---|
| **dense** | Chroma `collection.query(query_texts=…, n_results=k, where=…)`; score = `1 − cosine distance` | Paraphrases: same meaning, different words |
| **sparse** | `BM25Retriever` (`langchain_community.retrievers`) built from `collection.get()` | Exact codes, rare words, proper nouns |

**Search scope and isolation:**
- Every search runs over exactly two collections: user's `user_<user_id>` + shared `core_kb` (Phase 0 D6)
- Another user's collection is never opened
- Result processing: merge + sort by score → cut to `k` → tag with `owner_type` (`user` or `core`)
- Enforces [Knowledge Isolation Principle](../../../requirements/1.%20requirements_overall_lvl2.md) and AI-23.6 in code

The phase exposes the functions to Phase 6 and adds `POST /ai/retrieve` (Phase 0 §3.4) for manual inspection and tests.

Out of scope (later milestones, see AI-03): hybrid search, RRF fusion, reranking, question-type routing, MMR, score thresholds. §6 has a note on how hybrid search could be added later.

### Inputs from other phases

| From | What Phase 5 uses |
|---|---|
| P0 | `ai_service.config.get_settings().chroma_path`, `ai_service.logging_setup`, `ai_service.api.app.create_app`, logger name `ai_service.retrieval`, chunk metadata (§3.7), collection names (D6), `pytest.ini` `live` marker |
| P1B | `ai_service.llm.fakes.FakeEmbeddingFunction` (offline tests), `ai_service.llm.client.get_chroma_embedding_function()` (real embeddings, live test; reads `AISettings.embedding_api_key` + `llm_base_url`, model `text-embedding-3-small`) |
| P4 | Chroma collections `user_<id>` and `core_kb`, created with `configuration={"hnsw": {"space": "cosine"}}` and filled with chunks that carry the §3.7 metadata. Phase 5 reads them with the plain chromadb `Collection` API only (see §5 Contract assumptions) |

### Outputs of this phase

| Output | Used by |
|---|---|
| `ai_service.retrieval.retrieve(user_id, query, strategy, k, *, where, client, embedding_function) -> list[RetrievedChunk]` | P6 `ai/rag` (in-process call) |
| `ai_service.retrieval.RetrievedChunk(content, metadata, score)` with `.to_dict()` | P6, the route |
| `POST /ai/retrieve` → `{"results": [{"content", "metadata", "score"}]}` | manual checks, P6 debugging |
| Log line `event=retrieve.done strategy=… user=… k=… results=…` | P6 logs, tests |
| Mock corpus `AI/tests/test-assets/p5-retrieval/` | this phase's tests, reusable by P6 |

**Backend integration:**
- Phase 6 calls `POST /ai/rag/query` (not retrieve directly)
- RAG code calls `retrieve()` inside the AI service (in-process)
- No backend `ai_client.retrieve` wrapper needed (would have no caller)
- **Result:** No backend change required (see open question 1 in §7)

### Data flow

![Phase 5 retrieval flow: request, scope, dense and sparse lanes, merged results](../../../assets/phase-5-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **5.1 Foundations** | P5-01 test corpus and loader · P5-02 result model and scope | P5-01 ∥ P5-02 |
| **5.2 Strategies** | P5-03 dense search · P5-04 sparse search | **P5-03 ∥ P5-04** (different files, no shared state; both need P5-01 and P5-02) |
| **5.3 Service and API** | P5-05 `retrieve()` dispatcher and log → P5-06 `POST /ai/retrieve` → P5-07 live test | sequential |
| **5.4 Docs** | P5-08 plan, diagram and mock-data commit | independent, any time |

```
P5-01 ─┐            ┌─ P5-03 dense ─┐
       ├────────────┤               ├─ P5-05 ─ P5-06 ─ P5-07
P5-02 ─┘            └─ P5-04 sparse ┘
P5-08 (docs) ── independent
```

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P5-01 | Retrieval test corpus loader and fixtures | M1-R17 | AI-23.6 (test data), CORE-02 |
| TASK-M1-P5-02 | Result model and user + core scope | M1-R17 | AI-23.6, Knowledge Isolation Principle, AI-16 (core vs user) |
| TASK-M1-P5-03 | Dense retrieval over user + core | M1-R17 | AI-03 (strategy 1 of 2; no routing), AI-23.6 |
| TASK-M1-P5-04 | Sparse BM25 retrieval over user + core | M1-R17 | AI-03 (strategy 2 of 2), AI-23.6 |
| TASK-M1-P5-05 | `retrieve()` dispatcher and log event | M1-R17 | AI-03, AI-23.5 (logging, simplified) |
| TASK-M1-P5-06 | `POST /ai/retrieve` route | M1-R17 | AI-03, Phase 0 §3.4 |
| TASK-M1-P5-07 | Opt-in live test with real embeddings | M1-R17 | AI-03, AI-19 |
| TASK-M1-P5-08 | Phase 5 plan, flow diagram and mock corpus | M1-R17 | CORE-02 (docs) |

---

## 2. Design notes (read before coding)

### 2.1 Files

```
AI/ai_service/retrieval/
├── __init__.py      # exports retrieve, RetrievedChunk, STRATEGIES
├── models.py        # RetrievedChunk, sort_top_k          (P5-02)
├── scope.py         # user + core collections, tag()      (P5-02)
├── dense.py         # dense_search()                      (P5-03)
├── sparse.py        # tokenize(), sparse_search()         (P5-04)
└── service.py       # retrieve() + log                    (P5-05)
AI/ai_service/api/routes_retrieve.py                               (P5-06)
AI/tests/test-scripts/
├── p5_corpus.py                 # loader, fixtures, print + assert helpers (P5-01)
├── test_p5_corpus.py            (P5-01)
├── test_retrieval_scope.py      (P5-02)
├── test_retrieval_dense.py      (P5-03)
├── test_retrieval_sparse.py     (P5-04)
├── test_retrieval_service.py    (P5-05)
├── test_api_retrieve.py         (P5-06)
└── test_retrieval_live.py       (P5-07, @pytest.mark.live)
AI/tests/test-assets/p5-retrieval/
├── alice.json  bob.json  core.json   # pre-chunked corpus with §3.7 metadata
├── queries.json                      # cases: query, strategy, k, where, expected_top
└── README.md
```

**Module view (as built, package `ai_service`):**

![Phase 5 AI module view: classes, key functions and modules, their callers and dependencies](../../../assets/phase-5-report-ai-module.svg)

### 2.2 Mock corpus (already created)

The chunks are pre-chunked JSON, so Phase 5 tests do not depend on the Phase 2 parsers or the Phase 3 chunkers. Every chunk id follows `"{doc_id}:v{version}:{chunk_index}"` and every metadata value is `str | int` (Phase 0 §3.7).

| File | Collection | Chunks | Built-in test hooks |
|---|---|---|---|
| [`alice.json`](../../../../AI/tests/test-assets/p5-retrieval/alice.json) | `user_alice` | 4 | rare code **ZX-4471**, proper nouns Brightwater and Lisbon, lamp warm-up sentence, one `content_type: "table"` chunk |
| [`bob.json`](../../../../AI/tests/test-assets/p5-retrieval/bob.json) | `user_bob` | 3 | rare code **QV-9032**, Tromso, a private vacation note |
| [`core.json`](../../../../AI/tests/test-assets/p5-retrieval/core.json) | `core_kb` | 4 | holiday policy, expense deadline, laser safety, standard **SM-12** |
| [`queries.json`](../../../../AI/tests/test-assets/p5-retrieval/queries.json) | — | 14 cases | S1–S5 sparse, D1–D4 dense, F1–F3 filters, P1 paraphrase (sparse), P2 paraphrase (dense, live only) |

### 2.3 Why the offline expectations are deterministic

**Sparse (exact) scoring:**
- BM25 is plain arithmetic over word counts
- Tokenizer (`[a-z0-9]+(?:-[a-z0-9]+)*`, lower-cased): keeps codes like `ZX-4471` as one token `zx-4471`
- IDF calculation: token appears in 1 of 8 chunks → IDF ≈ 1.61
- Result: alice's matching chunk scores ≈ 1.472, all others (no shared word) dropped
- Scores are exact using `rank_bm25` defaults (`k1=1.5, b=0.75, epsilon=0.25`)

> Small-corpus pitfall: with `N` documents, a token in `n` of them has IDF `log((N − n + 0.5)/(n + 0.5))`. With 2 documents and `n = 1` this is `log(1) = 0`, so the match scores 0. The corpus therefore keeps at least 7 chunks in every scope.

**Dense (rank only, with margins):**
- `FakeEmbeddingFunction`: bag-of-words hash into 64 dimensions, L2-normalised
- Cosine similarity: word overlap ÷ vector lengths
- Behavior: query sharing several words with one chunk ranks it first
- **Limitation:** keyword overlap, not semantic meaning

**Consequences:**

1. Offline dense cases (D1–D4, F1–F2) are paraphrases that **still share words** with the target. They prove the plumbing: embedding, `collection.query`, distance → score, merge, tag, filter, isolation. They do not prove semantic understanding.
2. Hash collisions (64 buckets) add noise, and the exact scores depend on the hash P1B picks. During planning the cases were simulated with 12 plausible fakes (md5, sha1, sha256, crc32 × three tokenizers). The expected top chunk was the same in all 12, with a minimum winning margin of 0.058 cosine. The tests therefore assert **ranks, never exact dense scores**.

   *Requirement on P1B:* the fake must use a stable hash (`hashlib`), not Python's built-in `hash()`, which changes between processes (`PYTHONHASHSEED`).

**Strategy contrast (Query P1: "How soon after shopping should I claim reimbursement?"):**
- **Sparse behavior:** shares **no** token with any chunk → BM25 scores all chunks 0 → returns `[]`
  - Proves: sparse misses paraphrases (exact offline assertion)
- **Dense behavior:** "dense finds it anyway" despite zero word overlap
  - Needs real embeddings: case P2, asserted only in live test (P5-07)

### 2.4 Score semantics

| Strategy | `score` | Range | Comparable across user + core? |
|---|---|---|---|
| dense | `1 − distance` on a cosine-space collection = cosine similarity | −1 … 1 (≈ 0 … 1 in practice), higher is better | Yes: same embedding function for both collections |
| sparse | BM25 score from the retriever's own `BM25Okapi` | usually > 0 (can be ≤ 0 on a 1–2 chunk scope), unbounded, higher is better | Yes: see below |

**Sparse scoring fairness across collections:**
- One combined BM25 index built over user + core documents together (not separate indices)
- IDF (Inverse Document Frequency) calculated once across all in-scope chunks
- Result: a word's importance is consistent whether found in user docs or core KB
- Scores are directly comparable because they share the same IDF values

**Score handling:**
- Scores rounded to 4 decimals
- Ties broken by `chunk_id` for reproducible ordering
- **Dense:** always returns up to `k` nearest neighbours, even weak ones
- **Sparse:** returns only chunks that share at least one token with query (BM25 score usually, but not always, > 0; see P5-04)
- **P6:** decides what to do with weak dense hits

### 2.5 APIs beyond the notes (flagged)

| API | Why it is needed | Simplest alternative if rejected |
|---|---|---|
| `BM25Retriever.from_documents(docs, k=k, preprocess_func=tokenize)` | The notes name `BM25Retriever` but show no code. `from_documents` is its standard constructor. `preprocess_func` is needed because the default `str.split()` keeps punctuation (`"ZX-4471."` ≠ `"ZX-4471"`) and is case-sensitive | Pre-normalise text with `" ".join(tokenize(text))` before building, and keep the default tokenizer |
| `retriever.vectorizer.get_scores(tokens)` | `BM25Retriever.invoke()` returns documents without scores, but the API contract needs `score` | Rank-based score `1 / rank`, documented as "not BM25" |
| `chromadb.errors` exception classes | Skip a user collection that does not exist yet | `client.list_collections()` (§1.4) and check the names first |

---

## 3. Tasks

All commands run in **PowerShell from `AI-Harness/`** and use the shared `.venv` (Phase 0 P0-03). `AI/pytest.ini` sets `pythonpath = .` and `addopts = -m "not live"`.

### TASK-M1-P5-01 — Retrieval test corpus loader and fixtures

- **Objective:** load the Phase 5 mock corpus into a throw-away Chroma store with the fake embedding function, and share print and assert helpers.
- **Files:** create `AI/tests/test-scripts/p5_corpus.py`, `AI/tests/test-scripts/test_p5_corpus.py`. The assets in `AI/tests/test-assets/p5-retrieval/` already exist (committed in P5-08).
- **Code:**

```python
# AI/tests/test-scripts/p5_corpus.py
"""Phase 5 test corpus: loader, pytest fixtures, print/assert helpers (not a test module)."""
import json
from pathlib import Path

import chromadb
import pytest

from ai.llm.fakes import FakeEmbeddingFunction

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p5-retrieval"
CORPUS_FILES = ("alice.json", "bob.json", "core.json")


def load_corpus() -> list[dict]:
    return [json.loads((ASSETS / f).read_text(encoding="utf-8")) for f in CORPUS_FILES]


def load_queries() -> list[dict]:
    return json.loads((ASSETS / "queries.json").read_text(encoding="utf-8"))["queries"]


def seed(client, embedding_function) -> None:
    """Create user_alice, user_bob, core_kb the way P4 does (cosine space), then add the chunks."""
    for data in load_corpus():
        col = client.get_or_create_collection(                 # chroma notes §1.3
            name=data["collection"],
            embedding_function=embedding_function,
            configuration={"hnsw": {"space": "cosine"}},
        )
        chunks = data["chunks"]
        col.add(                                                # chroma notes §1.6
            ids=[c["id"] for c in chunks],
            documents=[c["content"] for c in chunks],
            metadatas=[c["metadata"] for c in chunks],
        )


@pytest.fixture(scope="module")
def p5_ef():
    return FakeEmbeddingFunction()


@pytest.fixture(scope="module")
def p5_client(tmp_path_factory, p5_ef):
    # PersistentClient on a fresh tmp dir: EphemeralClient instances share state inside one process.
    client = chromadb.PersistentClient(path=str(tmp_path_factory.mktemp("p5-chroma")))
    seed(client, p5_ef)
    return client


def show(case_id: str, user: str, strategy: str, query: str, results) -> None:
    print(f"\n[{case_id}] user={user} strategy={strategy} query={query!r}")
    if not results:
        print("    (no results)")
    for i, r in enumerate(results, 1):
        m = r.metadata
        print(f"    {i}. {r.score:7.3f}  {m['owner_type']:<4}  {m['chunk_id']:<19}  {r.content[:56].replace(chr(10), ' ')}")


def assert_case(case: dict, results) -> None:
    if case["expected_top"] is None:
        assert results == [], f"{case['id']}: expected no results"
        return
    assert len(results) <= case["k"]
    assert results[0].metadata["chunk_id"] == case["expected_top"], case["why"]
    assert results[0].metadata["owner_type"] == case["owner_type"]
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    for key, value in (case.get("where") or {}).items():
        assert all(r.metadata[key] == value for r in results)
```

  Test files import the fixtures with `from p5_corpus import p5_client, p5_ef  # noqa: F401`. pytest puts the test file's folder on `sys.path` (rootdir "prepend" import mode), so `p5_corpus` imports without an `__init__.py`. The name does not match `test_*.py`, so pytest does not collect it as tests.

- **Tests:**

```python
# AI/tests/test-scripts/test_p5_corpus.py
from p5_corpus import load_corpus, load_queries, p5_client, p5_ef  # noqa: F401

ALLOWED = (str, int, float, bool)


def test_chunk_ids_and_metadata_follow_phase0_contract():
    for data in load_corpus():
        for c in data["chunks"]:
            m = c["metadata"]
            assert c["id"] == f"{m['doc_id']}:v{m['version']}:{m['chunk_index']}"
            assert all(isinstance(v, ALLOWED) for v in m.values())
            assert (m["owner_type"], m["owner_id"]) == (data["owner_type"], data["owner_id"])


def test_every_expected_top_is_inside_the_users_scope():
    owner_of = {c["id"]: d["owner_id"] or "core" for d in load_corpus() for c in d["chunks"]}
    for q in load_queries():
        if q["expected_top"]:
            assert owner_of[q["expected_top"]] in (q["user_id"], "core"), q["id"]


def test_seed_creates_three_collections(p5_client):
    counts = {name: p5_client.get_collection(name).count()
              for name in ("user_alice", "user_bob", "core_kb")}
    print("\n", counts)
    assert counts == {"user_alice": 4, "user_bob": 3, "core_kb": 4}
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_p5_corpus.py -v -s`
- **Expected:** `3 passed`, and the print `{'user_alice': 4, 'user_bob': 3, 'core_kb': 4}`.
- **Dependencies:** P1B (`FakeEmbeddingFunction`), P0-03 · **Parallel:** yes (with P5-02)
- **Commit:** `test(retrieval): add corpus loader and chroma fixtures [TASK-M1-P5-01]`

---

### TASK-M1-P5-02 — Result model and user + core scope

- **Objective:** one place that decides which collections a user may search and how each hit is tagged.
- **Files:** create `AI/ai_service/retrieval/__init__.py` (empty for now; P5-05 fills the exports), `AI/ai_service/retrieval/models.py`, `AI/ai_service/retrieval/scope.py`; test `AI/tests/test-scripts/test_retrieval_scope.py`.
- **Code:**

```python
# AI/ai_service/retrieval/models.py
from dataclasses import dataclass
from typing import Any

STRATEGIES = ("dense", "sparse")


@dataclass(frozen=True)
class RetrievedChunk:
    content: str
    metadata: dict[str, Any]          # §3.7 metadata + chunk_id; owner_type/owner_id set by scope.tag()
    score: float                      # higher is better; meaning depends on strategy (plan §2.4)

    def to_dict(self) -> dict[str, Any]:
        return {"content": self.content, "metadata": dict(self.metadata), "score": self.score}


def sort_top_k(hits: list[RetrievedChunk], k: int) -> list[RetrievedChunk]:
    """Merge rule for user + core hits: best score first, chunk_id breaks ties."""
    return sorted(hits, key=lambda h: (-h.score, h.metadata["chunk_id"]))[:k]
```

```python
# AI/ai_service/retrieval/scope.py
import logging
import re
from dataclasses import dataclass

from chromadb.errors import ChromaError

log = logging.getLogger("ai.retrieval")

CORE_COLLECTION = "core_kb"
USER_ID_PATTERN = r"^[a-z0-9_-]{3,40}$"          # Phase 0 §3.7


@dataclass(frozen=True)
class ScopedCollection:
    owner_type: str        # "user" | "core"
    owner_id: str          # the user id, or "" for core
    collection: object     # chromadb Collection


def user_collection_name(user_id: str) -> str:
    if not re.fullmatch(USER_ID_PATTERN, user_id or ""):
        raise ValueError(f"invalid user_id: {user_id!r}")
    return f"user_{user_id}"


def scope_collections(client, user_id: str, embedding_function) -> list[ScopedCollection]:
    """The ONLY collections a query for user_id may touch: its own + core_kb (AI-23.6)."""
    wanted = [("user", user_id, user_collection_name(user_id)), ("core", "", CORE_COLLECTION)]
    scoped = []
    for owner_type, owner_id, name in wanted:
        try:
            col = client.get_collection(name=name, embedding_function=embedding_function)  # chroma §1.4
        except (ValueError, ChromaError):    # not found: ValueError (0.5) / NotFoundError (>=0.6)
            log.info("event=retrieve.collection_missing collection=%s user=%s", name, user_id)
            continue
        scoped.append(ScopedCollection(owner_type, owner_id, col))
    return scoped


def tag(metadata: dict | None, scoped: ScopedCollection, chunk_id: str) -> dict:
    """Owner fields come from the collection that produced the hit, never from stored metadata."""
    return {**(metadata or {}), "chunk_id": chunk_id,
            "owner_type": scoped.owner_type, "owner_id": scoped.owner_id}
```

- **Tests:**

```python
# AI/tests/test-scripts/test_retrieval_scope.py
import pytest
from p5_corpus import p5_client, p5_ef  # noqa: F401
from ai.retrieval.models import RetrievedChunk, sort_top_k
from ai.retrieval.scope import ScopedCollection, scope_collections, tag, user_collection_name


def test_scope_is_own_collection_plus_core(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    assert [s.collection.name for s in scoped] == ["user_alice", "core_kb"]
    assert [(s.owner_type, s.owner_id) for s in scoped] == [("user", "alice"), ("core", "")]


@pytest.mark.parametrize("bad", ["../bob", "Al", "a" * 41, "bob;drop", "", "Bob"])
def test_invalid_user_id_rejected(bad):
    with pytest.raises(ValueError):
        user_collection_name(bad)


def test_missing_user_collection_is_skipped(p5_client, p5_ef, caplog):
    caplog.set_level("INFO", logger="ai.retrieval")
    scoped = scope_collections(p5_client, "carol", p5_ef)
    assert [s.collection.name for s in scoped] == ["core_kb"]
    assert "event=retrieve.collection_missing collection=user_carol user=carol" in caplog.text


def test_tag_overrides_stored_owner_fields():
    sc = ScopedCollection("user", "alice", collection=None)
    m = tag({"owner_type": "core", "owner_id": "mallory", "doc_id": "d1"}, sc, "d1:v1:0")
    assert m == {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "chunk_id": "d1:v1:0"}


def test_sort_top_k_orders_by_score_then_chunk_id():
    hits = [RetrievedChunk("b", {"chunk_id": "b"}, 0.5), RetrievedChunk("a", {"chunk_id": "a"}, 0.5),
            RetrievedChunk("c", {"chunk_id": "c"}, 0.9)]
    assert [h.metadata["chunk_id"] for h in sort_top_k(hits, 2)] == ["c", "a"]
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_retrieval_scope.py -v`
- **Expected:** `10 passed` (1 + 6 parametrized + 1 + 1 + 1). Log captured in the missing-collection test:

```
… | INFO  | ai.retrieval | event=retrieve.collection_missing collection=user_carol user=carol
```

  If the installed chromadb raises a different class for a missing collection, `test_missing_user_collection_is_skipped` fails. Add that class to the `except` tuple; do not catch bare `Exception`.
- **Dependencies:** P0, P1B (fixture) · **Parallel:** yes (with P5-01; the test file needs P5-01's fixtures, so run it after both are merged)
- **Commit:** `feat(retrieval): add result model and user+core scope [TASK-M1-P5-02]`

---

### TASK-M1-P5-03 — Dense retrieval over user + core

- **Objective:** vector-similarity search over the user's and the core collection, merged into one top-k list.
- **Files:** create `AI/ai_service/retrieval/dense.py`; test `AI/tests/test-scripts/test_retrieval_dense.py`.
- **Code** (chroma notes §1.8 `query`, §1.9 `where`; cosine distance = `1 − cosine similarity`, chroma §1.3 and embeddings notes §3):

```python
# AI/ai_service/retrieval/dense.py
from ai.retrieval.models import RetrievedChunk, sort_top_k
from ai.retrieval.scope import ScopedCollection, tag


def dense_search(scoped: list[ScopedCollection], query: str, k: int,
                 where: dict | None = None) -> list[RetrievedChunk]:
    hits: list[RetrievedChunk] = []
    for sc in scoped:
        size = sc.collection.count()
        if size == 0:
            continue                                  # n_results must be >= 1
        res = sc.collection.query(
            query_texts=[query],                      # a list, even for one query
            n_results=min(k, size),
            where=where or None,                      # {} is not a valid filter
            include=["documents", "metadatas", "distances"],
        )
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                        res["metadatas"][0], res["distances"][0]):
            hits.append(RetrievedChunk(doc, tag(meta, sc, cid), round(1.0 - float(dist), 4)))
    return sort_top_k(hits, k)
```

  Each collection returns up to `k`, so the merge sees at most `2k` hits and keeps the best `k`. A `where` filter runs inside each collection, so it can narrow the results but never reach another user's collection (case F3).

- **Tests:**

```python
# AI/tests/test-scripts/test_retrieval_dense.py
import numpy as np
import pytest
from p5_corpus import assert_case, load_queries, p5_client, p5_ef, show  # noqa: F401
from ai.retrieval.dense import dense_search
from ai.retrieval.scope import scope_collections

CASES = [q for q in load_queries() if q["strategy"] == "dense" and not q.get("live_only")]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_dense_cases(case, p5_client, p5_ef):
    scoped = scope_collections(p5_client, case["user_id"], p5_ef)
    results = dense_search(scoped, case["query"], case["k"], where=case.get("where"))
    show(case["id"], case["user_id"], "dense", case["query"], results)
    assert_case(case, results)


def test_dense_score_is_cosine_similarity(p5_client, p5_ef):
    query = "how many minutes does the lamp warm up"
    top = dense_search(scope_collections(p5_client, "alice", p5_ef), query, 1)[0]
    q, d = (np.array(v) for v in p5_ef([query, top.content]))
    cosine = float(q @ d / (np.linalg.norm(q) * np.linalg.norm(d)))   # = 1 - scipy distance.cosine
    assert top.score == pytest.approx(cosine, abs=1e-3)


def test_dense_always_returns_neighbours_but_never_other_users(p5_client, p5_ef):
    results = dense_search(scope_collections(p5_client, "alice", p5_ef), "QV-9032", 3)
    show("D-iso", "alice", "dense", "QV-9032", results)
    assert len(results) == 3                                   # dense returns k neighbours
    assert all(r.metadata["owner_id"] in ("alice", "") for r in results)


def test_empty_collection_is_skipped(tmp_path, p5_ef):
    import chromadb
    client = chromadb.PersistentClient(path=str(tmp_path))
    client.get_or_create_collection("user_dave", embedding_function=p5_ef,
                                    configuration={"hnsw": {"space": "cosine"}})
    assert dense_search(scope_collections(client, "dave", p5_ef), "anything", 3) == []
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_retrieval_dense.py -v -s`
- **Expected:** `10 passed` (D1–D4 and F1–F3 = 7 parametrized cases, plus 3 other tests; P2 is live-only and excluded). Printed output; the ranks are asserted, but the numbers are **illustrative** (simulated with an md5 + `[a-z0-9]+` fake, so P1B's hash will give different values):

```
[D1] user=alice strategy=dense query='how many minutes does the lamp warm up'
    1.   0.600  user  a11ce0000001:v1:1    The spectrometer lamp must warm up for twenty minutes be
    2.   0.289  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
    3.   0.265  user  a11ce0000002:v1:0    Packing list for the Lisbon conference: laptop charger,
[D2] user=bob strategy=dense query='how many paid vacation days per year'
    1.   0.550  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.283  user  b0b000000002:v1:0    Private note: my vacation cabin near Bergen is booked fr
    3.   0.218  user  b0b000000001:v1:1    Drone batteries are charged at room temperature and neve
[F1] user=alice strategy=dense query='pipette tips and nitrile gloves'
    1.   0.596  user  a11ce0000001:v1:2    | item | quantity | | pipette tips | 400 | | nitrile glov
[F3] user=alice strategy=dense query='drone batteries'
    (no results)
```

- **Dependencies:** P5-01, P5-02, P4 (collection layout) · **Parallel:** **yes, with P5-04**
- **Commit:** `feat(retrieval): add dense search over user and core [TASK-M1-P5-03]`

---

### TASK-M1-P5-04 — Sparse BM25 retrieval over user + core

- **Objective:** keyword (BM25) search over the same scope, using `BM25Retriever` from `langchain-community`.
- **Files:** create `AI/ai_service/retrieval/sparse.py`; test `AI/tests/test-scripts/test_retrieval_sparse.py`.
- **Code** (rag notes "Sparse retrieval": BM25 via `BM25Retriever`; chroma §1.5 `get` + §1.9 `where`; flagged APIs in §2.5):

```python
# AI/ai_service/retrieval/sparse.py
import re

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

from ai.retrieval.models import RetrievedChunk, sort_top_k
from ai.retrieval.scope import ScopedCollection, tag

TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")     # keeps codes like zx-4471 whole


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def load_documents(scoped: list[ScopedCollection], where: dict | None = None) -> list[Document]:
    """Read every in-scope chunk (optionally filtered) as LangChain Documents."""
    docs: list[Document] = []
    for sc in scoped:
        got = sc.collection.get(where=where or None, include=["documents", "metadatas"])
        for cid, text, meta in zip(got["ids"], got["documents"], got["metadatas"]):
            docs.append(Document(page_content=text, metadata=tag(meta, sc, cid)))
    return docs


def sparse_search(scoped: list[ScopedCollection], query: str, k: int,
                  where: dict | None = None) -> list[RetrievedChunk]:
    docs = load_documents(scoped, where)
    tokens = tokenize(query)
    if not docs or not tokens:
        return []                                   # BM25Okapi cannot be built on an empty corpus
    # ONE index over user + core, so IDF (and therefore scores) are comparable across both.
    retriever = BM25Retriever.from_documents(docs, k=k, preprocess_func=tokenize)
    top_docs = retriever.invoke(query)              # top-k Documents, no scores
    raw = retriever.vectorizer.get_scores(tokens)   # BM25Okapi score per document, same order
    score_of = {d.metadata["chunk_id"]: float(s) for d, s in zip(retriever.docs, raw)}
    wanted = set(tokens)
    hits = [RetrievedChunk(d.page_content, d.metadata, round(score_of[d.metadata["chunk_id"]], 4))
            for d in top_docs
            if wanted & set(tokenize(d.page_content))]    # no shared word → not a hit
    return sort_top_k(hits, k)
```

  The `where` filter is applied in `collection.get()` **before** BM25 is built, so filtered-out chunks do not affect IDF either.

  Why "shares a word" and not "score > 0": on a tiny corpus BM25 can score a real match at or below 0. A word in 1 of 2 documents has IDF `log(1.5/1.5) = 0`; with a single document the IDF is negative (`rank_bm25` replaces it with `0.25 × average IDF`, which is also negative). Checked during planning: the F1-style filter `content_type = "table"` leaves one chunk, and "nitrile gloves" scores **−0.549** on it. The overlap rule keeps that match and still drops zero-overlap chunks (case P1).

- **Tests:**

```python
# AI/tests/test-scripts/test_retrieval_sparse.py
import pytest
from p5_corpus import assert_case, load_queries, p5_client, p5_ef, show  # noqa: F401
from ai.retrieval.scope import scope_collections
from ai.retrieval.sparse import sparse_search, tokenize

CASES = [q for q in load_queries() if q["strategy"] == "sparse"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_sparse_cases(case, p5_client, p5_ef):
    scoped = scope_collections(p5_client, case["user_id"], p5_ef)
    results = sparse_search(scoped, case["query"], case["k"], where=case.get("where"))
    show(case["id"], case["user_id"], "sparse", case["query"], results)
    assert_case(case, results)


def test_tokenize_keeps_codes_and_drops_punctuation():
    assert tokenize("Order QV-9032, firmware ZX-4471.") == ["order", "qv-9032", "firmware", "zx-4471"]


def test_rare_code_score_is_exact_bm25(p5_client, p5_ef):
    top = sparse_search(scope_collections(p5_client, "alice", p5_ef), "ZX-4471", 3)[0]
    assert top.score == pytest.approx(1.4720, abs=1e-4)     # rank_bm25 defaults, 8 docs in scope


def test_where_is_applied_before_bm25(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    tables = sparse_search(scoped, "nitrile gloves", 3, where={"content_type": "table"})
    assert [r.metadata["chunk_id"] for r in tables] == ["a11ce0000001:v1:2"]
    assert tables[0].score == pytest.approx(-0.5493, abs=1e-4)   # 1-doc corpus: negative IDF, still a hit
    assert sparse_search(scoped, "nitrile gloves", 3, where={"content_type": "text"}) == []


def test_empty_query_or_empty_scope_returns_nothing(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    assert sparse_search(scoped, "?!", 3) == []
    assert sparse_search(scoped, "ZX-4471", 3, where={"doc_id": "does-not-exist"}) == []
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_retrieval_sparse.py -v -s`
- **Expected:** `10 passed` (S1–S5 and P1 = 6 parametrized cases, plus 4 other tests). Printed output (scores are **exact**):

```
[S1] user=alice strategy=sparse query='ZX-4471'
    1.   1.472  user  a11ce0000001:v1:0    Calibration log for the Brightwater spectrometer: firmwa
[S2] user=bob strategy=sparse query='ZX-4471'
    (no results)
[S3] user=alice strategy=sparse query='QV-9032'
    (no results)
[S4] user=bob strategy=sparse query='QV-9032'
    1.   1.481  user  b0b000000001:v1:0    Purchase order QV-9032 covers the replacement drone batt
[S5] user=alice strategy=sparse query='SM-12 optical window'
    1.   5.042  core  c0de00000002:v1:1    Maintenance standard SM-12: clean the spectrometer optic
[P1] user=alice strategy=sparse query='How soon after shopping should I claim reimbursement?'
    (no results)
```

- **Dependencies:** P5-01, P5-02, P4 · **Parallel:** **yes, with P5-03**
- **Commit:** `feat(retrieval): add sparse BM25 search over user+core [TASK-M1-P5-04]`

---

### TASK-M1-P5-05 — `retrieve()` dispatcher and log event

- **Objective:** one public function that validates input, opens the scope, runs the chosen strategy and logs one `event=retrieve.done` line. Phase 6 calls this function.
- **Files:** create `AI/ai_service/retrieval/service.py`; modify `AI/ai_service/retrieval/__init__.py`; test `AI/tests/test-scripts/test_retrieval_service.py`.
- **Code:**

```python
# AI/ai_service/retrieval/service.py
import logging

import chromadb

from ai.config import get_settings
from ai.retrieval.dense import dense_search
from ai.retrieval.models import STRATEGIES, RetrievedChunk
from ai.retrieval.scope import scope_collections
from ai.retrieval.sparse import sparse_search

log = logging.getLogger("ai.retrieval")
MAX_K = 20
SEARCH = {"dense": dense_search, "sparse": sparse_search}


def retrieve(user_id: str, query: str, strategy: str = "dense", k: int = 4, *,
             where: dict | None = None, client=None, embedding_function=None) -> list[RetrievedChunk]:
    """Top-k chunks for user_id from user_<user_id> + core_kb only. Raises ValueError on bad input."""
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {STRATEGIES}, got {strategy!r}")
    if not 1 <= k <= MAX_K:
        raise ValueError(f"k must be between 1 and {MAX_K}")
    if not query or not query.strip():
        raise ValueError("query must not be empty")
    if client is None:
        client = chromadb.PersistentClient(path=str(get_settings().chroma_path))   # chroma §1.2
    if embedding_function is None:
        from ai.llm.client import get_chroma_embedding_function                    # P1B factory
        embedding_function = get_chroma_embedding_function()

    scoped = scope_collections(client, user_id, embedding_function)   # validates user_id
    results = SEARCH[strategy](scoped, query, k, where)

    user_hits = sum(r.metadata["owner_type"] == "user" for r in results)
    log.info(
        "event=retrieve.done strategy=%s user=%s k=%d results=%d user_hits=%d core_hits=%d top=%s top_score=%s",
        strategy, user_id, k, len(results), user_hits, len(results) - user_hits,
        results[0].metadata["chunk_id"] if results else "-",
        f"{results[0].score:.3f}" if results else "-",
    )
    return results
```

```python
# AI/ai_service/retrieval/__init__.py
from ai.retrieval.models import STRATEGIES, RetrievedChunk
from ai.retrieval.service import retrieve

__all__ = ["STRATEGIES", "RetrievedChunk", "retrieve"]
```

  The query text is not logged (it can contain private content); the event records sizes and ids only.

- **Tests:**

```python
# AI/tests/test-scripts/test_retrieval_service.py
import pytest
from p5_corpus import p5_client, p5_ef, show  # noqa: F401
from ai.retrieval import retrieve

PROBES = ["ZX-4471", "QV-9032", "drone batteries", "spectrometer lamp", "vacation cabin Bergen",
          "Brightwater Lisbon", "Tromso purchase order"]
DOC_PREFIX = {"alice": "a11ce", "bob": "b0b"}


def test_retrieve_logs_done_event(p5_client, p5_ef, caplog):
    caplog.set_level("INFO", logger="ai.retrieval")
    retrieve("alice", "ZX-4471", "sparse", 3, client=p5_client, embedding_function=p5_ef)
    print("\n" + caplog.text)
    assert ("event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 "
            "top=a11ce0000001:v1:0 top_score=1.472") in caplog.text


@pytest.mark.parametrize("args", [
    ("alice", "q", "hybrid", 3), ("alice", "q", "dense", 0), ("alice", "q", "dense", 21),
    ("alice", "   ", "dense", 3), ("Bob!", "q", "dense", 3),
])
def test_retrieve_rejects_bad_input(args, p5_client, p5_ef):
    with pytest.raises(ValueError):
        retrieve(*args, client=p5_client, embedding_function=p5_ef)


@pytest.mark.parametrize("strategy", ["dense", "sparse"])
@pytest.mark.parametrize("user,other", [("alice", "bob"), ("bob", "alice")])
def test_isolation_user_never_sees_other_users_chunks(strategy, user, other, p5_client, p5_ef):
    for probe in PROBES:
        results = retrieve(user, probe, strategy, 5, client=p5_client, embedding_function=p5_ef)
        assert all(r.metadata["owner_id"] in (user, "") for r in results), probe
        assert not any(r.metadata["chunk_id"].startswith(DOC_PREFIX[other]) for r in results), probe
        assert all(r.metadata["owner_type"] in ("user", "core") for r in results)


@pytest.mark.parametrize("strategy", ["dense", "sparse"])
@pytest.mark.parametrize("user", ["alice", "bob"])
def test_core_chunk_is_visible_to_every_user(strategy, user, p5_client, p5_ef):
    results = retrieve(user, "paid vacation days", strategy, 3, client=p5_client, embedding_function=p5_ef)
    show("CORE", user, strategy, "paid vacation days", results)
    assert results[0].metadata["chunk_id"] == "c0de00000001:v1:0"
    assert results[0].metadata["owner_type"] == "core"
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_retrieval_service.py -v -s`
- **Expected:** `14 passed` (1 + 5 + 4 + 4). Log and print excerpt:

```
… | INFO  | ai.retrieval | event=retrieve.done strategy=sparse user=alice k=3 results=1 user_hits=1 core_hits=0 top=a11ce0000001:v1:0 top_score=1.472

[CORE] user=bob strategy=sparse query='paid vacation days'
    1.   3.182  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.770  user  b0b000000002:v1:0    Private note: my vacation cabin near Bergen is booked fr
    3.   0.722  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
```

- **Dependencies:** P5-03, P5-04 · **Parallel:** no
- **Commit:** `feat(retrieval): add retrieve dispatcher and log event [TASK-M1-P5-05]`

---

### TASK-M1-P5-06 — `POST /ai/retrieve` route

- **Objective:** expose `retrieve()` over HTTP with the Phase 0 §3.4 contract, plus an optional `where` filter.
- **Files:** create `AI/ai_service/api/routes_retrieve.py`; modify `AI/ai_service/api/app.py` (one `include_router` line; other phases also add routers here, so merge carefully); test `AI/tests/test-scripts/test_api_retrieve.py`.
- **Code:**

```python
# AI/ai_service/api/routes_retrieve.py
from typing import Any, Literal

import chromadb
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai.config import get_settings
from ai.retrieval import retrieve
from ai.retrieval.scope import USER_ID_PATTERN

router = APIRouter(prefix="/ai", tags=["retrieval"])


class RetrieveRequest(BaseModel):
    user_id: str = Field(pattern=USER_ID_PATTERN)
    query: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(default=4, ge=1, le=20)
    where: dict[str, Any] | None = None          # optional Chroma metadata filter (chroma §1.9)


class RetrieveResult(BaseModel):
    content: str
    metadata: dict[str, Any]
    score: float


class RetrieveResponse(BaseModel):
    results: list[RetrieveResult]


def get_chroma_client():
    return chromadb.PersistentClient(path=str(get_settings().chroma_path))


def get_embedding_function():
    from ai.llm.client import get_chroma_embedding_function
    return get_chroma_embedding_function()


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve_route(req: RetrieveRequest, client=Depends(get_chroma_client),
                   ef=Depends(get_embedding_function)) -> RetrieveResponse:
    try:
        chunks = retrieve(req.user_id, req.query, req.strategy, req.k,
                          where=req.where, client=client, embedding_function=ef)
    except ValueError as e:                       # bad filter or input that passed pydantic
        raise HTTPException(status_code=400, detail=str(e)) from e
    return RetrieveResponse(results=[RetrieveResult(**c.to_dict()) for c in chunks])
```

```python
# AI/ai_service/api/app.py — inside create_app(), after the health route
from ai.api.routes_retrieve import router as retrieve_router
app.include_router(retrieve_router)
```

  If Phase 4 already provides a shared Chroma client dependency, replace `get_chroma_client` with it. The test overrides both dependencies either way.

- **Tests:**

```python
# AI/tests/test-scripts/test_api_retrieve.py
import pytest
from fastapi.testclient import TestClient
from p5_corpus import p5_client, p5_ef  # noqa: F401
from ai.api.app import create_app
from ai.api.routes_retrieve import get_chroma_client, get_embedding_function


@pytest.fixture()
def http(p5_client, p5_ef):
    app = create_app()
    app.dependency_overrides[get_chroma_client] = lambda: p5_client
    app.dependency_overrides[get_embedding_function] = lambda: p5_ef
    return TestClient(app)


def test_sparse_returns_contract_shape(http):
    r = http.post("/ai/retrieve", json={"user_id": "alice", "query": "ZX-4471", "strategy": "sparse", "k": 3})
    print("\n", r.json())
    assert r.status_code == 200
    (hit,) = r.json()["results"]
    assert set(hit) == {"content", "metadata", "score"}
    assert hit["metadata"]["chunk_id"] == "a11ce0000001:v1:0"
    assert hit["metadata"]["owner_type"] == "user"


def test_dense_with_where_filter(http):
    body = {"user_id": "alice", "query": "pipette tips and nitrile gloves", "strategy": "dense",
            "k": 3, "where": {"content_type": "table"}}
    results = http.post("/ai/retrieve", json=body).json()["results"]
    assert [x["metadata"]["chunk_id"] for x in results] == ["a11ce0000001:v1:2"]


def test_bob_cannot_reach_alices_code(http):
    r = http.post("/ai/retrieve", json={"user_id": "bob", "query": "ZX-4471", "strategy": "sparse", "k": 3})
    assert r.json() == {"results": []}


@pytest.mark.parametrize("body", [
    {"user_id": "alice", "query": "x", "strategy": "hybrid", "k": 3},
    {"user_id": "alice", "query": "x", "strategy": "dense", "k": 0},
    {"user_id": "Bob!", "query": "x", "strategy": "dense", "k": 3},
    {"user_id": "alice", "query": "", "strategy": "dense", "k": 3},
])
def test_invalid_body_is_422(http, body):
    assert http.post("/ai/retrieve", json=body).status_code == 422


def test_malformed_where_is_400(http):
    body = {"user_id": "alice", "query": "x", "strategy": "dense", "k": 3, "where": {"$bogus": 1}}
    assert http.post("/ai/retrieve", json=body).status_code == 400
```

- **Run:** From `AI-Harness/AI`: `python -m pytest tests/test-scripts/test_api_retrieve.py -v -s`
- **Expected:** `8 passed`; first print:

```
{'results': [{'content': 'Calibration log for the Brightwater spectrometer: firmware build ZX-4471 fixed the drifting baseline on channel seven.', 'metadata': {..., 'doc_id': 'a11ce0000001', 'version': 1, 'owner_type': 'user', 'owner_id': 'alice', 'chunk_id': 'a11ce0000001:v1:0'}, 'score': 1.472}]}
```

  If chromadb raises a non-`ValueError` for the malformed filter, catch that class too in the route (keep the 400). Manual check against the real store after P4 has embedded documents:

```bash
# Start the AI service first: cd AI && python run_ai.py
curl -X POST http://localhost:8002/ai/retrieve \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"alice","query":"greenhouse","strategy":"sparse","k":3}' | jq .
```

- **Dependencies:** P5-05, P0-06 · **Parallel:** no
- **Commit:** `feat(api): add POST /ai/retrieve endpoint [TASK-M1-P5-06]`

---

### TASK-M1-P5-07 — Opt-in live test with real embeddings

- **Objective:** show the real difference between the strategies: dense finds a paraphrase with **no** shared words, sparse does not; sparse finds the rare code.
- **Files:** create `AI/tests/test-scripts/test_retrieval_live.py`.
- **Tests:**

```python
# AI/tests/test-scripts/test_retrieval_live.py
import chromadb
import pytest
from p5_corpus import load_queries, seed, show
from ai.config import get_settings
from ai.retrieval import retrieve

pytestmark = pytest.mark.live
CASES = {q["id"]: q for q in load_queries()}


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    s = get_settings()
    if not s.llm_base_url or not s.embedding_api_key:      # Phase 0 §3.2 contract update
        pytest.skip("LLM_BASE_URL or EMBEDDING_API_KEY not set")
    from ai.llm.client import get_chroma_embedding_function
    ef = get_chroma_embedding_function()
    client = chromadb.PersistentClient(path=str(tmp_path_factory.mktemp("p5-live")))
    seed(client, ef)                                 # 11 chunks → one embeddings call per collection
    return client, ef


def run(case, live):
    client, ef = live
    res = retrieve(case["user_id"], case["query"], case["strategy"], case["k"],
                   where=case.get("where"), client=client, embedding_function=ef)
    show(case["id"], case["user_id"], case["strategy"], case["query"], res)
    return res


def test_dense_finds_paraphrase_without_shared_words(live):
    assert run(CASES["P2"], live)[0].metadata["chunk_id"] == "c0de00000001:v1:1"


def test_sparse_misses_the_same_paraphrase(live):
    assert run(CASES["P1"], live) == []


def test_sparse_finds_rare_code_dense_is_informational(live):
    assert run(CASES["S1"], live)[0].metadata["chunk_id"] == "a11ce0000001:v1:0"
    run({**CASES["S1"], "id": "S1-dense", "strategy": "dense"}, live)   # printed only, not asserted
```

- **Run:** From `AI-Harness/AI`: `python -m pytest -m live tests/test-scripts/test_retrieval_live.py -v -s`
- **Expected:** `3 passed` when `LLM_BASE_URL` and `EMBEDDING_API_KEY` are set (embedding model `text-embedding-3-small` via the course OpenAI-compatible gateway); otherwise `3 skipped`. Only embeddings are called, never the chat model, so `LLM_API_KEY` is not needed here. Shape of the print (real scores vary by model):

```
[P2] user=alice strategy=dense query='How soon after shopping should I claim reimbursement?'
    1.   0.6xx  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
[P1] user=alice strategy=sparse query='How soon after shopping should I claim reimbursement?'
    (no results)
```

  The default offline run (`pytest` with no `-m`) reports these as deselected.
- **Dependencies:** P5-05, P0-07 (gateway `LLM_BASE_URL` still unknown: blocker recorded in Phase 0) · **Parallel:** no
- **Commit:** `test(retrieval): add live dense vs sparse test [TASK-M1-P5-07]`

---

### TASK-M1-P5-08 — Phase 5 plan, flow diagram and mock corpus

- **Objective:** commit this plan, its SVG and the mock corpus (all created during planning).
- **Files:** `docs/planning/AI_lvl2/milestone_1/phase-5-retrieval-dense-sparse.md`, `docs/planning/AI_lvl2/milestone_1/assets/phase-5-flow.svg`, `AI/tests/test-assets/p5-retrieval/{alice,bob,core,queries}.json`, `AI/tests/test-assets/p5-retrieval/README.md`.
- **Tests:** Verify JSON and SVG files are valid with: `python -c "import json,glob,xml.etree.ElementTree as E; [json.load(open(f,encoding='utf-8')) for f in glob.glob('AI/tests/test-assets/p5-retrieval/*.json')]; E.parse('docs/planning/AI_lvl2/milestone_1/assets/phase-5-flow.svg'); print('p5 assets ok')"` → `p5 assets ok`.
- **Dependencies:** none · **Parallel:** yes
- **Commit:** `docs(retrieval): add phase-5 plan, diagram and corpus [TASK-M1-P5-08]`

  CLAUDE.md asks for one objective per commit. If the reviewer wants test data separate from docs, split this task into `docs(retrieval): add phase-5 plan and flow diagram [TASK-M1-P5-08]` and fold the corpus into P5-01's commit.

---

## 4. Full Phase 5 run

From `AI-Harness/AI`:

```bash
python -m pytest \
  tests/test-scripts/test_p5_corpus.py \
  tests/test-scripts/test_retrieval_scope.py \
  tests/test-scripts/test_retrieval_dense.py \
  tests/test-scripts/test_retrieval_sparse.py \
  tests/test-scripts/test_retrieval_service.py \
  tests/test-scripts/test_api_retrieve.py \
  -v -s

# Optional: live test with real embeddings (requires LLM_BASE_URL and EMBEDDING_API_KEY)
python -m pytest -m live tests/test-scripts/test_retrieval_live.py -v -s
```

Then the whole AI suite (`python -m pytest` in `AI/`) must stay green.

---

## 5. Contract assumptions

| # | Assumption | Owner | If it turns out different |
|---|---|---|---|
| A1 | P4 creates `user_<user_id>` and `core_kb` with `configuration={"hnsw": {"space": "cosine"}}` (chroma §1.3). On chromadb < 1.0 this is `metadata={"hnsw:space": "cosine"}` | P4 | For an `l2` space with normalised vectors, use `score = 1 − distance / 2` in `dense.py` (one line) |
| A2 | Chunks are stored with ids `"{doc_id}:v{version}:{chunk_index}"`, documents = chunk text, and the §3.7 metadata including `owner_type`, `owner_id`, `doc_id`, `version`, `content_type` | P4 (P0 §3.7) | `tag()` already overrides the owner fields, so only the filter keys are affected |
| A3 | Phase 5 uses only the chromadb `Collection` API: `client.get_collection(name, embedding_function)`, `collection.count()`, `.query(query_texts, n_results, where, include)`, `.get(where, include)`. It does **not** call `UserDocumentStore` methods, so P4's method names do not matter | P5 | If P4 wants all access to go through `UserDocumentStore`, add a `.collection` property there and pass it to `ScopedCollection` |
| A4 | The embedding function passed to `get_collection` is the one P4 used to write (real: `get_chroma_embedding_function()`; tests: `FakeEmbeddingFunction`) | P1B / P4 | chromadb ≥ 1.0 may raise on an embedding-function name conflict: then pass the same object or factory everywhere |
| A5 | `FakeEmbeddingFunction` is deterministic across processes (hashlib, not `hash()`), 64-dim, bag-of-words, L2-normalised (P0 §3.8) | P1B | Dense offline ranks were verified for 12 such variants (§2.3). A fake that is not bag-of-words needs the D-cases re-checked |
| A6 | `ai_service.llm.client.get_chroma_embedding_function()` exists, needs no arguments, and uses `EMBEDDING_API_KEY` (not `LLM_API_KEY`) with the shared `LLM_BASE_URL` (P0 §3.2 update) | P1B (P0 §3.8) | Adjust the two lazy imports in `service.py` and `routes_retrieve.py` |
| A7 | `user_id` reaching the AI service has already been authenticated by the backend (`X-User-Id`, D5); the AI trusts it but re-validates its format | P1A / P6 | — |
| A8 | `langchain_community.retrievers.BM25Retriever` exposes `vectorizer` (`rank_bm25.BM25Okapi`) and `docs`, and `from_documents` accepts `k` and `preprocess_func` (true for langchain-community 0.3) | P0 deps | Use the §2.5 fallbacks |

---

## 6. Later (not Milestone 1)

- **Hybrid:** run both strategies and fuse the two ranked lists with Reciprocal Rank Fusion (rank-based, so the incompatible score scales do not matter). The notes mention "Hybrid (dense + sparse combined)" only as a recommendation, so it stays out of M1.
- **`search_type="mmr"` / `"similarity_score_threshold"`** (rag notes): need `langchain-chroma`'s `as_retriever`, which is not in the P0 dependency list.
- **Cache the BM25 index** per user. M1 rebuilds it on every call: fine for hundreds of chunks, slow for tens of thousands.
- **AI-03 routing and reranking**, **AI-16 keeping old versions searchable** (P0 D8 deletes old chunks).

---

## 7. Open questions

1. **Backend wrapper.** Is a backend `GET/POST /api/retrieve` (via `ai_client.retrieve`) wanted for the UI, for example a "show sources" debug panel? This plan assumes no, because P6 does not need it. If yes, it is one task in P1A style that forwards `X-User-Id` as `user_id`, so a user can never pass another id.
2. **Weak dense hits.** Dense always returns `k` neighbours, even unrelated ones (with the fake, "QV-9032" for alice returns 3 chunks with low scores). Should P6 apply a minimum score, or leave the decision to the "answer only from context" prompt?
3. **Strategy default.** `/api/ask` takes `strategy` from the client (P0 §3.3). Should the backend default be `dense` (as here) or `sparse`?

---

## 8. Phase 5 done when

- [x] `AI/ai_service/retrieval/` exists with `models.py`, `scope.py`, `dense.py`, `sparse.py`, `service.py`, and `retrieve` is importable from `ai_service.retrieval`.
- [x] Offline tests pass: corpus, scope, dense, sparse, service, API (`-s` prints every ranked list with scores).
- [x] Isolation matrix passes for both strategies: alice never receives a `b0b…` chunk, bob never an `a11ce…` chunk, and both receive the core holiday chunk.
- [x] S1/S4 (rare codes) are found by sparse; P1 (zero-overlap paraphrase) returns `[]` from sparse.
- [x] `event=retrieve.done strategy=… user=… k=… results=…` appears once per call in the `ai_service.retrieval` log.
- [x] `POST /ai/retrieve` returns `{"results": [{"content", "metadata", "score"}]}`; bad bodies give 422, bad filters 400.
- [x] Live test passes when `LLM_BASE_URL` and `EMBEDDING_API_KEY` are set, or is skipped and the P0-07 blocker is still recorded.
- [x] Whole `AI/` suite green; 8 commits, each with `[TASK-M1-P5-nn]` in the subject.

**Status: ✅ COMPLETE** (2026-12-27). Reports: [Phase5_Overall_report.md](../../../reports/Phase5_Overall_report.md).

**Implementation notes.** The code package is `ai_service` (the plan text says `ai`); the user-id rule and `core_kb` name are reused from `ai_service/vectorstore/store.py`; `retrieve()` converts Chroma's `InvalidArgumentError` into `ValueError`; the route reuses `api/deps.get_chroma_client`. 58 offline tests and 3 live tests pass.
