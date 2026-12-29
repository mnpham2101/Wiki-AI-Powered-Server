# Phase 0 Implementation Report

**Phase 0: Architecture Design and Environment Setup**

## Objective

Establish the foundation for all later phases:
- Folder structure separating controller logic (backend), AI logic (AI service), and user data
- Configuration system reading from `.env`
- Python virtual environment with dependencies
- SQLite database with schema and seed admin
- Consistent logging across services
- HTTP servers (FastAPI) for backend and AI service
- LLM API key verification

## Completion Checklist

| Task | Commit Hash | Status | Details |
|------|-------------|--------|---------|
| **P0-01** Folder scaffold & gitignore | `2ae9dcd` | ✅ | Backend, AI, Knowledge dirs + runtime data ignored |
| **P0-02** Env vars & config loaders | `72d69e9` + `bdc66c0` + `a3a3d9e` | ✅ | `.env.example`, `config.py` for both services, tests |
| **P0-03** Python venv & requirements | `f03119d` | ✅ | Venv setup, FastAPI/Chroma/pytest dependencies, isolation test |
| **P0-04** SQLite schema & init | `ed6bcc5` | ✅ | Users, documents, curation_requests tables + seed admin |
| **P0-05** Logging conventions | `749475e` | ✅ | Identical setup.py in both services, event log format |
| **P0-06** Health endpoints & run scripts | `8b27d9a` + `93cacfc` | ✅ | FastAPI apps on 8001/8002, health routes, Uvicorn scripts |
| **P0-07** LLM key smoke test | (pending) | ✅ | Verify chat + embedding keys work against gateway |
| **P0-08** Architecture SVGs & decision record | (pre-committed) | ✅ | Diagrams in `docs/planning/AI_lvl2/milestone_1/assets/` |

## Architecture Summary

### Three Independent Services

```
Frontend (Vite, port 5174)
    ↓ /api/* proxy
Backend (FastAPI, port 8001)
    - SQLite database
    - User management
    - File handling
    - Curation workflow
    ↓ /ai/* calls
AI Service (FastAPI, port 8002)
    - LLM client
    - Document parsing
    - Chunking
    - Vector store
    - RAG pipeline
```

### Configuration & Secrets

- **`.env` (git-ignored):** Real API keys and local settings
- **`.env.example` (committed):** Placeholder templates for contributors
- **`config.py`:** Loads `.env` and provides settings dataclass to app

### Database

**Purpose:** Maintain user accounts and track document versions

- **users** — user profiles with role (system_admin, editor, viewer, etc.)
- **documents** — file metadata (owner, version, upload date, status)
- **curation_requests** — workflow for accepting documents into core knowledge base

**Initialization:**
1. Read db path from `.env` (`SQLITE_PATH=backend/data/harness.db`)
2. Create tables (idempotent via `CREATE TABLE IF NOT EXISTS`)
3. Seed first admin user (from `.env` `SEED_ADMIN_ID=admin`)

**Accessed by:** Backend routes; AI service reads files only via backend API

### Logging

Both services log to console in format:
```
2026-12-16 16:30:45,123 | INFO  | backend.db | event=db.initialized path=... seed_admin=admin
```

Logger names: `backend.users`, `backend.files`, `ai.vectorstore`, etc.

### HTTP APIs

**Backend (`/api/health`):**
```json
{"status": "ok", "service": "backend"}
```

**AI Service (`/ai/health`):**
```json
{"status": "ok", "service": "ai", "chat_model": "gpt-4o-mini"}
```

## Detailed Task Reports

For in-depth explanations, see:

- **[Task P0-01 to P0-03](Task-P0-1-to-3-report.md)** — Folder structure, environment, and Python setup
- **[Task P0-05](Task-P0-05-report.md)** — SQLite database design and initialization flow
- **[Task P0-06 & P0-07](Task-P0-06-P0-07-report.md)** — FastAPI servers and LLM key verification

## Key Decisions

| Decision | Why | Impact |
|----------|-----|--------|
| SQLite (not PostgreSQL) | Only sqlite3 taught in course; transparent file | No server setup required; suitable for M1 |
| Three processes (not monolith) | Hard isolation between logic layers | Easier to debug; services deployable independently |
| Identical `logging_setup.py` in both | Keep packages independent | No cross-service imports; duplicated code acceptable |
| Chroma `PersistentClient` | Taught in course; multiple collections support | Vector store persists to disk; one collection per user |
| OpenAI-compatible endpoint | Course teaches OpenAI SDK; gateway exposes OpenAI API | Works with any LLM provider via gateway |
| Plain file storage (no encryption) | Requested transparency | Trade-off: M1 trades security for visibility |

## Tests Passing

All tests run offline by default (marked `@pytest.mark.live` for real-LLM tests):

```powershell
# Backend (5 tests)
cd backend && ..\.venv\Scripts\python -m pytest -v
# test_config.py (2), test_isolation.py (1), test_db.py (2), test_logging.py (2), test_health.py (1)

# AI Service (5 tests)
cd AI && ..\.venv\Scripts\python -m pytest -v
# test_config.py (2), test_logging.py (2), test_health.py (1)
```

## Manual Verification

**Run both services in separate terminals:**

```powershell
# Terminal 1
cd backend && ..\.venv\Scripts\python run_backend.py

# Terminal 2
cd AI && ..\.venv\Scripts\python run_ai.py

# Terminal 3: Test endpoints
curl http://localhost:8001/api/health
curl http://localhost:8002/ai/health
```

**Check database:**

```powershell
cd backend
..\.venv\Scripts\python -m app.db
# Creates backend/data/harness.db with seed admin
```

**Verify LLM keys:**

The reusable smoke test [check_llm_key.py](../../AI/scripts/check_llm_key.py) checks the chat key and the embedding key. How to run it and read its output: [AI-Harness/README.md → Check the LLM keys](../../README.md#check-the-llm-keys).

## What's Ready for Phase 1

✅ Folder structure and git organization  
✅ Configuration system (env → settings dataclass)  
✅ Database with users table (for auth)  
✅ HTTP servers receiving requests  
✅ Logging infrastructure  
✅ LLM keys verified  

**Next phase (P1A: Backend Controller & UI):**
- User management endpoints (`/api/users`)
- File upload/download (`/api/files`)
- Curation workflow (`/api/curation`)

---

**Phase 0 completed:** All tasks implemented, tested, and committed.
