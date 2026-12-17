# AI Harness

A local AI-powered workspace harness for uploading documents, managing curation workflows, and answering questions grounded in a knowledge base. The system prevents hallucinations through multi-user support and versioned document management.

---

## Deployment Overview

The AI Harness runs as three separate services, each started in its own terminal:

| Service | Technology | Default URL | Port env var |
|---|---|---|---|
| **Backend server** | Python 3.12 + FastAPI + Uvicorn | `http://127.0.0.1:8001` | `BACKEND_PORT` (`.env`, default `8001`) |
| **AI service** | Python 3.12 + FastAPI + Uvicorn | `http://127.0.0.1:8002` | `AI_SERVICE_PORT` (`.env`, default `8002`) |
| **Frontend server** | React + Vite (dev) | `http://localhost:5174` | `VITE_DEV_PORT` (`.env`, default `5174`) |

All ports are configured in `AI-Harness/.env` — change them there if the defaults conflict with other services on your machine. The frontend proxies `/api/*` requests to the backend; the backend proxies `/ai/*` requests to the AI service.

---

## Environment Setup

All configuration lives in a **single `.env` file** at `AI-Harness/.env`. It is gitignored — copy the template and fill in your keys:

```bash
# From the AI-Harness/ directory
cp .env.example .env
```

Then edit `AI-Harness/.env`:

```env
# --- Server Ports ---
BACKEND_PORT=8001                      # backend listen port
AI_SERVICE_PORT=8002                   # AI service listen port
VITE_DEV_PORT=5174                     # frontend dev server port
VITE_API_BASE_URL=http://localhost:8001  # must match BACKEND_PORT

# --- Knowledge Base (Phase 1A: SQLite + local folders) ---
KNOWLEDGE_ROOT=Knowledge               # root folder for workspace and Core-KB
SQLITE_PATH=harness.db                 # SQLite database path
SEED_ADMIN_ID=user_001                 # initial admin user ID (for seeding)

# --- LLM Provider (Phase 1B+: OpenAI-compatible gateway) ---
LLM_API_KEY=sk-...                     # or use LiteLLM course gateway
EMBEDDING_API_KEY=sk-...               # separate key for embeddings (gateway model-scoped)
LLM_BASE_URL=                          # optional: for OpenAI-compatible endpoints
```

Change port numbers only if they conflict with other services. The frontend's `VITE_API_BASE_URL` must match `BACKEND_PORT`.

**Backend and AI service** read `.env` automatically on startup via `python-dotenv` — no need to `source` it.
**Frontend** reads it via `vite.config.ts` using `loadEnv()` — no need to export it.

---

## Running the Application

### Prerequisites

- **Python 3.12** (backend and AI service)
- **Node.js 18+** (frontend)
- A shared Python virtual environment at `AI-Harness/.venv` (created once, reused by all services)

### Setup — One-time

**Windows (PowerShell):**
```powershell
cd AI-Harness
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
pip install -r AI/requirements.txt
npm install --prefix frontend\lvl2
```

**macOS / Linux (Bash):**
```bash
cd AI-Harness
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
pip install -r AI/requirements.txt
npm install --prefix frontend/lvl2
```

The `.venv` directory is git-ignored. On subsequent work sessions, just activate it again without reinstalling.

### Run — Start all three services in separate terminals

**Terminal 1: Backend**
```powershell
# Windows PowerShell
cd AI-Harness\backend
..\.venv\Scripts\python run_backend.py
```
```bash
# macOS / Linux
cd AI-Harness/backend
../.venv/bin/python run_backend.py
```

Backend is ready when you see:
```
INFO     uvicorn.server    | Started server process
INFO     uvicorn.server    | Application startup complete
Uvicorn running on http://127.0.0.1:8001
```

**Terminal 2: AI Service**
```powershell
# Windows PowerShell
cd AI-Harness\AI
..\.venv\Scripts\python run_ai.py
```
```bash
# macOS / Linux
cd AI-Harness/AI
../.venv/bin/python run_ai.py
```

AI service is ready when you see:
```
INFO     uvicorn.server    | Started server process
INFO     uvicorn.server    | Application startup complete
Uvicorn running on http://127.0.0.1:8002
```

**Terminal 3: Frontend**
```powershell
# Windows PowerShell
cd AI-Harness\frontend\lvl2
npm run dev
```
```bash
# macOS / Linux
cd AI-Harness/frontend/lvl2
npm run dev
```

Frontend is ready when you see:
```
VITE ready in ... ms  ➜  Local: http://localhost:5174/
```

Then open **http://localhost:5174** in your browser.

---

## API Overview

**Phase 1A** (currently deployed) provides core document and user management:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Backend health and service status |
| GET | `/api/users` | List all users (admin only) |
| POST | `/api/users` | Add a new user (admin only) |
| DELETE | `/api/users/{user_id}` | Remove a user (admin only) |
| GET | `/api/files` | List files in the user's workspace |
| POST | `/api/files/upload` | Upload a new file |
| GET | `/api/files/{doc_id}` | Get file metadata |
| GET | `/api/files/{doc_id}/content` | Get file content (for AI service) |
| PUT | `/api/files/{doc_id}` | Replace a file version |
| DELETE | `/api/files/{doc_id}` | Delete a file |
| GET | `/api/curation` | List pending Core-KB reviews |
| POST | `/api/curation/{doc_id}/request` | Request a document for Core-KB review |
| POST | `/api/curation/{doc_id}/accept` | Accept into Core-KB (curator only) |
| POST | `/api/curation/{doc_id}/reject` | Reject from Core-KB (curator only) |
| POST | `/api/chat` | Chat with the AI (backend proxy) |

**Phase 1B+** adds embedding and retrieval endpoints when the AI service is fully integrated.

See [Backend API Reference](backend/README.md) for full documentation.

---

## Core Behaviours (Phase 1A)

- **User management:** Admin can add/remove users with roles (System Admin, Editor, Knowledge Curator).
- **File versioning:** Upload a file; replace it (version increments, old version archived); each version is immutable.
- **Curation workflow:** Editor uploads a document, requests review, specifies a Core-KB version. Curator accepts (promotes to `Knowledge/Core-KB/`) or rejects.
- **Multi-user isolation:** Each user has their own `User-Workspace/` folder with `uploads/`, `archive/`, and `curation/` subfolders.
- **Event logging:** Every action is logged with `event=<area.action>` and actor/resource metadata.

---

## Project Structure

```text
AI-Harness/
├── .venv/                # Shared Python venv (git-ignored, created by setup)
├── .env                  # Local config — gitignored (copy from .env.example)
├── .env.example          # Committed template
├── backend/              # FastAPI backend service
│   ├── app/
│   │   ├── main.py       # App factory, router includes
│   │   ├── config.py     # Settings from .env
│   │   ├── db.py         # SQLite init and seed
│   │   ├── logging_setup.py  # Event logging
│   │   ├── errors.py     # Exception mappers
│   │   ├── deps.py       # Dependency injectors (auth, DB, settings)
│   │   ├── routers/      # API routes (users, files, curation, health, chat)
│   │   └── services/     # Business logic (users, files, curation)
│   ├── tests/            # Pytest suite + fixtures
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── run_backend.py    # Uvicorn entry point
│   └── README.md         # Backend API reference
├── AI/                   # FastAPI AI service
│   ├── ai_service/
│   │   ├── api/
│   │   │   └── app.py    # App factory, routes
│   │   ├── config.py     # AISettings from .env (LLM keys, models)
│   │   ├── llm/          # LLM client, chat, embeddings (Phase 1B+)
│   │   └── logging_setup.py
│   ├── tests/            # Pytest suite
│   ├── requirements.txt
│   ├── pytest.ini
│   └── run_ai.py         # Uvicorn entry point
├── frontend/
│   └── lvl2/             # React 18 + Vite SPA
│       ├── src/
│       │   ├── api/      # HTTP client (files, users, curation, chat)
│       │   ├── components/
│       │   ├── context/  # Auth context, app state
│       │   ├── mocks/    # Mock data for local testing
│       │   ├── pages/
│       │   ├── views/
│       │   └── App.tsx
│       ├── vite.config.ts
│       ├── package.json
│       └── tsconfig.json
├── Knowledge/            # Runtime folder: uploaded docs, Core-KB (created by backend)
│   ├── User-Workspace/   # Per-user: uploads/, archive/, curation/
│   └── Core-KB/          # Promoted documents + registry.json
├── docs/                 # Planning docs, guides, test specs
└── README.md             # This file
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite + TypeScript + CSS Modules |
| Backend | Python 3.12 + FastAPI + Uvicorn + SQLite |
| AI Service | Python 3.12 + FastAPI + Uvicorn |
| LLM Integration | OpenAI API or LiteLLM-compatible gateway (Phase 1B+) |
| Document formats | Markdown, TXT (Phase 1A); PDF, DOCX in later phases |
