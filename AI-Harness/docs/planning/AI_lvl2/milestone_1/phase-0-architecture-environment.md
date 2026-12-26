# Phase 0 — Architecture Design and Environment Setup

Plan: `m1-architecture-and-environment`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md`

---

## 1. Introduction

### What this phase does

Phase 0 fixes the architecture every later phase builds on, and makes a fresh clone runnable:

- folder layout that separates **controller/UI logic** (backend), **AI logic** (AI service) and **user workspaces** (Knowledge folders);
- the HTTP contracts between frontend, backend and AI service;
- the Python environment and dependencies (course libraries only for AI code);
- the SQL database (**SQLite**, a plain file — no server process to install);
- API keys in `AI-Harness/.env` (git-ignored) and a smoke test that proves which key works;
- logging conventions, shared data shapes (chunk metadata, collection names) and test fakes.

**This document is the source of truth for the shared contracts (§3).** Phase files 1A–6 reference it and must not redefine these names.

### Inputs from other phases

None. Phase 0 is the root.

### Outputs of this phase

| Output | Used by |
|---|---|
| Folder scaffold `backend/`, `AI/`, `Knowledge/…` | all phases |
| `.env` / `.env.example` with the variable names in §3.2 | all phases |
| `backend/requirements.txt`, `AI/requirements.txt`, `.venv` | all phases |
| `backend/app/config.py`, `AI/ai/config.py` | all phases |
| `backend/app/db.py` (SQLite schema + `init_db`) | P1A, P4, P6 |
| `logging_setup.py` in both packages | all phases |
| `/api/health`, `/ai/health`, run scripts | P1A, P1B, P6 |
| `AI/scripts/check_llm_key.py` + result recorded | P1B |
| Architecture SVGs (below) | everyone |

### Architecture diagrams

![Overall architecture](../../../assets/m1-architecture.svg)

![API calls between frontend, backend and AI](../../../assets/m1-api-calls.svg)

![Milestone 1 phase roadmap](../../../assets/m1-roadmap.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **0.1 Scaffold & config** | P0-01 folders + gitignore → P0-02 env vars + config loaders | sequential |
| **0.2 Runtime** | P0-03 venv + requirements → P0-04 SQLite → P0-05 logging → P0-06 health apps + run scripts | sequential (each imports the previous) |
| **0.3 Keys** | P0-07 key smoke test | after P0-03 |
| **0.4 Design docs** | P0-08 architecture SVGs + ADR notes | independent |

**Parallel:** 0.3 and 0.4 run in parallel with each other and with P0-04…P0-06 once P0-03 is done. 0.4 has no code dependency and can start immediately.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P0-01 | Folder scaffold and gitignore | M1-R00 | BE-17, CORE-09 |
| TASK-M1-P0-02 | Environment variables and config loaders | M1-R00 | BE-17, AI-19 |
| TASK-M1-P0-03 | Python venv and dependency files | M1-R00 | BE-17 |
| TASK-M1-P0-04 | SQLite database schema and init | M1-R00 | BE-04 (simplified), BE-05 §5.2 |
| TASK-M1-P0-05 | Logging conventions | M1-R00 | BE-14 (simplified), AI-23.5 |
| TASK-M1-P0-06 | Health endpoints and run scripts | M1-R00 | BE-17 |
| TASK-M1-P0-07 | LLM key smoke test | M1-R00, M1-R05 | AI-19, AI-21 |
| TASK-M1-P0-08 | Architecture SVGs and decision record | M1-R00 | CORE-01, CORE-09 |

---

## 2. Architecture decisions (ADR summary)

| # | Decision | Why | Deviation from requirements docs |
|---|---|---|---|
| D1 | Three processes: React frontend (:5174), backend FastAPI (:8001), AI service FastAPI (:8002) | Hard isolation: controller logic and AI logic can only meet through HTTP | — |
| D2 | Frontend calls **only** the backend (`/api/*`, Vite proxy already configured) | One entry point; AI service is internal | — |
| D3 | Backend → AI via `backend/app/ai_client.py` (uses `requests`); AI → backend via `AI/ai/backend_client.py` (reads file content) | Each side has exactly one outbound client, easy to mock | — |
| D4 | **SQLite** (`sqlite3`, stdlib) at `backend/data/harness.db` | The only SQL code in the course is `sqlite3.connect(...)` (Lvl2 PDF *03-agent-cost-monitoring-optimization*); PostgreSQL appears only as a named example in the Chroma note. Nothing to install; a transparent file. Confirmed by the user 2026-12-11 | BE-04 asks PostgreSQL + RLS → later milestone |
| D5 | Identity = `X-User-Id` header; role looked up in SQLite; seeded `system_admin` from `SEED_ADMIN_ID` | No auth library in course scope | BE-05 §5.6 JWT/OAuth → later milestone |
| D6 | **Chroma** `PersistentClient` at `AI/data/chroma`; one collection per user `user_<user_id>` + one `core_kb` | Taught in the course (Chroma note §1.1–1.9: multiple collections, persist/manage/delete, metadata filters); M1 stays identical to the course materials | Overall doc asks single Qdrant collection → deviation accepted for M1 |
| D7 | LLM via **OpenAI-compatible** endpoint: `openai.OpenAI(api_key, base_url)`, `ChatOpenAI`, `OpenAIEmbeddings`, chromadb `OpenAIEmbeddingFunction` | Course teaches the OpenAI stack; Gemini and course gateways expose OpenAI-compatible endpoints | `base_url`/`api_base` params are the one addition beyond the notes, needed to reach a non-OpenAI provider |
| D8 | On re-embedding a replaced document, delete chunks `where={"doc_id": …}` then add the new version | Simplest way to make UC-2 return updated answers | AI-16.3 (keep old versions in index) → later milestone; old **files** are still archived on disk |
| D9 | Tests offline by default with fakes (§3.8); real-LLM tests marked `@pytest.mark.live` | Deterministic CI, no key needed | — |
| D10 | Plain folders, readable JSON records next to files, no hidden/locked/encrypted folders | Requested transparency | BE-05 §5.2 "encrypted at rest" → later milestone |

---

## 3. Shared contracts (normative for Phases 1A–6)

### 3.1 Folder layout

```
Wiki-AI-Power-Server/
├── AI-Harness/
│   ├── .env                      # secrets + settings (git-ignored)
│   ├── .env.example              # placeholders (committed)
│   ├── .venv/                    # Python 3.12 venv (git-ignored)
│   ├── backend/                  # controller + UI logic — package `app`
│   │   ├── requirements.txt
│   │   ├── pytest.ini            # pythonpath = .
│   │   ├── run_backend.py        # uvicorn app.main:app --port $BACKEND_PORT
│   │   ├── data/                 # harness.db (git-ignored)
│   │   ├── app/
│   │   │   ├── main.py  config.py  logging_setup.py  db.py  deps.py
│   │   │   ├── users/      (P1A)   files/   (P1A)   curation/ (P1A)
│   │   │   ├── ai_client.py (P1B/P4)   ai_proxy/ (P1B/P4/P6)
│   │   └── tests/                # test_*.py (backend only)
│   ├── AI/                       # AI logic + AI settings — package `ai`
│   │   ├── requirements.txt
│   │   ├── pytest.ini            # pythonpath = . ; testpaths = tests/test-scripts
│   │   ├── run_ai.py             # uvicorn ai.api.app:app --port $AI_SERVICE_PORT
│   │   ├── scripts/check_llm_key.py
│   │   ├── data/chroma/          # Chroma persistence (git-ignored)
│   │   ├── ai/
│   │   │   ├── config.py  logging_setup.py  backend_client.py (P4)
│   │   │   ├── llm/ (P1B)  parsers/ (P2)  chunking/ (P3)
│   │   │   ├── vectorstore/ (P4)  retrieval/ (P5)  rag/ (P6)
│   │   │   └── api/app.py + routes_*.py
│   │   └── tests/
│   │       ├── test-assets/<phase>/       # mock md/html/pdf/svg (AI-only)
│   │       └── test-scripts/              # test_*.py + conftest.py + samples/ (mock code)
│   ├── integration_tests/        # P6 cross-service tests (pytest.ini: pythonpath = ../backend ../AI)
│   └── frontend/lvl2/            # React UI
└── Knowledge/
    ├── Core-KB/                  # accepted core documents + registry
    │   └── tests-docs/ [test-assets/]
    └── User-Workspace/
        ├── <user_id>/            # created when a user is added (P1A)
        │   ├── profile.json
        │   ├── uploads/<filename>               # current version
        │   ├── archive/v<N>/<filename>          # previous versions after replace
        │   └── curation/<doc_id>/<filename> + review.json   # M1-R03 "2 files"
        └── test-docs/ [test-assets/]
```

> Test-location note: `CLAUDE.md` says tests live alongside source. For Milestone 1 the user explicitly placed AI tests in `AI/tests/test-scripts/`; backend tests follow the previous project convention `backend/tests/`. Both are deliberate.

### 3.2 Environment variables (`AI-Harness/.env`)

| Variable | Example / default | Read by |
|---|---|---|
| `BACKEND_PORT` | `8001` (replaces old `PORT`) | backend |
| `AI_SERVICE_PORT` | `8002` | AI |
| `BACKEND_URL` | `http://localhost:8001` | AI (`backend_client`) |
| `AI_SERVICE_URL` | `http://localhost:8002` | backend (`ai_client`) |
| `KNOWLEDGE_ROOT` | `../Knowledge` (relative to `AI-Harness/`) | backend |
| `SQLITE_PATH` | `backend/data/harness.db` | backend |
| `CHROMA_PATH` | `AI/data/chroma` | AI |
| `LLM_API_KEY` | secret — course key for the **chat** model (`gpt-4o-mini`) | AI (chat client, `ChatOpenAI`) |
| `EMBEDDING_API_KEY` | secret — course key for the **embedding** model (`text-embedding-3-small`). **Required, no fallback:** gateway keys are model-scoped (the chat key gets HTTP 403 on `/embeddings`) | AI (`OpenAIEmbeddings`, `OpenAIEmbeddingFunction`) |
| `LLM_BASE_URL` | `https://aiportalapi.stu-platform.live/jpe` — course LiteLLM gateway (OpenAI-compatible; the SDK appends `/chat/completions`, `/embeddings`). Verified 2026-12-11 | AI |
| `CHAT_MODEL` | `gpt-4o-mini` | AI |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | AI |
| `GEMINI_API_KEY`, `AI_CLASS_API_KEY` | candidate keys (kept for the smoke test) | P0-07 only |
| `LOG_LEVEL` | `INFO` | both |
| `TIKTOKEN_CACHE_DIR` | `AI/data/tiktoken` — tiktoken downloads its BPE files once (online), then tests run fully offline | AI (read by tiktoken itself) |
| `SEED_ADMIN_ID` | `admin` | backend |
| `MAX_UPLOAD_SIZE_MB`, `CORS_ORIGINS`, `VITE_*` | unchanged | backend / Vite |

Relative paths are resolved against `AI-Harness/`. Tests override paths with `monkeypatch.setenv` + `tmp_path`.

### 3.3 Backend HTTP API (`/api`, port 8001)

Every request carries `X-User-Id`. Missing/unknown user → 401; wrong role → 403; another user's document → 404 (do not reveal existence).

| Method & path | Role | Body → Response | Phase |
|---|---|---|---|
| `GET /api/health` | any | → `{"status":"ok","service":"backend"}` | P0 |
| `POST /api/users` | system_admin, workspace_admin | `{user_id, display_name, role}` → 201 profile | P1A |
| `GET /api/users` / `GET /api/users/{user_id}` | admins / self | → profile(s) | P1A |
| `DELETE /api/users/{user_id}` | system_admin, workspace_admin | → 204 | P1A |
| `POST /api/files` | editor+ (not viewer) | multipart `file` → 201 `DocumentOut` | P1A |
| `GET /api/files` | owner | → `[DocumentOut]` (own only) | P1A |
| `GET /api/files/{doc_id}` | owner | → `DocumentOut` | P1A |
| `GET /api/files/{doc_id}/content` | owner, or AI service acting for owner | → raw bytes | P1A |
| `PUT /api/files/{doc_id}` | owner | multipart `file` → `DocumentOut` (version+1) | P1A |
| `DELETE /api/files/{doc_id}` | owner | → 204 | P1A |
| `POST /api/files/{doc_id}/curation` | owner | → 201 `CurationOut` (status `pending`) | P1A |
| `GET /api/curation` | knowledge_curator | → pending `[CurationOut]` (metadata only) | P1A |
| `POST /api/curation/{doc_id}/accept` / `reject` | knowledge_curator (not the uploader) | `{reason}` → `CurationOut` | P1A |
| `POST /api/chat` | any | `{session_id?, message}` → `{session_id, reply}` (proxy) | P1B |
| `POST /api/files/{doc_id}/approve-embedding` | owner | → `{doc_id, version, status:"embedded", chunk_count}` | P4 |
| `POST /api/ask` | any | `{question, strategy:"dense"\|"sparse" = "dense", k?}` → `{answer, sources[{doc_id, version, source, chunk_index, label}]}` | P6 |

`DocumentOut = {doc_id, owner_id, filename, version, size_bytes, status, path, created_at, updated_at}`;
`status ∈ {"uploaded","embedded","failed"}` (replace resets to `"uploaded"`).
`CurationOut = {doc_id, owner_id, filename, version, status:"pending"|"accepted"|"rejected", reviewer_id, reason, core_path}`.

### 3.4 AI service HTTP API (`/ai`, port 8002)

| Method & path | Body → Response | Phase |
|---|---|---|
| `GET /ai/health` | → `{"status":"ok","service":"ai","chat_model":…}` | P0 |
| `POST /ai/chat` | optional header `X-User-Id` (ties a session to its user); `{session_id?, message}` → `{session_id, reply, turns}` | P1B |
| `POST /ai/parse` | `{path}` or `{url}` → `{documents:[{page_content, metadata}]}` | P2 |
| `POST /ai/chunk` | `{text, strategy, params?, metadata?}` → `{chunks:[{page_content, metadata}]}` | P3 |
| `POST /ai/documents/embed` | `{owner_type, owner_id, doc_id, version, filename, source_user_id?}` → `{collection, doc_id, version, chunk_count}`. `source_user_id` = whose `X-User-Id` fetches the file (core docs are fetched as their uploader) | P4 |
| `DELETE /ai/documents/{doc_id}?owner_type=&owner_id=` | → `{deleted}` | P4 |
| `GET /ai/collections` | → `[{name, count}]` | P4 |
| `GET /ai/collections/{name}/items?doc_id=` | → `{ids, documents, metadatas}` | P4 |
| `POST /ai/retrieve` | `{user_id, query, strategy:"dense"\|"sparse", k}` → `{results:[{content, metadata, score}]}` | P5 |
| `POST /ai/rag/query` | `{user_id, question, strategy, k}` → `{answer, sources:[{doc_id, version, source, chunk_index}]}` | P6 |

### 3.5 SQLite schema (`backend/app/db.py`)

```sql
CREATE TABLE IF NOT EXISTS users (
  user_id        TEXT PRIMARY KEY,
  display_name   TEXT NOT NULL,
  role           TEXT NOT NULL CHECK (role IN
                 ('system_admin','knowledge_curator','workspace_admin','editor','viewer')),
  workspace_path TEXT NOT NULL,
  created_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  doc_id      TEXT PRIMARY KEY,
  owner_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  filename    TEXT NOT NULL,
  version     INTEGER NOT NULL DEFAULT 1,
  path        TEXT NOT NULL,
  size_bytes  INTEGER NOT NULL,
  status      TEXT NOT NULL DEFAULT 'uploaded',
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS curation_requests (
  doc_id      TEXT PRIMARY KEY REFERENCES documents(doc_id) ON DELETE CASCADE,
  owner_id    TEXT NOT NULL,
  version     INTEGER NOT NULL,
  status      TEXT NOT NULL DEFAULT 'pending',
  reviewer_id TEXT,
  reason      TEXT,
  core_path   TEXT,
  created_at  TEXT NOT NULL,
  reviewed_at TEXT
);
```

`doc_id` = `uuid.uuid4().hex[:12]`. Timestamps = `datetime.now(timezone.utc).isoformat()`.

### 3.6 Logging convention

Both packages expose `setup_logging(level)` with format
`%(asctime)s | %(levelname)-5s | %(name)s | %(message)s`.
Action logs are one line: `event=<area.action> key=value …` — e.g.

```
2026-12-11 10:00:01 | INFO  | backend.files | event=file.uploaded user=alice doc_id=3f9a1c2b7d0e filename=policy.md version=1 path=Knowledge/User-Workspace/alice/uploads/policy.md
2026-12-11 10:00:05 | INFO  | ai.vectorstore | event=embedding.added collection=user_alice doc_id=3f9a1c2b7d0e version=1 chunks=4
```

Logger names: `backend.users`, `backend.files`, `backend.curation`, `backend.ai_client`, `ai.chat`, `ai.parsers`, `ai.chunking`, `ai.vectorstore`, `ai.retrieval`, `ai.rag`, `ai.backend_client`. Tests assert on these lines with `caplog`. `setup_logging` does **not** use `basicConfig(force=True)` (see P0-05), so `caplog` keeps working even when a test calls `create_app()`. The "caplog gotcha" notes in the P1A/P2/P3/P6 plans describe the earlier draft; their fixture-based workaround is still valid, just no longer required.

### 3.7 AI data shapes

- Parsers and chunkers exchange **`langchain_core.documents.Document`** (`page_content`, `metadata`).
- Chroma collection names: `user_<user_id>` and `core_kb`. User ids match `^[a-z0-9][a-z0-9_-]{1,38}[a-z0-9]$` (3–40 chars, must start **and end** with a letter or digit, because Chroma rejects names like `user_bob_`); `test-docs` is reserved. Validated in P1A.
- Chunk id: `f"{doc_id}:v{version}:{chunk_index}"`.
- **Chunk metadata** (Chroma accepts only `str | int | float | bool`, never `None` or lists — use `""` / `0` / JSON strings):

| Key | Type | Set by | Example |
|---|---|---|---|
| `source` | str | P2 | `policy.md` |
| `file_type` | str | P2 | `md` \| `svg` \| `pdf` \| `html` \| `web` |
| `page` | int | P2 (pdf) | `0` |
| `content_type` | str | P3 | `text` \| `image` \| `table` \| `code` |
| `strategy` | str | P3 | `recursive_paragraph` \| `recursive_section` \| `text_image` \| `table_text` \| `token` \| `code_language` \| `code_mixed` \| `semantic` |
| `chunk_index` | int | P3 | `0` |
| `section` | str | P3 | `## Warranty` or `""` |
| `language` | str | P3 | LangChain `Language` value: `python`, `js`, or `""` |
| `title` | str | P2 | page / document title or `""` |
| `image_refs`, `inline_svgs` | str (JSON list) | P2 (md) | `'[{"alt":"dome","src":"dome.svg"}]'` |
| `image_count`, `inline_svg_count` | int | P2 (md) | `2` |
| `desc`, `text_labels` | str, str (JSON list) | P2 (svg) | |
| `url`, `domain`, `fetch_date` | str | P2 (web) | `https://…`, `example.org`, ISO date |
| `image_src`, `image_alt` | str | P3 (image chunks) | `dome.svg`, `Observatory dome` |
| `table_format`, `table_columns`, `table_rows` | str, str (JSON list), int | P3 (table chunks) | `markdown`, `'["Tool","Qty"]'`, `4` |
| `token_count` | int | P3 (token chunks) | `118` |

`page` is set on every document (`0` for non-PDF). `source` is the file name, or the full URL for web pages. `chunk_index` restarts at `0` for each document and runs across all of its pages.
| `doc_id`, `version` | str, int | P4 | `3f9a1c2b7d0e`, `2` |
| `owner_type`, `owner_id` | str, str | P4 | `user`, `alice` (core: `core`, `""`) |

### 3.8 Test fakes (owned by P1B, file `AI/ai/llm/fakes.py`)

| Fake | Interface | Behaviour |
|---|---|---|
| `FakeOpenAIClient` | `client.chat.completions.create(model, messages)` → object with `.choices[0].message.content` | Returns scripted replies in order; records every `messages` list it received (to prove history is resent) |
| `FakeEmbeddings` | LangChain `Embeddings` (`embed_documents`, `embed_query`) | Deterministic bag-of-words hashing into 64 dims, L2-normalised: texts sharing words are close |
| `FakeEmbeddingFunction` | chromadb `EmbeddingFunction` (`__call__(input) -> list[list[float]]`) | Same vectors as `FakeEmbeddings` |
| `FakeChatModel` | LangChain chat model usable in LCEL (`prompt \| llm \| StrOutputParser()`) | wraps `FakeListChatModel(responses=[…])` |
| `make_echo_chat_model()` | LCEL runnable | replies `"ECHO:\n"` + every message content it received; P6 uses it to prove v1 vs v2 context offline |

Word hashing in the fakes uses `hashlib.md5` (not Python's salted `hash()`), so vectors are identical across runs.
Factories in `AI/ai/llm/client.py` (exact signatures: [Phase 1B](phase-1b-ai-connection-chat.md)): `get_openai_client`, `get_embedding_client`, `get_chat_model`, `get_embeddings`, `get_chroma_embedding_function`, each `(override=None, settings=None)`. Chat factories use `LLM_API_KEY`, embedding factories `EMBEDDING_API_KEY`, with no fallback.

### 3.9 Cross-phase decisions (resolving the phase plans' open questions)

| # | Question | Decision |
|---|---|---|
| X1 | Who embeds a curator-accepted document into `core_kb`? | The backend accept route calls `ai_client.embed_document(owner_type="core", owner_id="", …, source_user_id=<uploader>)`. Task added in [Phase 6](phase-6-integration-use-cases.md). |
| X2 | Default retrieval strategy for `/api/ask` | `dense` (course default `search_type="similarity"`). |
| X3 | Default chunking strategy when embedding | `recursive_section` for every file type (P4); no model calls, keeps facts with their heading. |
| X4 | Which paths `POST /ai/parse` may read | Only under `Knowledge/` and `AI/tests/test-assets/`; anything else → 403. |
| X5 | Web fetch call | `requests.request("GET", …)` as taught (course note §3.4); tests mock `requests.request`. |
| X6 | HTML boilerplate (nav/footer) | Kept in M1; no boilerplate-stripping tool is taught. |
| X7 | `TokenTextSplitter` encoding | Course default (`gpt2`); `encoding_name=` only as the optional argument of `chunk_by_tokens` (TASK-M1-P3-13). History trimming in P1B uses `tiktoken.encoding_for_model` as taught. |
| X8 | Asking after Replace but before Approve | Still answers from v1. Intended: the approval is the gate (P6 asserts it). |
| X9 | Curator review | Curator sees metadata only (AI-23.7); one curator decides; the uploader cannot accept their own document. Second approver (BE-05 §5.5) → later milestone. |
| X10 | Accepting the same filename again | Overwrites the `Core-KB` copy and updates `registry.json` version; no version history in M1. |
| X11 | AI service identity toward the backend | `X-User-Id` of the owner (localhost-only trust). Service-to-service auth → later milestone. |
| X12 | Frontend tests | No vitest in M1; every frontend task is verified with `npm run build` plus exact manual steps. |
| X13 | Phase 5 reading vectors | Plain chromadb calls (`get_collection`, `query`, `get`) through its own dependencies; `UserDocumentStore` is P4's write/inspect API. |
| X14 | Backend `ai_client.retrieve` | Not added; P6 uses `/api/ask` → `/ai/rag/query` only. |

---

## 4. Tasks

### TASK-M1-P0-01 — Folder scaffold and gitignore

- **Objective:** create the folders of §3.1 and ignore runtime data.
- **Files:**
  - create `backend/app/__init__.py`, `backend/tests/__init__.py`, `AI/ai/__init__.py`, `AI/tests/test-scripts/conftest.py` (empty for now), `AI/scripts/`, `integration_tests/`
  - modify `AI-Harness/.gitignore`
- **Changes:**

```gitignore
# Milestone 1 runtime data
backend/data/
AI/data/
.venv/
```

  `Knowledge/` sits outside `AI-Harness/`, so the rule for user workspaces created by manual runs goes in the **repo-root** `.gitignore` (test docs stay tracked):

```gitignore
Knowledge/User-Workspace/*
!Knowledge/User-Workspace/test-docs/
# Files written into Core-KB by manual curation runs (test docs stay tracked)
Knowledge/Core-KB/*
!Knowledge/Core-KB/tests-docs/
```

- **Tests:** `git check-ignore -v AI-Harness/backend/data/harness.db AI-Harness/AI/data/chroma/x Knowledge/User-Workspace/alice/profile.json` prints a rule for each; `git check-ignore Knowledge/User-Workspace/test-docs/README.md` prints nothing.
- **Dependencies:** none · **Parallel:** no (root)
- **Commit:** `chore(config): scaffold backend, AI and knowledge dirs [TASK-M1-P0-01]`

### TASK-M1-P0-02 — Environment variables and config loaders

- **Objective:** one config object per service, read from `AI-Harness/.env`.
- **Files:** modify `.env.example`, `.env` (local only); create `backend/app/config.py`, `AI/ai/config.py`; tests `backend/tests/test_config.py`, `AI/tests/test-scripts/test_config.py`.
- **Changes:** add the §3.2 variables to `.env.example` with placeholders; `.env` already holds `LLM_API_KEY`, `EMBEDDING_API_KEY`, `CHAT_MODEL`, `EMBEDDING_MODEL` (set during planning); `LLM_BASE_URL` is pending. Remove the obsolete `GEMINI_*`, `OPENAI_*_MODEL`, `AI_CLASS_API_KEY` lines once P0-07 passes.

```python
# AI/ai/config.py
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

HARNESS_ROOT = Path(__file__).resolve().parents[2]          # AI-Harness/
load_dotenv(HARNESS_ROOT / ".env")

def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (HARNESS_ROOT / p).resolve()

@dataclass(frozen=True)
class AISettings:
    llm_api_key: str
    embedding_api_key: str
    llm_base_url: str
    chat_model: str
    embedding_model: str
    chroma_path: Path
    backend_url: str
    port: int
    log_level: str

def get_settings() -> AISettings:
    return AISettings(
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        embedding_api_key=os.getenv("EMBEDDING_API_KEY", ""),   # no fallback: keys are model-scoped
        llm_base_url=os.getenv("LLM_BASE_URL", ""),
        chat_model=os.getenv("CHAT_MODEL", "gpt-4o-mini"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        chroma_path=_path("CHROMA_PATH", "AI/data/chroma"),
        backend_url=os.getenv("BACKEND_URL", "http://localhost:8001"),
        port=int(os.getenv("AI_SERVICE_PORT", "8002")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
```

```python
# backend/app/config.py — same pattern
@dataclass(frozen=True)
class BackendSettings:
    knowledge_root: Path      # KNOWLEDGE_ROOT, default ../Knowledge
    sqlite_path: Path         # SQLITE_PATH,   default backend/data/harness.db
    ai_service_url: str       # AI_SERVICE_URL
    port: int                 # BACKEND_PORT
    seed_admin_id: str        # SEED_ADMIN_ID
    max_upload_mb: int
    cors_origins: list[str]
    log_level: str
```

  `get_settings()` is called per request/app start (not cached at import) so tests can `monkeypatch.setenv`.
- **Tests:**

```python
def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", "AI/data/chroma")
    s = get_settings()
    assert s.chroma_path.parts[-3:] == ("AI", "data", "chroma")

def test_absolute_path_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path))
    assert get_settings().chroma_path == tmp_path
```

  Run: `cd AI-Harness/AI && ../.venv/Scripts/python -m pytest tests/test-scripts/test_config.py -v` → `2 passed`.
- **Dependencies:** P0-01 · **Parallel:** no
- **Commit:** `chore(config): add env vars and config loaders [TASK-M1-P0-02]`

### TASK-M1-P0-03 — Python venv and dependency files

- **Objective:** reproducible Python 3.12 environment for both services.
- **Files:** create `backend/requirements.txt`, `AI/requirements.txt`, `backend/pytest.ini`, `AI/pytest.ini`, `integration_tests/pytest.ini`.

```text
# backend/requirements.txt  (no AI libraries — enforces isolation)
fastapi>=0.115
uvicorn>=0.30
python-multipart>=0.0.9
python-dotenv>=1.0
requests>=2.32
pytest>=8
httpx>=0.27          # FastAPI TestClient
```

```text
# AI/requirements.txt  (course libraries only)
openai>=1.40
langchain>=0.3
langchain-core>=0.3
langchain-openai>=0.2
langchain-community>=0.3      # PyPDFLoader, UnstructuredHTMLLoader, BM25Retriever
langchain-text-splitters>=0.3
langchain-experimental>=0.3   # SemanticChunker
chromadb>=1.0,<2              # cosine `configuration=` from the course note needs 1.x
tiktoken>=0.7
pypdf>=4.0
unstructured>=0.15            # backend of UnstructuredHTMLLoader
rank_bm25>=0.2.2              # backend of BM25Retriever
requests>=2.32
numpy>=1.26
python-dotenv>=1.0
fastapi>=0.115
uvicorn>=0.30
pytest>=8
httpx>=0.27
```

```ini
# AI/pytest.ini
[pytest]
pythonpath = .
testpaths = tests/test-scripts
markers =
    live: calls the real LLM provider (needs LLM_API_KEY); run with -m live
addopts = -m "not live"
filterwarnings =
    ignore:.*langchain.experimental.*:DeprecationWarning
```

  Setup (PowerShell, from `AI-Harness/`):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt -r AI\requirements.txt
```

- **Tests:** `.\.venv\Scripts\python -c "import chromadb, langchain_text_splitters, langchain_experimental, langchain_community, tiktoken, pypdf, fastapi; print('deps ok')"` → `deps ok`. Plus a guard test that the backend stays AI-free:

```python
# backend/tests/test_isolation.py
import pathlib, re
def test_backend_never_imports_ai_packages():
    banned = re.compile(r"^\s*(from|import)\s+(ai|openai|langchain\w*|chromadb)\b", re.M)
    for f in pathlib.Path("app").rglob("*.py"):
        assert not banned.search(f.read_text(encoding="utf-8")), f
```

- **Dependencies:** P0-01 · **Parallel:** no
- **Commit:** `chore(deps): add requirements and pytest config [TASK-M1-P0-03]`

### TASK-M1-P0-04 — SQLite database schema and init

- **Objective:** create the §3.5 tables and seed the admin user.
- **Files:** create `backend/app/db.py`, `backend/tests/test_db.py`.

```python
# backend/app/db.py
import logging, sqlite3
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("backend.db")
SCHEMA = """ …§3.5… """

def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(conn: sqlite3.Connection, seed_admin_id: str, knowledge_root: Path) -> None:
    conn.executescript(SCHEMA)
    ws = knowledge_root / "User-Workspace" / seed_admin_id
    conn.execute(
        "INSERT OR IGNORE INTO users VALUES (?,?,?,?,?)",
        (seed_admin_id, "Seed Admin", "system_admin", str(ws),
         datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    log.info("event=db.initialized path=%s seed_admin=%s", conn.execute("PRAGMA database_list").fetchone()[2], seed_admin_id)

if __name__ == "__main__":      # python -m app.db
    from app.config import get_settings
    s = get_settings()
    init_db(connect(s.sqlite_path), s.seed_admin_id, s.knowledge_root)
```

- **Tests:**

```python
def test_init_creates_tables_and_seed_admin(tmp_path, caplog):
    caplog.set_level("INFO")
    conn = connect(tmp_path / "h.db")
    init_db(conn, "admin", tmp_path / "Knowledge")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "documents", "curation_requests"} <= names
    assert conn.execute("SELECT role FROM users WHERE user_id='admin'").fetchone()[0] == "system_admin"
    assert "event=db.initialized" in caplog.text

def test_init_is_idempotent(tmp_path):
    conn = connect(tmp_path / "h.db")
    init_db(conn, "admin", tmp_path); init_db(conn, "admin", tmp_path)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
```

  Run: `cd AI-Harness/backend && ..\.venv\Scripts\python -m pytest tests/test_db.py -v` → `2 passed`. Manual: `python -m app.db` then open `backend/data/harness.db` in any SQLite viewer.
- **Dependencies:** P0-02, P0-03 · **Parallel:** with P0-05, P0-07, P0-08
- **Commit:** `feat(db): add sqlite schema and seed admin [TASK-M1-P0-04]`

### TASK-M1-P0-05 — Logging conventions

- **Objective:** identical log format in both services (§3.6).
- **Files:** create `backend/app/logging_setup.py`, `AI/ai/logging_setup.py` (same 10 lines; duplicated on purpose to keep the packages independent); tests in each package.

```python
import logging
FORMAT = "%(asctime)s | %(levelname)-5s | %(name)s | %(message)s"

def setup_logging(level: str = "INFO") -> None:
    # No force=True: under pytest it would remove the caplog handler and break log assertions.
    # basicConfig is a no-op when the root logger already has handlers, so only set the level then.
    logging.basicConfig(level=level.upper(), format=FORMAT)
    logging.getLogger().setLevel(level.upper())
```

- **Tests:**

```python
import logging, re
from app.logging_setup import FORMAT, setup_logging

def test_format_line():
    rec = logging.LogRecord("backend.test", logging.INFO, __file__, 1, "event=test.ping", None, None)
    assert re.search(r"\| INFO  \| backend.test \| event=test.ping$", logging.Formatter(FORMAT).format(rec))

def test_setup_keeps_caplog_working(caplog):
    caplog.set_level("INFO")
    setup_logging("INFO")
    logging.getLogger("backend.test").info("event=test.ping")
    assert "event=test.ping" in caplog.text          # would fail with basicConfig(force=True)
```
- **Dependencies:** P0-03 · **Parallel:** with P0-04, P0-07, P0-08
- **Commit:** `feat(logging): add shared event log format [TASK-M1-P0-05]`

### TASK-M1-P0-06 — Health endpoints and run scripts

- **Objective:** both services boot and answer `/health`.
- **Files:** create `backend/app/main.py`, `backend/run_backend.py`, `AI/ai/api/__init__.py`, `AI/ai/api/app.py`, `AI/run_ai.py`; tests `backend/tests/test_health.py`, `AI/tests/test-scripts/test_health.py`.

```python
# backend/app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.db import connect, init_db
from app.logging_setup import setup_logging

def create_app() -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    app = FastAPI(title="AI Harness Backend")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_methods=["*"], allow_headers=["*"])
    app.state.db = connect(s.sqlite_path)
    init_db(app.state.db, s.seed_admin_id, s.knowledge_root)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "backend"}
    # P1A/P1B/P4/P6 include their routers here
    return app

app = create_app()
```

```python
# AI/ai/api/app.py
from fastapi import FastAPI
from ai.config import get_settings
from ai.logging_setup import setup_logging

def create_app() -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    app = FastAPI(title="AI Harness AI Service")

    @app.get("/ai/health")
    def health():
        return {"status": "ok", "service": "ai", "chat_model": s.chat_model}
    return app

app = create_app()
```

```python
# AI/run_ai.py   (backend/run_backend.py is the same with app.main:app / BACKEND_PORT)
import uvicorn
from ai.config import get_settings
if __name__ == "__main__":
    uvicorn.run("ai.api.app:app", host="127.0.0.1", port=get_settings().port, reload=True)
```

- **Tests:**

```python
def test_backend_health(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "K"))
    from app.main import create_app
    from fastapi.testclient import TestClient
    r = TestClient(create_app()).get("/api/health")
    assert r.json() == {"status": "ok", "service": "backend"}
```

  Manual run (two terminals): `cd AI-Harness/backend; ..\.venv\Scripts\python run_backend.py` and `cd AI-Harness/AI; ..\.venv\Scripts\python run_ai.py`; then `curl http://localhost:8001/api/health` and `curl http://localhost:8002/ai/health`.
  Expected log:
```
… | INFO  | backend.db | event=db.initialized path=…\backend\data\harness.db seed_admin=admin
INFO:     Uvicorn running on http://127.0.0.1:8001
```
- **Dependencies:** P0-04, P0-05 · **Parallel:** no
- **Commit:** `feat(api): add health apps and run scripts [TASK-M1-P0-06]`

### TASK-M1-P0-07 — LLM key smoke test

- **Objective:** prove the chat key and the embedding key both work against `LLM_BASE_URL`.
- **Status found during planning (2026-12-11):**
  - Older candidates (`GEMINI_API_KEY`, `AI_CLASS_API_KEY` = a UUID key ID) were rejected by all Gemini endpoints → superseded.
  - Two course keys are stored in `.env`: `LLM_API_KEY` (chat, `gpt-4o-mini`) and `EMBEDDING_API_KEY` (`text-embedding-3-small`). They are LiteLLM virtual keys for the course gateway `LLM_BASE_URL=https://aiportalapi.stu-platform.live/jpe` (401 at api.openai.com).
  - **Verified on the gateway:** chat → HTTP 200 (`GPT-4o-mini` and `gpt-4o-mini` both accepted, response `model=gpt-4o-mini`); a 2-turn conversation recalled a turn-1 fact; embeddings → HTTP 200, 1536 dims. The chat key on `/embeddings` → **403**, so each key is scoped to its model. A key prefixed `ssk-` → 401 ("expected to start with 'sk-'").
  - Live tests are unblocked.
- **Files:** create `AI/scripts/check_llm_key.py`.

```python
"""Check the chat key and the embedding key against LLM_BASE_URL. Never prints a key."""
import sys
import openai
from openai import OpenAI
from ai.config import get_settings

s = get_settings()
base_url = s.llm_base_url or None
ok = True

try:
    chat = OpenAI(api_key=s.llm_api_key, base_url=base_url)
    r = chat.chat.completions.create(
        model=s.chat_model, messages=[{"role": "user", "content": "Reply with OK"}], max_tokens=5)
    print(f"chat:      OK  model={s.chat_model} reply={r.choices[0].message.content!r}")
except openai.APIError as e:
    ok = False
    print(f"chat:      FAILED {type(e).__name__}")

try:
    emb = OpenAI(api_key=s.embedding_api_key, base_url=base_url)
    v = emb.embeddings.create(model=s.embedding_model, input=["hello"]).data[0].embedding
    print(f"embedding: OK  model={s.embedding_model} dims={len(v)}")
except openai.APIError as e:
    ok = False
    print(f"embedding: FAILED {type(e).__name__}")

sys.exit(0 if ok else 1)
```

- **Tests:** manual — `cd AI-Harness/AI; ..\.venv\Scripts\python -m scripts.check_llm_key`. Expected (matches the planning-time check):
```
chat:      OK  model=gpt-4o-mini reply='OK'
embedding: OK  model=text-embedding-3-small dims=1536
```
- **Dependencies:** P0-03 · **Parallel:** with P0-04, P0-05, P0-08
- **Commit:** `chore(ai): add LLM key smoke-test script [TASK-M1-P0-07]`

### TASK-M1-P0-08 — Architecture SVGs and decision record

- **Objective:** commit the diagrams and §2 decisions.
- **Files:** `docs/planning/AI_lvl2/milestone_1/assets/m1-architecture.svg`, `m1-api-calls.svg`, `m1-roadmap.svg` (already drafted with this plan), this file.
- **Tests:** open each SVG in a browser; it renders without errors. `python -c "import xml.etree.ElementTree as E,glob;[E.parse(f) for f in glob.glob('docs/planning/AI_lvl2/milestone_1/assets/*.svg')];print('svg ok')"` → `svg ok`.
- **Dependencies:** none · **Parallel:** yes
- **Commit:** `docs(architecture): add milestone-1 diagrams [TASK-M1-P0-08]`

---

## 5. Phase 0 done when

- `pytest` passes in `backend/` and `AI/` (config, db, logging, health, isolation tests).
- Both services answer `/health` when started with the run scripts.
- `check_llm_key` prints `OK` for both chat and embedding (or the missing `LLM_BASE_URL` is recorded and live tests stay skipped).
- `git status` shows no `.env`, `backend/data/`, `AI/data/` or user workspace folders.
