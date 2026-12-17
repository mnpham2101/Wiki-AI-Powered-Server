# Phase 3 Execution Plan — AI Backend, RAG Engine & Prompts

**Scope:** TASK-301, TASK-302, TASK-303, TASK-304 of
[tasklist.md](tasklist.md). TASK-305 (latency logs) needs a working store and
TASK-306 (Sprint tracking) is management work; both are out of scope here.

Every subtask breakdown links back to this plan
(`task_301_breakdown.md` … `task_304_breakdown.md`), and every commit follows
[.claude/commit-template.md](../../.claude/commit-template.md) (type prefix,
one objective, `Task-ID` trailer).

# The system in one picture

![Ingest and query flows: upload endpoint, parsers, chunker, embedder, Qdrant, hybrid RAG, PromptRegistry, LLM, cited answer](../../assets/phase3-rag-pipeline.svg)

The same diagram is embedded in all four breakdowns, so each task shows where
it sits. Two flows share one Qdrant database:

- **Ingest** (`POST /api/upload`): file → parsers (201/202) → chunker (201-a)
  → `Chunk[]` → **embed and store (301)**. The endpoint is **303**.
- **Query** (`POST /api/query`): question → **hybrid RAG (302)** →
  top-k chunks → **PromptRegistry (304)** → LLM → answer with citations. The
  endpoint and orchestration is **303**.

# Tasks, branches and ownership

| Task | Branch | Worktree | Owns (new) | Depends on |
| --- | --- | --- | --- | --- |
| TASK-301 Vector DB | `Task-301` | repo root | `backend/app/vectorstore/`, `tests/vectorstore/` | `Chunk` (201-a) |
| TASK-302 Hybrid RAG | `Task-302` | `.worktrees/Task-302` | `backend/app/rag/`, `tests/rag/` | contract of 301 (below) |
| TASK-303 Query API | `Task-303` | `.worktrees/Task-303` | `backend/app/api/`, `app/main.py`, `tests/api/` | contracts of 302 and 304 |
| TASK-304 Prompts | `Task-304` | `.worktrees/Task-304` | `backend/app/prompts/`, `tests/prompts/` | none |

`Task-302`, `Task-303` and `Task-304` are branched from `Task-301` **after**
this plan and the shared diagram are committed, so all four carry the same
plan. `Task-301` was merged with `Task-203` so it also has the Phase 2
ingestion pipeline. Worktrees live in `.worktrees/` (git-ignored) so the four
branches can be edited at the same time without stashing or switching.

**Rule: a task edits only the paths it owns.** The only shared files are
`backend/requirements.txt` (each task appends its own dependencies) and
`tasklist.md` (each task changes only its own row). Conflicts there are
trivial to merge.

## Existing work by teammates

Other branches on `origin` already contain FastAPI and vector-store code
(`task201_api-upload-file-endpoint`: `app/main.py`, `config.py`,
`storage.py`, `schemas.py`; `task301_qrant-vector-database`,
`TASK-301_AI-backend-and-chromadb`, `AI_DEV`: FAISS or Chroma
`vector_store.py` and `rag_engine.py`). They are **not** merged into `main`.
This plan does not depend on them and does not edit their files. TASK-303
reuses the upload app from `task201_api-upload-file-endpoint` when it is
merged (it is the same assignee); until then it builds its app factory in
`app/api/` and `app/main.py` only if none exists. Reconcile the FAISS/Chroma
branches with the Qdrant decision before merging to `main` (see Risks).

# Contracts between tasks

Tasks run in parallel, so they meet at **interfaces**, not at each other's
code. A consumer declares the port it needs as a `typing.Protocol` inside its
own package; the provider must satisfy it structurally. Nothing in 302, 303
or 304 imports another task's package until the integration wave.

## 301 provides — `app.vectorstore`

```python
@dataclass(frozen=True)
class ScoredChunk:            # one search hit
    chunk: Chunk              # app.chunking.Chunk, rebuilt from the payload
    score: float              # higher is better

class Embedder(Protocol):
    dim: int
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

class VectorStore(Protocol):
    def ensure_workspace(self, workspace_id: str) -> None: ...
    def upsert(self, workspace_id: str, chunks: Sequence[Chunk],
               vectors: Sequence[Sequence[float]]) -> int: ...
    def search(self, workspace_id: str, vector: Sequence[float], k: int,
               filters: Mapping[str, Any] | None = None) -> list[ScoredChunk]: ...
    def iter_chunks(self, workspace_id: str,
                    filters: Mapping[str, Any] | None = None) -> Iterator[Chunk]: ...
    def delete_document(self, workspace_id: str, doc_id: str) -> int: ...
    def delete_workspace(self, workspace_id: str) -> None: ...
    def count(self, workspace_id: str) -> int: ...

def index_chunks(workspace_id, chunks, embedder, store) -> IndexReport: ...
def get_embedder() -> Embedder: ...
def get_store() -> VectorStore: ...
```

`iter_chunks` exists because BM25 (302) needs the chunk texts of a workspace.
Filter keys: `doc_id`, `chunk_type`, `process_id`, `requirement_ids`.

## 302 provides — `app.rag`

```python
@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float              # final score after rerank
    sources: tuple[str, ...]  # which retrievers found it: "vector", "bm25"

class Retriever(Protocol):
    def retrieve(self, workspace_id: str, query: str, k: int = 5,
                 filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]: ...

def build_retriever(store, embedder, *, reranker=None, config=None) -> Retriever: ...
```

302's own ports: `VectorIndex` (the `search` and `iter_chunks` methods of
`VectorStore`) and `QueryEmbedder` (`embed`). 302 tests use in-memory fakes.

## 304 provides — `app.prompts`

```python
@dataclass(frozen=True)
class ContextItem:            # what the prompt needs; no dependency on Chunk
    label: int                # the [n] the model must cite
    source: str               # file name / document title
    location: str             # heading path, "A > B > C"
    chunk_type: str           # "text" | "table" | "diagram"
    text: str

@dataclass(frozen=True)
class ChatMessage:
    role: str                 # "system" | "user"
    content: str

class PromptRegistry:
    def names(self) -> list[str]: ...
    def get(self, name: str, version: str | None = None) -> PromptTemplate: ...
    def render(self, name: str, *, question: str,
               contexts: Sequence[ContextItem], process_id: str | None = None,
               version: str | None = None) -> list[ChatMessage]: ...
```

Templates cover the README's three analysis modes (traceability, consistency,
verifiability) plus a general Q&A template and per-process guidance for
MAN.3, SYS.2, SYS.3, SWE.1–SWE.4, SWE.6.

## 303 provides — `app.api`

- `GET /api/health`, `POST /api/upload`, `POST /api/query`,
  `GET /api/files`, all under one app factory `create_app(deps)`.
- `POST /api/query` body `{workspace_id, question, process_id?, mode?, k?}` →
  `{answer, sources: [{label, doc_id, source_filename, heading_path,
  chunk_type, score, text}]}`. The `sources` array is the contract the
  citation UI (TASK-404) reads.
- 303 declares its ports (`Retriever`, `PromptRenderer`, `Ingestor`,
  `LLMClient`) in `app/api/ports.py` and tests with fakes.

# Waves

## Wave 0 — foundation (sequential, done by the primary session)

1. Merge `Task-203` into `Task-301` (Phase 2 code available).
2. Commit the shared diagram, then this plan (`docs`).
3. Create `Task-302`, `Task-303`, `Task-304` from that commit and their
   worktrees.

## Wave 1 — documents (4 agents in parallel, one per task)

Each agent works in its own worktree and produces **only** its breakdown
file, then commits it (`docs`, its own `Task-ID`):

| Agent | File | Must contain |
| --- | --- | --- |
| A-301 | `task_301_breakdown.md` (revise the existing one) | Introduction; why RAG; what Qdrant is and alternatives; embeddings; the diagram; subtasks |
| A-302 | `task_302_breakdown.md` | Introduction; dense vs sparse retrieval; BM25; fusion (RRF); reranking; the diagram; subtasks |
| A-303 | `task_303_breakdown.md` | Introduction; REST/FastAPI concepts; request lifecycle; the diagram; subtasks |
| A-304 | `task_304_breakdown.md` | Introduction; prompt engineering for RAG; grounding and citations; PromptRegistry pattern; ASPICE prompts; the diagram; subtasks |

Format follows [task_202_breakdown.md](task_202_breakdown.md): *Introduction*
(what it is, what it delivers, what it does not do) → *Concept* (with the
diagram) → *Key concepts* table → *Design decisions* → *Subtasks* (each with
an objective, a checklist and a `[ ]` status mark) → *Out of scope*. Each
subtask file references this plan.

**Gate:** the primary session reviews all four files against this plan
(contracts match, no overlap) before Wave 2 starts.

## Wave 2 — implementation (4 agents in parallel, one per task)

Each agent implements its subtasks **in order, one commit per subtask, tests
in the same or the following commit**, in its own worktree. Independent
subtasks are listed so a task agent may hand a pure module to a helper agent
(helpers write files only, never run `git`; the task agent commits).

| Task | Subtask order | Parallel-safe inside the task |
| --- | --- | --- |
| 301 | 0 decisions/deps/config → 1 Embedder → 2 VectorStore + Qdrant → 3 indexer → 4 search → 5 backend wiring → 6 CLI → 7 tests | 1 ‖ 2 (after 0) |
| 302 | 0 models/ports → 1 BM25 → 2 fusion (RRF) → 3 reranker → 4 retriever → 5 CLI → 6 tests | 1 ‖ 2 ‖ 3 (after 0) |
| 303 | 0 ports/schemas → 1 app factory + health → 2 upload → 3 query → 4 error handling → 5 tests | 2 ‖ 3 (after 1) |
| 304 | 0 models + registry → 1 general Q&A template → 2 ASPICE mode templates → 3 process guidance → 4 context formatting/citations → 5 tests | 2 ‖ 3 ‖ 4 (after 1) |

Rules for every agent:

- Read the commit template and this plan first. Follow the atomic commit
  format; stage explicit paths only.
- Documents are already committed. If a document needs a correction found
  during implementation, commit it as a `docs` commit **before** the code
  commit it affects.
- Code against the contract, using fakes. No test may need a network, an API
  key or a model download; opt-in integration tests skip themselves.
- Do **not** mark a task or subtask done until its code is implemented and its
  tests pass (`python -m pytest backend/tests/<pkg>`).
- Task status changes are **separate** commits (`docs: Mark TASK-30x done`)
  touching only the tasklist row and the breakdown's `[x]` marks.
- Do not push and do not merge into other task branches.

## Wave 3 — integration (sequential, primary session)

1. Merge order: `Task-304` → `Task-301` → `Task-302` → `Task-303` (each
   merge runs the full test suite).
2. Integration commits (`feat`, `Task-ID: TASK-303`): wire the real store,
   retriever and registry into the API dependencies; add one end-to-end test
   (upload a sample Markdown → query → answer with sources) using fakes for
   the embedder and the LLM.
3. Status commits for anything still open. Push only when asked.

# Definition of done (per task)

- Every subtask in the breakdown is `[x]`, implemented as its own commit.
- The task's test package passes; the full backend suite still passes.
- The CLI (301, 302) or the endpoint (303) or the registry listing (304) can
  be run by hand as described in the breakdown.
- `tasklist.md` status set by a separate commit after the above.

# Risks

| Risk | Handling |
| --- | --- |
| Qdrant (task list) vs FAISS (README, WBS, teammate branches) | 301 Subtask 0 records the decision and fixes README/WBS; store is behind `VectorStore`, so FAISS stays possible. |
| Teammate branches also add `app/main.py`, `config.py`, `vector_store.py` | Phase 3 owns separate packages; reconcile at Wave 3 and before any merge to `main`. |
| Dependencies not installed (`qdrant-client`, `rank-bm25`, `fastapi`, `httpx`, `openai`) | Each subtask 0 adds its dependency to `requirements.txt` and installs it locally. |
| Reranker model needs a download | `Reranker` is a protocol; default falls back to a lexical/no-op reranker; the cross-encoder is optional and never used in tests. |
| No OpenAI key in the sandbox | Embedder and LLM are protocols with fakes; integration tests are opt-in. |
| Contract drift between parallel agents | Contracts above are the source of truth; a change needs a `docs` commit to this plan first. |
