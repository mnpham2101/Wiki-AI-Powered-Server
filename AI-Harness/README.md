# AI Harness

A local AI-assisted RAG workspace for uploading, reviewing, and querying technical documents. Teams can upload requirement and design documents into isolated workspaces and ask grounded questions such as traceability, verification, or requirement consistency.

---

## Deployment Overview

The AI Harness runs as two separate services that must both be started:

| Service | Technology | Default URL |
|---|---|---|
| **Backend server** | Python 3 + FastAPI + Uvicorn | `http://127.0.0.1:<PORT>` — set by `PORT` in `.env` (default `8001`) |
| **Frontend server** | React + Vite (dev) | `http://localhost:<VITE_DEV_PORT>` — set by `VITE_DEV_PORT` in `.env` (default `5174`) |

Both ports are configured in `AI-Harness/.env` — change them there if the defaults conflict with other services on your machine. The frontend proxies all `/api/*` requests to the backend URL set by `VITE_API_BASE_URL`. In production a reverse proxy (e.g. nginx) can serve both under a single port.

---

## LLM Providers

The AI Harness sends queries to a **cloud-hosted LLM**. It supports two providers — configure one or both:

| Provider | Key prefix | Models used |
|---|---|---|
| **Google Gemini** | `AQ.…` or `AIza…` | `gemini-3.8-flash`, `text-embedding-004` |
| **OpenAI** | `sk-…` | `gpt-4o-mini`, `text-embedding-3-small` |

**Requirements:**
- A valid API key from Google AI Studio or OpenAI
- An active internet connection (all LLM calls go to the provider's cloud)
- The key stored in `AI-Harness/.env` (never committed to git)

If neither key is configured the backend starts but `/api/query` returns an error. The `/api/health` endpoint reports which provider is active.

---

## Environment Setup

All configuration lives in a **single `.env` file** at `AI-Harness/.env`. It is gitignored — copy the template and fill in your key:

```bash
# From the AI-Harness/ directory
cp .env.example .env
```

Then edit `AI-Harness/.env`:

```env
# --- Backend Server ---
GEMINI_API_KEY=AQ.your-key-here        # or OPENAI_API_KEY=sk-your-key-here
PORT=8001                              # backend listen port

# --- Frontend / Vite Dev Server ---
VITE_DEV_PORT=5174                     # browser port for the frontend
VITE_API_BASE_URL=http://localhost:8001  # must match PORT above
```

Change `PORT` and `VITE_DEV_PORT` here if the defaults conflict with other services; the frontend's `VITE_API_BASE_URL` must stay in sync with `PORT`.

The backend reads `.env` automatically on startup via `python-dotenv` — no need to `source` it.
The frontend reads it via `vite.config.ts` using `loadEnv()` — no need to export it.

---

## Running the Application

### Prerequisites

- Python 3.11+
- Node.js 18+
- A valid Gemini or OpenAI API key in `AI-Harness/.env`

### 1 — Backend

```powershell
# Windows
cd AI-Harness\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

```bash
# Mac / Linux
cd AI-Harness/backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

The virtual environment only needs to be created once. On subsequent runs just activate it and call `python run.py`.

Backend is ready when you see:
```
Uvicorn running on http://127.0.0.1:8001
```

### 2 — Frontend

```powershell
cd AI-Harness\frontend\lvl2
npm install        # first time only
npx vite
```

Frontend is ready when you see:
```
VITE ready in ... ms  ➜  Local: http://localhost:<VITE_DEV_PORT>/
```

Open **http://localhost:`<VITE_DEV_PORT>`/** in your browser — the port is `VITE_DEV_PORT` from `AI-Harness/.env` (default `5174`).

---

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Check backend health, provider state, vector-store readiness |
| POST | `/api/upload` | Upload a file and ingest it into a workspace |
| GET | `/api/files` | List files in a workspace |
| POST | `/api/query` | Ask a question grounded in workspace documents |
| GET | `/api/workspaces` | View available workspace metadata |

---

## Core Behaviours

- File uploads are validated against allowed extensions (PDF, DOCX, TXT, MD) and workspace IDs.
- Query results are grounded in retrieved evidence and include citation metadata.
- The app reports a warning when an answer is not properly backed by retrieved sources.
- Duplicate file uploads in the same workspace are skipped.

---

## Security Notes

- Workspace IDs are sanitised before use in storage paths.
- Uploaded filenames are normalised to avoid path traversal.
- CORS origins are explicitly listed in `.env` — no wildcard origins.
- API keys are validated by prefix/length before use.

---

## Project Structure

```text
AI-Harness/
├── .env                  # Local config — gitignored (copy from .env.example)
├── .env.example          # Committed template
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routes (files, health, query, workspaces)
│   │   ├── chunking/     # Document chunking and splitting
│   │   ├── ingestion/    # File parsing (PDF, DOCX, TXT, MD)
│   │   ├── parsers/      # Format-specific parsers (AUTOSAR PDF etc.)
│   │   ├── vectorstore/  # Qdrant-backed workspace vector store
│   │   └── config.py     # Loads .env, validates keys, sets paths
│   ├── data/
│   │   ├── raw_docs/     # Uploaded source files (per workspace)
│   │   ├── metadata/     # Workspace metadata
│   │   └── vector_db/    # Local vector index
│   ├── requirements.txt
│   └── run.py            # Uvicorn entry point
└── frontend/
    └── lvl2/             # React + Vite SPA (Lvl 2 UI)
        ├── .env.example  # (kept for reference — actual .env is at AI-Harness/)
        ├── src/
        │   ├── components/
        │   ├── context/
        │   ├── mocks/    # Mock API and knowledge documents for dev/demo
        │   ├── pages/
        │   ├── styles/
        │   ├── types/
        │   └── views/
        └── vite.config.ts
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite + TypeScript + CSS Modules |
| Backend | Python 3.11 + FastAPI + Uvicorn |
| Vector storage | Qdrant-backed workspace vector store |
| Embedding / chat | OpenAI and Gemini cloud providers |
| Document support | PDF, DOCX, TXT, Markdown |
