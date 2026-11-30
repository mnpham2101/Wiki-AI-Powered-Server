# AI Harness

A local AI-assisted RAG workspace for uploading, reviewing, and querying technical documents. Teams can upload requirement and design documents into isolated workspaces and ask grounded questions such as traceability, verification, or requirement consistency.

This version is the live, production-hardening state of the application: the backend is running with a FastAPI app, a workspace-scoped file store, local vector search, and provider-aware LLM integration with OpenAI and Gemini support.

## Changed features

### ASPICE process classification removed

This project no longer manages or classifies documents by ASPICE process. Earlier versions grouped uploads and queries under process labels such as `SYS.2` or `SWE.2`. That layer has been removed — documents are now scoped to workspaces only, and the query prompts focus on general document analysis (traceability, consistency, verifiability) without reference to any specific process framework.

## Local AI Harness features

- Workspace-based document management by project
- Upload support for Markdown, PDF, DOCX, and TXT files
- Local vector retrieval over workspace-specific data
- Grounded AI answers with cited evidence and source badges
- Provider fallback logic for OpenAI/Gemini and health checks
- Static frontend served separately from the backend for easy local demo

## Architecture

```mermaid
graph TD
    User((User)) --> FE[Static Frontend<br/>HTML + JavaScript]
    FE -->|Upload docs| API[FastAPI Backend]
    API --> Raw[(data/raw_docs)]
    API --> Ingest[Ingestion + Chunking]
    Ingest --> Vec[(Workspace Vector Store)]

    FE -->|POST /api/query| API2[FastAPI Backend]
    API2 --> Search[Vector search + source retrieval]
    Search --> Prompt[Prompt + grounding rules]
    Prompt --> LLM[(OpenAI or Gemini LLM)]
    LLM --> FE
```

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5 + vanilla JavaScript |
| Backend | Python 3 + FastAPI + Uvicorn |
| Vector storage | Qdrant-backed workspace store |
| Embedding / chat | OpenAI and Gemini-compatible providers |
| Document support | Markdown, PDF, DOCX, TXT |
| Validation | Health checks, file validation, grounded citation checks |

## Project structure

```text
backend/
  app/
    api/
      app.py
      deps.py
      routes_files.py
      routes_health.py
      routes_query.py
      routes_workspaces.py
      schemas.py
    agents/
    config.py
    ingestion/
    vectorstore/
    main.py
  data/
    raw_docs/
    metadata/
    vector_db/
  requirements.txt
  run.py
  .env.example
frontend/
  index.html
  app.js
README.md
```

## Current runtime status

The current app is configured to run as follows:

- Backend: http://127.0.0.1:8001
- Frontend: http://localhost:3000/index.html
- Workspace example: `project_alpha_v2`

The backend includes provider-aware health checks and handles both OpenAI-style and Gemini-style API keys.

## Prerequisites

- Python 3.11+
- A valid OpenAI or Gemini API key
- A local virtual environment for backend dependencies

## Setup

### 1) Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the backend folder or project root with the needed keys, for example:

```env
OPENAI_API_KEY=sk-...
GEMINI_API_KEY=...
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
DATA_DIR=/absolute/path/to/project/backend/data
```

Then run:

```bash
cd backend
./venv/bin/python run.py
```

Or with Uvicorn:

```bash
cd backend
./venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

### 2) Frontend

```bash
cd frontend
python3 -m http.server 3000
```

Open:

```text
http://localhost:3000/index.html
```

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Check backend health, provider state, and vector-store readiness |
| POST | `/api/upload` | Upload a file and ingest it into the selected workspace |
| GET | `/api/files` | List files in a workspace |
| POST | `/api/query` | Ask a question grounded in workspace data |
| GET | `/api/workspaces` | View available workspace metadata |

## Core behaviors

- File uploads are validated against allowed extensions and workspace IDs.
- Uploaded files are saved under the workspace data directory and indexed into a separate vector store.
- Query results are grounded in retrieved evidence and include citation metadata.
- The app reports warning states when the answer is not properly backed by the provided sources.
- Duplicate file uploads in the same workspace are skipped to avoid repeated ingestion.

## Security / quality notes

- Workspace IDs are sanitized before use in storage paths.
- Uploaded filenames are normalized to avoid unsafe paths.
- The app does not allow untrusted wildcard CORS origins.
- Health checks provide explicit status for provider configuration and storage availability.
- The answer flow includes citation validation to reduce hallucination risk.

## Typical usage flow

1. Open the frontend.
2. Select or create a workspace.
3. Upload a document.
4. Ask a question about traceability, verification, or requirement coverage.
5. Review the answer and evidence citations before trusting the result.

## Notes for demo and validation

This repository is meant for local demo and workshop usage. For full end-to-end verification, run the backend and frontend together and validate:

- health endpoint responds correctly
- upload succeeds for a file in the selected workspace
- query returns grounded answers with citation badges
- UI shows files and evidence cards without broken layout

## License

This project is a workshop/demo repository for educational and internal project use.
