# ASPICE AI Workspace

An offline-friendly RAG (Retrieval-Augmented Generation) tool that helps automotive engineering teams analyze project documentation against **Automotive SPICE (ASPICE)** process requirements (MAN.3, SYS.2, SYS.3, SWE.1–SWE.4, etc.). Upload requirement/design documents per workspace and process, then ask questions about traceability, consistency, and verifiability — answered by an LLM grounded in your own documents via vector search.

## Architecture

```mermaid
graph TD
    User((User)) -->|Upload PDF/DOCX/TXT/MD| FE[Static Frontend<br/>HTML + JS]
    User -->|Ask question| FE

    subgraph Ingestion[1. Ingestion Pipeline]
        FE -->|POST /api/upload| API[FastAPI Backend]
        API -->|Save raw file| Raw[(data/raw_docs)]
        API -->|Extract text & chunk| Parser[Text Extractor + Chunking]
        Parser -->|Tag workspace_id / process_id| Meta[Metadata Tagger]
        Meta -->|Batch embed| Emb[OpenAI Embeddings API]
        Emb -->|Vectors| Qdrant[(Qdrant collection per workspace)]
    end

    subgraph Query[2. RAG Query Engine]
        FE -->|POST /api/query| API2[FastAPI Backend]
        API2 -->|Embed question| Emb2[OpenAI Embeddings API]
        Emb2 --> Search[Qdrant Vector Search top-k]
        Search -->|Retrieved chunks + sources| Prompt[ASPICE System Prompt<br/>Traceability / Consistency / Verifiability]
        Prompt --> Chat[OpenAI Chat Completions API]
        Chat -->|Answer + sources| FE
    end
```

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Plain HTML5 + vanilla JavaScript (no build step, no framework) |
| Backend | Python 3, FastAPI, Uvicorn |
| Vector store | Qdrant (local embedded mode, one collection per workspace) |
| Embeddings / Chat | OpenAI API (`text-embedding-3-small`, `gpt-4o-mini`) |
| Document parsing | `pypdf` (PDF), `python-docx` (DOCX), plain read (TXT/MD) |

## Project Structure

```
backend/
  app/
    config.py       # paths, env vars, CORS origins, upload limits
    main.py         # FastAPI app: /api/health, /api/upload, /api/query
    rag_pure.py      # PureRAG: chunking, embeddings, vector index, chat prompt
  data/
    raw_docs/        # uploaded source files
    vector_db/       # Qdrant storage (one collection per workspace_id)
  requirements.txt
  run.py             # entrypoint: python run.py
frontend/
  index.html         # UI: workspace/process selector, upload form, chat
  app.js             # fetch calls to backend API, DOM rendering
```

## Prerequisites

- Python 3.11+ with a virtual environment (`backend/venv`)
- An OpenAI API key
- Any static file server for the frontend (Python's built-in `http.server` is enough)

## Setup

### 1. Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env`:

```
OPENAI_API_KEY=sk-...
CORS_ORIGINS=http://localhost:3000
```

Run the server:

```powershell
python run.py
# or: uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`.

### 2. Frontend

```powershell
cd frontend
python -m http.server 3000
```

Open `http://localhost:3000/index.html` in a browser.

> The frontend must be served over `http://` (not opened via `file://`), otherwise the browser sends `Origin: null` and the backend's CORS policy will reject the requests.

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/upload` | Multipart form: `workspace_id`, `process_id`, `file` (`.pdf`/`.docx`/`.txt`/`.md`, max 20MB). Extracts, chunks, embeds, and stores vectors for the workspace. |
| POST | `/api/query` | Form: `workspace_id`, `question`. Retrieves top-4 relevant chunks and returns an AI answer with cited sources. |

## Configuration

Environment variables (in `backend/.env`):

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | — | Required for embeddings and chat completions |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated list of allowed frontend origins |

## Security Notes

- `workspace_id` is sanitized to `[A-Za-z0-9_-]` before being used to build the vector store directory path, preventing path traversal.
- Uploaded filenames are sanitized and prefixed with a UUID before being written to disk.
- Uploads are restricted to `.pdf`, `.docx`, `.txt`, `.md` and capped at 20MB.
- CORS only allows explicitly configured origins (no wildcard with credentials).

## Data Storage

Each workspace gets its own isolated Qdrant collection, stored under `backend/data/vector_db/<workspace_id>/`, so documents from different workspaces are never mixed in search results.
