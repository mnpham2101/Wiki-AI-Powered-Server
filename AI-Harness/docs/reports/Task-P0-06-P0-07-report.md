# Tasks P0-06 & P0-07: FastAPI Health Endpoints and LLM Key Test

## Overview

**P0-06** creates HTTP servers using FastAPI for both backend and AI service. Both expose a `/health` endpoint for monitoring.

**P0-07** verifies the LLM API keys work by making real calls to the gateway.

## FastAPI Basics

### What FastAPI Does

- Receives HTTP requests from frontend/client
- Routes them to Python functions (handlers)
- Converts Python return values to JSON responses
- Runs multiple CRUD operations simultaneously

**Architecture (Milestone 1):**

See the architecture diagram: [`m1-architecture.svg`](../planning/AI_lvl2/milestone_1/assets/m1-architecture.svg)

**Overview from the diagram:**
- **Frontend (Vite, :5174)** → calls backend only via `/api/*`
- **Backend (FastAPI, :8001)** → owns SQLite + Knowledge folders; calls AI service via `/ai/*`
- **AI Service (FastAPI, :8002)** → owns Chroma vector store; calls LLM provider; reads files back via backend API

**Key rule:** Backend never imports `ai_service`; AI never imports `app`; Frontend only talks to Backend.

### Defining an API Gateway

**Core setup in `backend/app/main.py`:**
```python
app = FastAPI(title="AI Harness Backend")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.state.db = connect(...)  # Attach database to app
```

- `FastAPI()` creates the app object
- `add_middleware()` allows cross-origin requests (browser can call from port 5174)
- `app.state.db` stores database connection for route handlers to use

### Defining a Route

**Simple GET endpoint:**
```python
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "backend"}
```

- `@app.get()` decorator registers an HTTP GET route
- Route path: `/api/health`
- Handler function name doesn't matter; only the decorator and return value
- Returned dict automatically converted to JSON

**Other HTTP methods:**
```python
@app.post("/api/files")       # POST creates a resource
@app.put("/api/files/{id}")   # PUT updates a resource
@app.delete("/api/files/{id}")# DELETE removes a resource
```

### What `create_app()` Does

**Central app factory (called at startup):**
```python
def create_app() -> FastAPI:
    s = get_settings()          # Read .env
    setup_logging(s.log_level)  # Configure logging
    app = FastAPI(...)          # Create app
    app.add_middleware(...)      # Add CORS
    app.state.db = connect(...)  # Connect to database
    init_db(...)                # Create tables and seed admin
    
    @app.get("/api/health")
    def health(): ...
    
    return app
```

**Why factory pattern?**
- Allows tests to create isolated app instances (with `tmp_path`)
- Separates app creation from startup
- Called by both module-level code (`app = create_app()`) and tests

### Starting the Server

**`backend/run_backend.py`:**
```python
import uvicorn
from app.config import get_settings

uvicorn.run("app.main:app", host="127.0.0.1", port=get_settings().port, reload=True)
```

- **`uvicorn`** = web server that handles HTTP requests
- **`"app.main:app"`** = module path to the FastAPI app object
- **`port=get_settings().port`** = reads `BACKEND_PORT=8001` from `.env`
- **`reload=True`** = restart server when code changes (dev mode)

**Run command:**
```powershell
cd backend
..\.venv\Scripts\python run_backend.py
```

Expected output:
```
INFO:     Uvicorn running on http://127.0.0.1:8001
```

---

## P0-07: LLM Key Smoke Test

### Purpose

Verify the two API keys work before Phase 1 development. Each key is model-scoped (chat key fails on embeddings endpoint).

### How It Works

**Script: `AI/scripts/check_llm_key.py`**

1. **Read settings:**
   ```python
   from ai_service.config import get_settings
   s = get_settings()  # Reads LLM_API_KEY, EMBEDDING_API_KEY, LLM_BASE_URL from .env
   ```

2. **Test chat endpoint:**
   ```python
   chat = OpenAI(api_key=s.llm_api_key, base_url=s.llm_base_url)
   r = chat.chat.completions.create(model=s.chat_model, messages=[...], max_tokens=5)
   print(f"chat: OK reply={r.choices[0].message.content}")
   ```

3. **Test embedding endpoint:**
   ```python
   emb = OpenAI(api_key=s.embedding_api_key, base_url=s.llm_base_url)
   v = emb.embeddings.create(model=s.embedding_model, input=["hello"])
   print(f"embedding: OK dims={len(v.data[0].embedding)}")
   ```

4. **Exit with status:**
   ```python
   sys.exit(0 if ok else 1)  # 0 = success, 1 = failure
   ```

### Running the Test

```powershell
cd AI
..\.venv\Scripts\python -m scripts.check_llm_key
```

**Expected output:**
```
chat:      OK  model=gpt-4o-mini reply='OK'
embedding: OK  model=text-embedding-3-small dims=1536
```

**Failure modes:**
- `FAILED AuthenticationError` → wrong key in `.env`
- `FAILED PermissionDeniedError` → keys swapped (chat key on /embeddings)
- Timeout → `LLM_BASE_URL` unreachable

---

## Manual Verification with curl

**Test backend health (Terminal 1 running `run_backend.py`):**
```powershell
curl http://localhost:8001/api/health
```

Response:
```json
{"status":"ok","service":"backend"}
```

**Test AI service health (Terminal 2 running `run_ai.py`):**
```powershell
curl http://localhost:8002/ai/health
```

Response:
```json
{"status":"ok","service":"ai","chat_model":"gpt-4o-mini"}
```

---

## Commits

| Task | Commit |
|------|--------|
| P0-06 Backend | `feat(backend): add health endpoint and run script [TASK-M1-P0-06]` |
| P0-06 AI | `feat(ai): add health endpoint and run script [TASK-M1-P0-06]` |
| P0-07 | `chore(ai): add LLM key smoke-test script [TASK-M1-P0-07]` |

---

## Files Created

**P0-06:**
- `backend/app/main.py` — FastAPI app with health route
- `backend/run_backend.py` — Uvicorn server startup
- `backend/tests/test_health.py` — Test health endpoint
- `AI/ai_service/api/__init__.py` — Package marker
- `AI/ai_service/api/app.py` — FastAPI app with health route
- `AI/run_ai.py` — Uvicorn server startup
- `AI/tests/test-scripts/test_health.py` — Test health endpoint

**P0-07:**
- `AI/scripts/check_llm_key.py` — Smoke test for API keys
