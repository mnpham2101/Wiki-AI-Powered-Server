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

All ports are configured in `AI-Harness/.env` — change them there if the defaults conflict with other services on your machine. The frontend proxies `/api/*` requests to the backend; the backend calls the AI service (`/ai/*`) for chat. See [How the Services Connect](#how-the-services-connect).

---

## Environment Setup

All configuration lives in a **single `.env` file** at `AI-Harness/.env`. It is gitignored — copy the template and fill in your keys:

```bash
# From the AI-Harness/ directory
cp .env.example .env
```

Then edit `AI-Harness/.env`:

```env
# --- Ports and service URLs ---
BACKEND_PORT=8001                          # backend listen port
AI_SERVICE_PORT=8002                       # AI service listen port
BACKEND_URL=http://127.0.0.1:8001          # how the AI service reaches the backend
AI_SERVICE_URL=http://127.0.0.1:8002       # how the backend reaches the AI service
VITE_DEV_PORT=5174                         # frontend dev server port
VITE_API_BASE_URL=http://127.0.0.1:8001    # where the Vite proxy sends /api; must match BACKEND_PORT

# --- Data (relative paths resolve against AI-Harness/) ---
KNOWLEDGE_ROOT=../Knowledge                # workspaces and Core-KB
SQLITE_PATH=backend/data/harness.db        # the user and document database
SEED_ADMIN_ID=admin                        # id of the admin account created at first start

# --- LLM gateway (OpenAI-compatible) ---
LLM_BASE_URL=https://your-gateway
LLM_API_KEY=sk-...                         # chat key
EMBEDDING_API_KEY=sk-...                   # separate, model-scoped key for embeddings
CHAT_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small
```

`.env.example` has the full list, including `CORS_ORIGINS` and `LOG_LEVEL`. Use `127.0.0.1`, not `localhost`, in the three URLs: on Windows `localhost` tries IPv6 first and every call between services then waits about 2 s.

Change port numbers only if they conflict with other services. `VITE_API_BASE_URL` must match `BACKEND_PORT`.

**Backend and AI service** read `.env` on startup via `python-dotenv`. **Frontend** reads it in `vite.config.ts` via `loadEnv()`. Restart a service after you change its settings.

---

## Running the Application

### Prerequisites

#### Python 3.12

**Option 1: GUI installer (all platforms)**
- [Download Python 3.12](https://www.python.org/downloads/)
- Run the installer and check **"Add python.exe to PATH"**
- Verify: `python --version` should print `Python 3.12.x`

**Option 2: Package manager (faster if already installed)**
- **Windows (Chocolatey):** `choco install python`
- **macOS (Homebrew):** `brew install python@3.12`
- **Linux (Ubuntu/Debian):** `sudo apt-get install python3.12 python3.12-venv`
- **Linux (Fedora/RHEL):** `sudo dnf install python3.12`

#### Node.js 18+ (includes npm)

**Option 1: GUI installer (all platforms) — Recommended for first-time setup**
- [Download Node.js LTS](https://nodejs.org/) (18.x or 20.x)
- Run the installer (Windows/macOS) or follow the guide (Linux)
- Verify in a **new terminal:** `node --version` and `npm --version`

**Option 2: Package manager (faster if already installed)**
- **Windows (Chocolatey):** `choco install nodejs` or `choco install nodejs-lts`
- **Windows (Windows Package Manager):** `winget install OpenJS.NodeJS`
- **macOS (Homebrew):** `brew install node`
- **Linux (Ubuntu/Debian):** `sudo apt-get install nodejs npm`
- **Linux (Fedora/RHEL):** `sudo dnf install nodejs npm`
- **Linux (Arch):** `sudo pacman -S nodejs npm`

Then verify in a **new terminal:** `node --version` and `npm --version`

> **Important:** After installing Node.js, **open a new terminal window/tab** before running `npm install`. The installer updates your PATH, but existing terminals don't see the change until restarted.

#### Configuration file

- The `AI-Harness/.env` file from [Environment Setup](#environment-setup) above

### Setup — One-time per machine

#### Quick Install (if you have package managers)

**Windows (PowerShell with Chocolatey):**
```powershell
choco install python nodejs
cd AI-Harness
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r AI\requirements.txt
npm install --prefix frontend\lvl2
```

**macOS/Linux (Bash with Homebrew or apt):**
```bash
# macOS
brew install python@3.12 node

# Linux (Ubuntu/Debian)
sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv nodejs npm

# All platforms — from AI-Harness/
cd AI-Harness
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt -r AI/requirements.txt
npm install --prefix frontend/lvl2
```

#### Full Setup (GUI installers)

The Python packages for all services live in one virtual environment, `AI-Harness/.venv`. It is git-ignored, so a fresh clone does not contain it: create it on each machine.

**Windows (PowerShell):**
```powershell
cd AI-Harness
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r AI\requirements.txt
npm install --prefix frontend\lvl2
```

**macOS / Linux (Bash):**
```bash
cd AI-Harness
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt -r AI/requirements.txt
npm install --prefix frontend/lvl2
```

**All platforms (from AI-Harness/):**
```bash
# Create virtual environment
python3 -m venv .venv

# Activate it (optional for the following commands, since we call it directly)
# Windows: .\.venv\Scripts\activate.ps1
# macOS/Linux: source .venv/bin/activate

# Install Python dependencies
# Windows: .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r AI\requirements.txt
# macOS/Linux: .venv/bin/python -m pip install -r backend/requirements.txt -r AI/requirements.txt

# Install frontend dependencies
npm install --prefix frontend/lvl2
```

Activating the venv is optional. The run commands below call `.venv\Scripts\python.exe` (or `.venv/bin/python`) directly, so they work in any terminal. If you do want the shell to use it, run `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS / Linux) first. Editors such as VS Code can also activate it for you, which is why `(.venv)` may already show in your prompt.

You only repeat the `pip install` step when `requirements.txt` changes. The `npm install` step only when `frontend/lvl2/package.json` changes.

### Start the services — three terminals

Open three terminals. Each one starts from the `AI-Harness` folder. Start the backend and the AI service first, then the frontend. Stop any service with `Ctrl+C` in its terminal.

**Terminal 1: Backend (port 8001)**

Windows (PowerShell):
```powershell
cd AI-Harness\backend
..\.venv\Scripts\python.exe run_backend.py
```

macOS / Linux (Bash):
```bash
cd AI-Harness/backend
../.venv/bin/python run_backend.py
```

Ready when you see `Application startup complete` and `Uvicorn running on http://127.0.0.1:8001`.

**Terminal 2: AI service (port 8002)**

Windows (PowerShell):
```powershell
cd AI-Harness\AI
..\.venv\Scripts\python.exe run_ai.py
```

macOS / Linux (Bash):
```bash
cd AI-Harness/AI
../.venv/bin/python run_ai.py
```

Ready when you see `Application startup complete` and `Uvicorn running on http://127.0.0.1:8002`.

**Terminal 3: Frontend (port 5174)**

Windows (PowerShell):
```powershell
cd AI-Harness\frontend\lvl2
npm run dev
```

macOS / Linux (Bash):
```bash
cd AI-Harness/frontend/lvl2
npm run dev
```

Ready when you see `VITE ready in ... ms` and `Local: http://localhost:5174/`. Then open **http://localhost:5174** in your browser.

**Check that the services answer** (optional, from any terminal):

Using `curl`:
```bash
curl http://127.0.0.1:8001/api/health   # backend: {"status":"ok","service":"backend"}
curl http://127.0.0.1:8002/ai/health    # AI service: {"status":"ok","service":"ai",...}
```

Windows (PowerShell):
```powershell
Invoke-RestMethod http://127.0.0.1:8001/api/health
Invoke-RestMethod http://127.0.0.1:8002/ai/health
```

If a port is already in use, change it in `AI-Harness/.env` (see Environment Setup). Keep `VITE_API_BASE_URL` equal to the backend port.

---

## How the Services Connect

![Chat data flow](docs/assets/phase-1b-flow.svg)

| Hop | What happens | Setting |
|---|---|---|
| Browser → Vite | The page calls `/api/...` and adds the header `X-User-Id: <signed-in user>` | `VITE_DEV_PORT` |
| Vite → Backend | The dev server forwards every `/api/*` call | `VITE_API_BASE_URL` |
| Backend → AI service | `POST /api/chat` checks the user, then calls `POST /ai/chat` with the same header | `AI_SERVICE_URL` |
| AI service → Backend | The AI service checks the user again with `GET /api/users/{id}` | `BACKEND_URL` |
| AI service → LLM | The session's full message list goes to the gateway | `LLM_BASE_URL`, `LLM_API_KEY`, `CHAT_MODEL` |

The Vite terminal prints one line per call, for example `[api] <- POST /api/chat 200 1386ms`. That is the quickest way to see whether a prompt left the browser.

---

## Accounts and Sign-in

All accounts live in the **backend database** (the `users` table). The frontend keeps no accounts of its own.

The backend creates these accounts the first time it starts, and adds any that are missing on later starts. It never changes an existing account.

| User ID | Role | Typical use |
|---|---|---|
| `admin` (from `SEED_ADMIN_ID`) | System Admin | manage users, all features |
| `curator` | Knowledge Curator | review documents for the Core-KB |
| `editor` | Editor | upload documents, request Core-KB review, chat |
| `viewer` | Viewer | chat and read |

- **No password for now.** The default accounts need no password. Sign in with the user ID only. The password box on the login page is not checked yet; passwords are planned for a later phase.
- **How sign-in works.** The login page asks the backend (`GET /api/users/{id}`). An ID that is not in the database is refused with a message. The name and role shown in the app come from the database, and the ID is sent as `X-User-Id` on every request.
- **More users.** Sign in as `admin`, open **Admin → Users** and add a user (the tab calls `POST /api/users`).

---

## Which Database Is Used

The backend opens the file in `SQLITE_PATH` (default `backend/data/harness.db`). Its first log line shows which file it opened:

```
event=db.initialized path=.../AI-Harness/backend/data/harness.db seed_admin=admin
event=user.seeded user=curator role=knowledge_curator workspace=...
```

The `user.seeded` lines appear only when an account is created.

**Environment variable overrides:**
- **Windows (PowerShell):** A variable set in the shell (`$env:SQLITE_PATH = "..."`) overrides `.env` for that terminal only. Clear it with `Remove-Item Env:SQLITE_PATH, Env:SEED_ADMIN_ID, Env:KNOWLEDGE_ROOT`.
- **macOS/Linux (Bash):** A variable set in the shell (`export SQLITE_PATH="..."`) overrides `.env` for that terminal only. Clear it with `unset SQLITE_PATH SEED_ADMIN_ID KNOWLEDGE_ROOT`.

If sign-in says a default user does not exist, check the `path=` in the backend log and verify it matches your `.env` settings. Environment variables take precedence over `.env`.

- To start with a clean database, stop the backend and delete the file. The next start recreates the default accounts.
- Uploaded files are stored under `Knowledge/User-Workspace/<user id>/`. The database and these folders are git-ignored.

---

## Check That Chat Works

With all three services running, open **http://localhost:5174**, sign in as `admin`, and send a prompt. To test without the browser:

**Using curl (Unix/Linux/macOS):**
```bash
curl -s -X POST http://127.0.0.1:8001/api/chat \
  -H "X-User-Id: admin" -H "Content-Type: application/json" \
  -d '{"message":"In one sentence, what does a wiki do?"}'
```

**Windows (PowerShell):**
```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/chat `
  -Headers @{ "X-User-Id" = "admin" } -ContentType "application/json" `
  -Body '{"message":"In one sentence, what does a wiki do?"}'
```

The answer has a `session_id` and a `reply`. Send the `session_id` back to continue the same conversation. The three terminals show:

| Terminal | Expected line |
|---|---|
| Frontend | `[api] <- POST /api/chat 200 ...ms` |
| Backend | `event=ai.chat.proxied user=admin session=<id> turns=1` |
| AI service | `event=chat.turn session=<id> turn=1 messages=3` |

The full step-by-step check, with the expected log of every terminal, is in [phase-1b-fix-frontend-chat.md](docs/planning/AI_lvl2/milestone_1/phase-1b-fix-frontend-chat.md#6-manual-verification-three-terminals-and-the-browser).

### Troubleshooting

#### Setup errors

| What you see | Check |
|---|---|
| `'npm' is not recognized` | Node.js is not installed or not in your PATH. Download from [nodejs.org](https://nodejs.org/), run the installer, then open a **new terminal** (the PATH updates only in new terminal windows) |
| `'python' is not recognized` | Python is not in your PATH. Download from [python.org](https://www.python.org/), run the installer, check the "Add Python to PATH" box |
| `pip install` fails with permission errors | You may need to run PowerShell as Administrator, or use `python -m pip install --user` instead |

#### Runtime errors

| What you see | Check |
|---|---|
| Frontend terminal prints nothing after Send | Hard refresh (Ctrl+F5) and make sure you are signed in |
| Frontend terminal: `[api] !! ... ECONNREFUSED` | Backend not running, or `VITE_API_BASE_URL` is not the backend port. Restart `npm run dev` after editing `.env` |
| Sign-in or chat says the user does not exist | The backend opened a different database. Compare the `path=` in its first log line with `SQLITE_PATH` (see above) |
| Chat says `503: AI service unreachable` | AI service not running, or `AI_SERVICE_URL` is wrong |
| Chat says `503: cannot verify user: backend unreachable` | `BACKEND_URL` in `.env` is not the backend port |
| AI service log shows `chat.failed ... status=502` or `503` | LLM gateway: check `LLM_API_KEY` and `LLM_BASE_URL` |
| Each chat takes 4 s or more before the model answers | The three URLs in `.env` use `localhost`; change them to `127.0.0.1` and restart |

---

## API Overview

**Phase 1A** (currently deployed) provides core document and user management:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Backend health and service status |
| GET | `/api/users` | List all users (admin only) |
| GET | `/api/users/{user_id}` | Get one user; users can read themselves (used by sign-in) |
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
│       │   ├── mocks/    # Mock documents, sessions, tips (not yet served by the API)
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
