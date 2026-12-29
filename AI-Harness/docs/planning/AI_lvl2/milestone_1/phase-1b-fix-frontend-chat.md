# Phase 1B Fix: Frontend Chat Prompt Does Not Reach the Backend and AI Service

Plan: `fix-frontend-chat-data-path`
Milestone: 1 · Follows: [Phase 1B plan](phase-1b-ai-connection-chat.md), commit `1c6860e` (TASK-FE-02, frontend posts to `POST /api/chat`) · Proxy design: [Phase1B3_Backend_Proxy_report.md](../../../reports/Phase1B3_Backend_Proxy_report.md)

---

## 1. Introduction

### Objective

A prompt typed in the frontend chat box must reach the backend and the AI service, and the AI's answer must appear in the chat. Today it does not. This plan:

1. Traces the full data path from the prompt box to the LLM and back.
2. Shows which hop is broken and why, with evidence from a live run.
3. Describes the fix (no mock accounts; default accounts stored in the backend database) and splits it into atomic tasks for dev-agents.
4. Gives a manual check with three terminals (frontend, backend, AI service) and the browser. Each terminal has its expected log lines.

### Scope

What the system can do after Phase 1B, and nothing more: a logged-in user sends a plain prompt, gets an answer, and can ask follow-up questions in the same session.

| In scope | Out of scope (later phases) |
|---|---|
| `PromptPanel` → `ChatContext.sendMessage` → `POST /api/chat` → `POST /ai/chat` → LLM → reply in the chat | Streaming, cancel, "detail level" handling |
| One list of accounts in the backend database; the frontend signs in with a user id checked against it | Passwords, tokens, real login (separate plan) |
| URLs and ports between the three services | Session history list, citations, metadata, RAG |
| Logs that show where a prompt went | Files, curation and admin features (no change) |

### Symptom

After commit `1c6860e`, the chat box posts to `/api/chat`. The user types a prompt, presses Send, and gets no AI answer. The AI service terminal shows nothing.

---

## 2. The Full Data Path

![Phase 1B chat data path with the broken hop](../../../assets/phase-1b-fix-chat-datapath.svg)

For the backend → AI hop and its error mapping in detail, see the existing [proxy flow diagram](../../../assets/phase-1b3-proxy-flow.svg).

| Step | From → To | What travels | Code | Today |
|---|---|---|---|---|
| 1 | Browser → Vite :5174 | `POST /api/chat` `{message, session_id}` + header `X-User-Id: <localStorage user.id>` | `components/common/PromptPanel.tsx` → `context/ChatContext.tsx` → `api/chat.ts` → `api/http.ts` | works |
| 2 | Vite → Backend :8001 | same request, proxied to `VITE_API_BASE_URL` | `frontend/lvl2/vite.config.ts` (`server.proxy['/api']`) | works; prints nothing |
| 3 | Backend → AI :8002 | `POST /ai/chat` `{session_id, message}` + same `X-User-Id` | `backend/app/ai_proxy/routes_chat.py` → `Depends(current_user)` → `backend/app/ai_client.py` | **broken**: 401 at `current_user`, AI never called |
| 4 | AI → Backend | `GET /api/users/{id}` to verify the caller | `AI/ai_service/api/auth.py` (`verified_user`) | works; +2 s (localhost) |
| 5 | AI → LLM gateway | chat completion with the session's full message list | `AI/ai_service/llm/sessions.py`, `chat.py`, `client.py` | works |
| 6 | Reply back | AI `{session_id, reply, turns}` → backend `{session_id, reply}` → browser adds an assistant bubble | `ChatContext.sendMessage` | works when step 3 passes |

---

## 3. The Broken Path

### 3.1 Root cause (blocking): the frontend sends an account the backend database does not have

**Current account status.** Accounts live in three separate places today. Nothing connects them except the user id in `X-User-Id`.

| Store | Where | Holds | Purpose | Used by the chat path? |
|---|---|---|---|---|
| Frontend mock accounts | `frontend/lvl2/src/mocks/users.ts` (source code, bundled into the browser) | `admin@wiki.local` → `user_001`, `wsadmin@wiki.local` → `user_002`, `editor@wiki.local` → `user_003`, `viewer@wiki.local` → `user_004`, with passwords | Hard-coded logins for frontend testing | Yes: the browser sends their id |
| Phase 1A test database | `%TEMP%\p1a-manual\harness.db` | `user_001` (seeded), `user_002`–`user_005` (created by hand in the Admin tab) | Throw-away data for the Phase 1A manual test only | No: opened only by a backend started with the guide's `$env:SQLITE_PATH` |
| Real backend database | `AI-Harness/backend/data/harness.db` (from `.env` `SQLITE_PATH`) | `admin` only (from `SEED_ADMIN_ID=admin`) | The database the backend opens when started as the README says | Yes: `current_user` looks the id up here |

- The mock accounts have emails and passwords. The databases have neither: a row is only `user_id`, `display_name`, `role`, `workspace_path`, `created_at`.
- A database gets users in two ways only: the `SEED_ADMIN_ID` row at start-up, and `POST /api/users`.
- Logging in on the frontend checks only `mocks/users.ts`, in the browser. It never reads or writes a database.
- The temp database is disposable. Only the backend database and the mock list matter for integration.

**For integration, all accounts must end up in one place: the real backend database.** Each mock account the frontend can log in with needs a row there, with the same id and role. The temp accounts are not needed unless you want to keep them.

**Why step 3 in [section 2](#2-the-full-data-path) breaks**

- Step 1: the browser logs in as `admin@wiki.local` from the mock list and sends `X-User-Id: user_001`.
- Step 3: the backend's `current_user` looks up `user_001` in `backend/data/harness.db`. That file has only `admin`, so the lookup fails.
- The route returns `401 unknown user` before `AIClient.chat()` runs, so the AI service is never called and its terminal stays silent.
- The chat shows `Error: 401: unknown user`.
- Cause in one line: the frontend sends a hard-coded mock account, and the backend checks a database that does not contain it.
- Checked on 2026-12-20 by replaying the browser's request through the Vite proxy with the real `.env`: `X-User-Id: user_001` → **401** in 0.17 s, backend log `event=auth.unknown_user user=user_001`, AI log empty. `X-User-Id: admin` → **200** with a real LLM reply.

**Why the backend tests passed**

- Each backend test builds its own throw-away database in pytest's temporary folder (not `%TEMP%\p1a-manual`), seeded with `admin` (`SEED_ADMIN_ID=admin` in `conftest.py`).
- The tests send `X-User-Id: admin`. Both sides use the same id, so the lookup succeeds.
- No test sends a frontend mock id. The frontend has no tests and was not run against a live backend.
- The Phase 1A and 1B manual guides set `$env:SQLITE_PATH` and `$env:SEED_ADMIN_ID=user_001` in their own terminal. That hides the `.env` values, so a README start was never tried with `user_001`.
- `.env.example` says `SEED_ADMIN_ID=admin` while the README says `user_001`.

### 3.2 Secondary (slow, not blocking): `localhost` costs about 2 s per hop on Windows

`.env` sets `AI_SERVICE_URL=http://localhost:8002` and `BACKEND_URL=http://localhost:8001`. On Windows, `localhost` resolves to `::1` (IPv6) first, but uvicorn listens only on `127.0.0.1`. Python's `requests` waits about 2 s for the refused `::1` connection, then retries on IPv4. One chat turn makes two such calls (steps 3 and 4), so it spends about **4 s before the LLM is even called**. Measured: a `requests` call to `localhost:8001` takes **2.03 s**, the same call to `127.0.0.1:8001` takes **0.01 s**. The `admin` chat above took 6.4 s in total, versus 2.2 s with `127.0.0.1` URLs.

The same `localhost` value in `VITE_API_BASE_URL` works on Node 26, which tries both address families. On Node 18–19 (the README says "Node.js 18+"), the Vite proxy is known to fail with `connect ECONNREFUSED ::1:8001`. That was not reproduced here, but the same change removes the risk.

### 3.3 Observability gap: the frontend terminal shows nothing

The Vite dev server does not log proxied requests. When a prompt "does nothing", the user cannot tell whether it left the browser, which status came back, or how long it took.

### 3.4 What is not broken (verified, no change needed)

- Browser → Vite proxy → backend (the 401 itself proves the request arrives).
- `POST /api/chat` ↔ `POST /ai/chat` contract, error mapping, and the `X-User-Id` forwarding.
- AI user check, `SessionStore`, multi-turn history, and the LLM key and gateway.
- `ChatContext` keeps the returned `session_id` and shows errors as a bubble.

---

## 4. The Fix

**Principle:** one list of accounts, stored in the backend database, used the same way from the frontend through the backend to the AI service. The frontend keeps no accounts of its own.

| # | Problem | Fix | Task |
|---|---|---|---|
| 1 | The backend database has no accounts for the frontend to use (**blocking**) | At start-up the backend creates four default accounts if they are missing: `admin`, `curator`, `editor`, `viewer` | FIX-01 |
| 2 | The backend log for a rejected user does not say why or how to fix it | `auth.unknown_user` also logs the database file it looked in and a hint | FIX-02 |
| 3 | The frontend logs in against a hard-coded list | Login asks the backend (`GET /api/users/{id}`). The role comes from the database | FIX-03 |
| 4 | Hard-coded accounts and their password check still exist | Delete `mocks/users.ts` (accounts and `authenticateUser`); the Admin tab lists real users | FIX-04 |
| 5 | +2 s per service hop; Node 18 proxy risk | Use `127.0.0.1` for `BACKEND_URL`, `AI_SERVICE_URL`, `VITE_API_BASE_URL` | FIX-05 |
| 6 | The frontend terminal is silent | Log each proxied `/api` request in the Vite terminal | FIX-06 |
| 7 | The chat error does not say what to do | On 401 the chat names the user and the fix | FIX-07 |
| 8 | README has outdated and conflicting information | Rewrite its setup and integration parts; remove mock logins and temp accounts | FIX-08 |

### Default accounts (FIX-01)

| Login id | Name | Role | Replaces mock account |
|---|---|---|---|
| `admin` (the value of `SEED_ADMIN_ID`) | Seed Admin (created by `init_db()` before the seed step) | system_admin | `admin@wiki.local` |
| `curator` | Curator | knowledge_curator | *(none existed)* |
| `editor` | Editor | editor | `editor@wiki.local` |
| `viewer` | Viewer | viewer | `viewer@wiki.local` |

- `.env` already has `SEED_ADMIN_ID=admin`, so **no id change is needed** and the existing backend tests (which use `admin`) keep working.
- The workspace-admin mock account is dropped. An admin can still create `workspace_admin` users in the Admin tab.
- Seeding runs on every start, creates only what is missing, and never changes an existing row or role. An existing `harness.db` just gains the three new rows.
- It is a separate step from `init_db()`. `test_init_is_idempotent` requires `init_db()` to create exactly one user.

### Decision: the default accounts need no password for now

- The backend has no password column, login endpoint or token (Phase 0 decision D5: identity is the `X-User-Id` header). The default accounts therefore have **no password**.
- The login screen asks for a **User ID** and checks it with `GET /api/users/{id}`. An unknown id is refused on the login screen.
- The password box and the flashlight animation stay on the page, but nothing is sent or checked. A line under the box says so.
- The frontend's old password check (`authenticateUser`) is **removed** together with the hard-coded accounts it searched. It cannot work without that list, and a real check belongs in the backend. It stays in git history.
- Real passwords or tokens are a separate plan: a `password_hash` column, `POST /api/login`, and a token that `current_user` requires.

---

## 5. Tasks

One commit per task (CLAUDE.md commit rules). All tests pass before each commit. Run in order.

| Task | Type(scope) | Depends on |
|---|---|---|
| TASK-M1-P1B-FIX-01 | feat(users) | none |
| TASK-M1-P1B-FIX-02 | fix(auth) | none |
| TASK-M1-P1B-FIX-03 | feat(frontend) | FIX-01 |
| TASK-M1-P1B-FIX-04 | refactor(frontend) | FIX-03 |
| TASK-M1-P1B-FIX-05 | perf(config) | none |
| TASK-M1-P1B-FIX-06 | feat(frontend) | FIX-05 (same `vite.config.ts`) |
| TASK-M1-P1B-FIX-07 | fix(frontend) | FIX-03 (same `http.ts`) |
| TASK-M1-P1B-FIX-08 | docs(readme) | FIX-01 to FIX-07 |

### TASK-M1-P1B-FIX-01: Seed the default accounts

- **Objective:** a freshly started backend has `admin`, `curator`, `editor`, `viewer` in the database it opened.
- **Files:** create `backend/app/users/seed.py`, `backend/tests/test_seed_users.py`; modify `backend/app/main.py`.
- **Steps:**
  1. Write the tests below. They fail (the module does not exist).
  2. Add `seed.py`, call it from `create_app()` right after `init_db(...)`.
  3. Run the full backend suite. If an old test fails only because of the extra rows, fix that test, not the seed.
  4. Commit.
- **Changes:**

```python
# backend/app/users/seed.py
import logging
import sqlite3
from pathlib import Path

from app.users import repo
from app.workspace import display_path, ensure_user_dirs, now_iso, write_json

log = logging.getLogger("backend.users")

# (user_id, display_name, role); None means "use SEED_ADMIN_ID"
DEFAULT_USERS = (
    (None, "Admin", "system_admin"),
    ("curator", "Curator", "knowledge_curator"),
    ("editor", "Editor", "editor"),
    ("viewer", "Viewer", "viewer"),
)


def seed_default_users(conn: sqlite3.Connection, root: Path, admin_id: str) -> None:
    for user_id, display_name, role in DEFAULT_USERS:
        user_id = user_id or admin_id
        if repo.get(conn, user_id):
            continue
        base = ensure_user_dirs(root, user_id)
        profile = {"user_id": user_id, "display_name": display_name, "role": role,
                   "workspace_path": display_path(root, base), "created_at": now_iso()}
        repo.insert(conn, profile)
        write_json(base / "profile.json", {**profile, "created_by": "system"})
        log.info("event=user.seeded user=%s role=%s workspace=%s", user_id, role, profile["workspace_path"])
```

```python
# backend/app/main.py — inside create_app(), right after init_db(...)
from app.users.seed import seed_default_users
seed_default_users(app.state.db, environmentSettings.knowledge_root, environmentSettings.seed_admin_id)
```

- **Tests:**

```python
# backend/tests/test_seed_users.py
from app.users.seed import seed_default_users

EXPECTED = {"admin": "system_admin", "curator": "knowledge_curator",
            "editor": "editor", "viewer": "viewer"}


def test_defaults_are_seeded_with_roles(client, db):
    assert dict(db.execute("SELECT user_id, role FROM users").fetchall()) == EXPECTED


def test_seeding_twice_changes_nothing(client, db, env):
    db.execute("UPDATE users SET role='viewer' WHERE user_id='editor'"); db.commit()
    seed_default_users(db, env.knowledge, "admin")
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
    assert db.execute("SELECT role FROM users WHERE user_id='editor'").fetchone()[0] == "viewer"


def test_seeded_user_gets_workspace_folders(client, env):
    assert (env.knowledge / "User-Workspace" / "curator" / "uploads").is_dir()


def test_every_default_user_can_read_itself_for_login(client):
    for user_id, role in EXPECTED.items():
        r = client.get(f"/api/users/{user_id}", headers={"X-User-Id": user_id})
        assert r.status_code == 200 and r.json()["role"] == role
```

- **Verify:** backend suite passes (`94 passed`: 90 + 4).
- **Commit:** `feat(users): seed default accounts at start [TASK-M1-P1B-FIX-01]`

### TASK-M1-P1B-FIX-02: Say why a user was rejected, in the backend log

- **Objective:** the backend warning names the database file and tells the operator what to check. This is the confusion that caused this bug.
- **Files:** modify `backend/app/deps.py`; test `backend/tests/test_deps.py`.
- **Changes:**

```python
# backend/app/deps.py — current_user
def current_user(
    x_user_id: str | None = Header(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: BackendSettings = Depends(get_app_settings),
) -> dict:
    if not x_user_id:
        raise Unauthorized("missing X-User-Id header")
    row = db.execute("SELECT * FROM users WHERE user_id = ?", (x_user_id,)).fetchone()
    if row is None:
        log.warning("event=auth.unknown_user user=%s db=%s hint=%s", x_user_id, settings.sqlite_path,
                    "user is not in this database; add it in the Admin tab, or check SQLITE_PATH in .env "
                    "and the shell environment")
        raise Unauthorized("unknown user")
    return dict(row)
```

The response body stays `unknown user`; the AI service and the existing tests rely on it.

- **Tests:** append to `test_deps.py`: a request with an unknown id returns 401, and `caplog.text` contains `event=auth.unknown_user user=ghost`, `db=` and `hint=`. Use the existing `probe` fixture.
- **Verify:** `95 passed`.
- **Commit:** `fix(auth): log database and hint for unknown users [TASK-M1-P1B-FIX-02]`

### TASK-M1-P1B-FIX-03: Log in against the backend

- **Objective:** the frontend login accepts only ids that exist in the backend database, and takes the name and role from it.
- **Files:** modify `frontend/lvl2/src/api/http.ts`, `api/users.ts`, `types/index.ts`, `context/AuthContext.tsx`, `components/login/LoginForm.tsx`, `components/common/HeaderPanel.tsx`, `components/profile/SettingsTab.tsx`.
- **Steps and changes:**
  1. `http.ts`: send the stored id only if the caller did not set one, so login can send the id being tested. Rename the storage key to `wiki-ai-session-user` here and in `AuthContext.tsx`, so an old mock login saved in a browser is dropped.

```ts
// api/http.ts, in requestRaw()
if (!headers.has('X-User-Id')) headers.set('X-User-Id', currentUserId());
```

  2. `api/users.ts`: add

```ts
export const getUser = (userId: string) =>
  request<UserOut>(`/users/${encodeURIComponent(userId)}`, { headers: { 'X-User-Id': userId } });
```

  3. `types/index.ts`: `User` becomes `{ id: string; displayName: string; role: UserRole }`.
  4. `AuthContext.tsx`: remove the `@/mocks/users` import. `login(userId)` becomes async, calls `getUser`, saves `{id, displayName, role}`, and returns `null` on success or an error text. Remove `switchRole`: the role now comes from the backend, and a UI-only switch would bring back the id/role mismatch.
  5. `LoginForm.tsx`: the email box becomes **User ID**. Keep the password box and animation, not sent or checked, with a line "Not checked yet: sign-in uses the user id only". Error texts:
     - 401: `User "<id>" is not in the backend database. Use admin, curator, editor or viewer, or ask an admin to add it.`
     - network failure: `Cannot reach the backend. Is the backend terminal running?`
  6. `HeaderPanel.tsx`: show the user id where the email was. `SettingsTab.tsx`: remove the role switcher; show the role as text.
- **Tests:** none exist for the frontend. `npm run build` passes, and manual tests 1–4 in §6.
- **Commit:** `feat(frontend): sign in via backend user lookup [TASK-M1-P1B-FIX-03]`

### TASK-M1-P1B-FIX-04: Remove the hard-coded accounts and their password check

- **Objective:** no hard-coded account, and no password check against one, is left in the frontend.
- **Files:** delete `frontend/lvl2/src/mocks/users.ts`; modify `components/admin/ConfigPanel.tsx`, `mocks/api.ts`.
- **Changes:**
  - `mocks/users.ts`: delete the file. It holds the four accounts, their passwords and `authenticateUser`. After FIX-03 nothing calls `authenticateUser`.
  - `ConfigPanel.tsx`: the per-user budget rows come from `listUsers()` (`api/users.ts`), not `mockUsers`.
  - `mocks/api.ts`: remove the `mockUsers` import. `currentUser` was `mockUsers[0]`; if nothing reads it, delete the field and `setCurrentUser`, otherwise read the id and role from `AuthContext`.
- **Tests:** `grep -rn "mocks/users\|authenticateUser" frontend/lvl2/src` returns nothing; `npm run build` passes.
- **Commit:** `refactor(frontend): remove hard-coded mock accounts [TASK-M1-P1B-FIX-04]`

### TASK-M1-P1B-FIX-05: Use `127.0.0.1` for service-to-service URLs

- **Objective:** remove the ~2 s IPv6 retry on each backend ↔ AI call, and the Node 18 proxy risk.
- **Files:** modify `AI-Harness/.env.example`, `backend/app/config.py`, `AI/ai_service/config.py`, `frontend/lvl2/vite.config.ts`; tests `backend/tests/test_config.py`, `AI/tests/test-scripts/test_config.py`; the local `.env` too (not committed).
- **Steps:** add the tests (they fail), make the changes, run both suites, change the same three lines in your local `.env`, commit.
- **Changes:**

```diff
# AI-Harness/.env.example
-BACKEND_URL=http://localhost:8001
-AI_SERVICE_URL=http://localhost:8002
+BACKEND_URL=http://127.0.0.1:8001
+AI_SERVICE_URL=http://127.0.0.1:8002
-VITE_API_BASE_URL=http://localhost:8001
+VITE_API_BASE_URL=http://127.0.0.1:8001
# backend/app/config.py
-        ai_service_url=os.getenv("AI_SERVICE_URL", "http://localhost:8002"),
+        ai_service_url=os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8002"),
# AI/ai_service/config.py
-        backend_url=os.getenv("BACKEND_URL", "http://localhost:8001"),
+        backend_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8001"),
# frontend/lvl2/vite.config.ts
-  const apiBase = env.VITE_API_BASE_URL ?? 'http://localhost:8001'
+  const apiBase = env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8001'
```

`CORS_ORIGINS` stays; the browser still opens `http://localhost:5174`.

- **Tests:**

```python
# backend/tests/test_config.py — imports at the top become:
import re

from app.config import HARNESS_ROOT, get_settings   # was: from app.config import get_settings

# — append
def test_ai_service_url_default_is_ipv4_loopback(monkeypatch):
    monkeypatch.delenv("AI_SERVICE_URL", raising=False)
    assert get_settings().ai_service_url == "http://127.0.0.1:8002"


def test_env_example_service_urls_use_ipv4_loopback():
    env = (HARNESS_ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("BACKEND_URL", "AI_SERVICE_URL", "VITE_API_BASE_URL"):
        value = re.search(rf"^{key}=(\S+)", env, re.M).group(1)
        assert value.startswith("http://127.0.0.1:"), key
```

```python
# AI/tests/test-scripts/test_config.py — append
def test_backend_url_default_is_ipv4_loopback(monkeypatch):
    monkeypatch.delenv("BACKEND_URL", raising=False)
    assert get_settings().backend_url == "http://127.0.0.1:8001"
```

- **Verify:** backend `97 passed`; AI service `64 passed, 6 deselected`.
- **Commit:** `perf(config): use 127.0.0.1 for service URLs [TASK-M1-P1B-FIX-05]`

### TASK-M1-P1B-FIX-06: Log `/api` proxy traffic in the Vite terminal

- **Objective:** the frontend terminal shows every request leaving the browser: method, path, user, status, time.
- **Files:** modify `frontend/lvl2/vite.config.ts`.
- **Changes:** add a `configure` hook to the `/api` proxy entry. Use a `WeakMap<object, number>`, not an `http` type import: the project has no `@types/node`, and `vite.config.ts` already has type errors for `path` and `__dirname`, so do not add more.

```ts
  const started = new WeakMap<object, number>()
  // ...
        '/api': {
          target: apiBase,
          changeOrigin: true,
          configure: (proxy) => {
            proxy.on('proxyReq', (_proxyReq, req) => {
              started.set(req, Date.now())
              console.log(`[api] -> ${req.method} ${req.url} user=${req.headers['x-user-id'] || '-'}`)
            })
            proxy.on('proxyRes', (res, req) => {
              const ms = Date.now() - (started.get(req) ?? Date.now())
              console.log(`[api] <- ${req.method} ${req.url} ${res.statusCode} ${ms}ms`)
            })
            proxy.on('error', (err, req) => {
              console.log(`[api] !! ${req.method} ${req.url} ${err.message}`)
            })
          },
        },
```

- **Tests:** `npm run build` passes. With the backend running, `curl.exe -s http://localhost:5174/api/users/ghost -H "X-User-Id: ghost"` prints `[api] -> GET /api/users/ghost user=ghost` and `[api] <- GET /api/users/ghost 401 …ms`. This hook was tried against Vite 6.4.6 on 2026-12-20 and printed this format.
- **Commit:** `feat(frontend): log /api proxy traffic in Vite [TASK-M1-P1B-FIX-06]`

### TASK-M1-P1B-FIX-07: Explain a 401 in the chat

- **Objective:** if the backend rejects the user during a chat (for example the user was deleted, or the backend now opens a different database), the bubble says what happened and what to do.
- **Files:** modify `frontend/lvl2/src/api/http.ts` (export `currentUserId`), `frontend/lvl2/src/context/ChatContext.tsx`.
- **Changes:**

```tsx
function chatErrorText(err: unknown): string {
  if (!(err instanceof ApiError)) return 'Error: cannot reach the backend. Is the backend terminal running?';
  if (err.status === 401) {
    return `Error: the backend does not know user "${currentUserId()}". ` +
      'Log out and log in again. If it keeps happening, the backend may be using a different database (check SQLITE_PATH).';
  }
  return `Error: ${err.message}`;
}
// in sendMessage's catch block: content: chatErrorText(err)
```

- **Tests:** `npm run build` passes; text checked in manual test 3 (§6).
- **Commit:** `fix(frontend): explain chat 401 and recovery [TASK-M1-P1B-FIX-07]`

### TASK-M1-P1B-FIX-08: README: setup and integration

- **Objective:** a developer who follows the README gets a working chat, and understands how the three services, the accounts and the database fit together.
- **Files:** modify `AI-Harness/README.md`.
- **Changes:**
  1. **Remove** any mention of mock logins, temp-database accounts and `SEED_ADMIN_ID=user_001`.
  2. **Environment block** equal to `.env.example`: `SEED_ADMIN_ID=admin`, `KNOWLEDGE_ROOT=../Knowledge`, `SQLITE_PATH=backend/data/harness.db`, and the three URLs on `127.0.0.1`.
  3. **New "How the services connect"** section: the path browser → Vite `:5174` → backend `:8001` → AI service `:8002` → LLM (one line per hop, with the `.env` variable that sets each), plus the link to `docs/assets/phase-1b-fix-chat-datapath.svg`.
  4. **New "Accounts and sign-in"** section: the table of the four default accounts (id, role, what they can do); a note that **the default accounts need no password for now: sign-in uses the user id only and the password box is not checked yet**; the role comes from the database; add more users in the Admin tab (`POST /api/users`). Passwords are planned for a later phase.
  5. **New "Which database is used"**: `SQLITE_PATH` in `.env`, default `backend/data/harness.db`; the backend's first log line `event=db.initialized path=… seed_admin=…` shows the file in use; a variable set in the shell (`$env:SQLITE_PATH`) overrides `.env` for that terminal only. To start clean, stop the backend and delete the file.
  6. **Health and chat checks:** the two health URLs, plus a `curl` of `POST /api/chat` as `admin`.
  7. **Troubleshooting table:** the one in §6 below, symptom → hop → check.
- **Tests:** none (docs). Read it once against `.env.example` and §6.
- **Commit:** `docs(readme): explain accounts and integration [TASK-M1-P1B-FIX-08]`

---

## 6. Manual Verification: Three Terminals and the Browser

Uses the real `AI-Harness/.env` and `backend/data/harness.db`. Time: about 5 minutes. Run the tests in order.

### Setup

1. `AI-Harness/.env` has `SEED_ADMIN_ID=admin`, the three URLs on `127.0.0.1`, and `LLM_API_KEY` and `LLM_BASE_URL` filled in.
2. In each terminal, the environment variables `SQLITE_PATH` and `SEED_ADMIN_ID` are **empty**:
   - **Windows (PowerShell):** Run `echo $env:SQLITE_PATH` to check; if set, clear with `Remove-Item Env:SQLITE_PATH, Env:SEED_ADMIN_ID, Env:KNOWLEDGE_ROOT` or use a new terminal.
   - **macOS / Linux (Bash):** Run `echo $SQLITE_PATH` to check; if set, clear with `unset SQLITE_PATH SEED_ADMIN_ID KNOWLEDGE_ROOT` or use a new terminal.
   
   This is the shell override that caused the bug.
3. Ports 8001, 8002 and 5174 are free (stop old servers).
4. Open three terminals, each starting in `AI-Harness`.

**Terminal 1: Backend**

Windows (PowerShell):
```powershell
cd backend
..\.venv\Scripts\python.exe run_backend.py
```

macOS / Linux (Bash):
```bash
cd backend
../.venv/bin/python run_backend.py
```

Expected output:
```
INFO:     Uvicorn running on http://127.0.0.1:8001 (Press CTRL+C to quit)
… | INFO  | backend.db | event=db.initialized path=.../AI-Harness/backend/data/harness.db seed_admin=admin
… | INFO  | backend.users | event=user.seeded user=curator role=knowledge_curator workspace=…
… | INFO  | backend.users | event=user.seeded user=editor role=editor workspace=…
… | INFO  | backend.users | event=user.seeded user=viewer role=viewer workspace=…
INFO:     Application startup complete.
```

The three `user.seeded` lines appear only the first time. On later starts they are absent, because the rows exist. If your database was created earlier, `admin` already exists and is not listed. The `path=` must end with `backend/data/harness.db` (or `backend\data\harness.db` on Windows).

**Terminal 2: AI service**

Windows (PowerShell):
```powershell
cd AI
..\.venv\Scripts\python.exe run_ai.py
```

macOS / Linux (Bash):
```bash
cd AI
../.venv/bin/python run_ai.py
```

Expected output:
```
INFO:     Uvicorn running on http://127.0.0.1:8002 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

**Terminal 3: Frontend**

Windows (PowerShell):
```powershell
cd frontend\lvl2
npm run dev
```

macOS / Linux (Bash):
```bash
cd frontend/lvl2
npm run dev
```

Expected output:
```
  VITE v6.x.x  ready in … ms
  ➜  Local:   http://localhost:5174/
```

Open **http://localhost:5174** in your browser. If an old login is shown, log out.

### Test 1: Sign in as admin and send one prompt

1. On the login screen enter User ID `admin` and press Sign in. Leave the password box empty or type anything: it is not checked yet.
2. Open the **Admin** tab. The list shows `admin`, `curator`, `editor`, `viewer` with their roles.
3. In the prompt box send: `Remember this fictional fact: the codename of the Zephyr-9 harbour drone project is VELVET-ANCHOR-417. Reply only with 'Noted.'`

**Browser:** after step 1 you land on the Welcome page; the avatar shows `SA` (Seed Admin). After step 3 the view switches to Chat, your prompt appears, loading dots show for 1–3 s, then an assistant bubble shows `Noted.` (or very close).

**Terminal 3 (frontend):**
```
[api] -> GET /api/users/admin user=admin
[api] <- GET /api/users/admin 200 …ms
[api] -> POST /api/chat user=admin
[api] <- POST /api/chat 200 …ms
```

**Terminal 1 (backend):** the first pair is the sign-in; the second comes from the AI service checking the user; then the proxied chat.
```
… | INFO  | backend.users | event=user.viewed actor=admin user=admin
INFO:     127.0.0.1:… - "GET /api/users/admin HTTP/1.1" 200 OK
… | INFO  | backend.users | event=user.viewed actor=admin user=admin
INFO:     127.0.0.1:… - "GET /api/users/admin HTTP/1.1" 200 OK
… | INFO  | backend.ai_client | event=ai.chat.proxied user=admin session=<id> turns=1
INFO:     127.0.0.1:… - "POST /api/chat HTTP/1.1" 200 OK
```
The Admin tab adds `event=user.listed actor=admin count=4`.

**Terminal 2 (AI service):** `llm.client_created` appears only on the first chat after start.
```
… | INFO  | ai.chat | event=llm.client_created purpose=chat model=gpt-4o-mini base_url=…
… | INFO  | ai.chat | event=chat.session_created session=<id> owner=admin
… | INFO  | httpx… | HTTP Request: POST …/chat/completions "HTTP/1.1 200 OK"
… | INFO  | ai.chat | event=chat.turn session=<id> turn=1 messages=3
INFO:     127.0.0.1:… - "POST /ai/chat HTTP/1.1" 200 OK
```

**Pass if:** the answer appears, all three terminals show their lines with the **same** `<id>`, and the chat request takes under ~4 s on terminal 3 (before FIX-05 it was about 6 s).

### Test 2: Follow-up in the same session

1. In the same chat send: `What is the codename of the Zephyr-9 harbour drone project?`
2. Then: `Spell that codename backwards.`

**Browser:** the second answer contains **VELVET-ANCHOR-417**; the third is the codename reversed (`714-ROHCNA-TEVLEV`; small models sometimes get letters wrong, which is fine).

**Terminal 3:** two more `POST /api/chat user=admin` pairs, both `200`.
**Terminal 1:** `event=ai.chat.proxied user=admin session=<id> turns=2`, then `turns=3`.
**Terminal 2:** no new `chat.session_created`; `event=chat.turn session=<id> turn=2 messages=5`, then `turn=3 messages=7`.

**Pass if:** the follow-ups use the earlier answers, so the frontend sent back the `session_id`.

### Test 3: An unknown user is refused, with a clear reason, and the AI is not called

1. Log out. On the login screen enter User ID `ghost` and press Sign in.

**Browser:** you stay on the login screen with: `User "ghost" is not in the backend database. Use admin, curator, editor or viewer, or ask an admin to add it.`

**Terminal 3:**
```
[api] -> GET /api/users/ghost user=ghost
[api] <- GET /api/users/ghost 401 …ms
```

**Terminal 1:**
```
… | WARNING | backend.auth | event=auth.unknown_user user=ghost db=…\backend\data\harness.db hint=user is not in this database; add it in the Admin tab, or check SQLITE_PATH in .env and the shell environment
INFO:     127.0.0.1:… - "GET /api/users/ghost HTTP/1.1" 401 Unauthorized
```

**Terminal 2:** **no new lines.**

### Test 4: Sign in as editor and as viewer

1. Log out, sign in as `editor`, and send: `In one sentence, what does a wiki do?`
2. Log out, sign in as `viewer`, and send: `Say hello in three words.`

**Browser:** a header shows the user as Editor / Viewer. The **Admin** tab is hidden for both (the role comes from the database). Each gets an answer.
**Terminal 3:** `POST /api/chat user=editor` → `200`, then `user=viewer` → `200`.
**Terminal 1:** `event=ai.chat.proxied user=editor session=<id2> turns=1`, then `user=viewer session=<id3> turns=1`.
**Terminal 2:** `event=chat.session_created session=<id2> owner=editor` and `… owner=viewer`, each followed by `chat.turn … turn=1 messages=3`.

### If something does not match

| What you see | Broken hop | Check |
|---|---|---|
| Terminal 3 prints nothing after Send | step 1: browser | Hard refresh (Ctrl+F5). Check you are signed in. |
| Terminal 3: `[api] !! … connect ECONNREFUSED …` | step 2: Vite → backend | Terminal 1 running? Is `VITE_API_BASE_URL` the backend's port? Restart `npm run dev` after editing `.env`. |
| Sign-in says `not in the backend database` for `admin` | step 3: identity | Terminal 1's `db.initialized path=` must end with `backend/data/harness.db`. If it shows a temp path (`/tmp/...` or `%TEMP%...`), a shell variable overrides `.env`: clear `SQLITE_PATH` / `SEED_ADMIN_ID` and restart. |
| Terminal 1: `event=ai.unreachable`, bubble `Error: 503: AI service unreachable` | step 3: backend → AI | Terminal 2 running on the port in `AI_SERVICE_URL`? |
| Bubble `Error: 503: cannot verify user: backend unreachable` | step 4: AI → backend | Is `BACKEND_URL` the backend's port? |
| Terminal 2: `event=chat.failed … status=502` or `503` with an `LLM …` detail | step 5: AI → LLM | Check `LLM_API_KEY` and `LLM_BASE_URL`. Test with: **Windows:** `cd AI; ..\.venv\Scripts\python -m ai_service.llm.client` · **macOS/Linux:** `cd AI && ../.venv/bin/python -m ai_service.llm.client` |
| Works, but terminal 3 shows ~6000 ms | steps 3–4 on `localhost` | Change the three URLs in `.env` to `127.0.0.1`, restart terminals 1 and 2. |

---

## 7. Done When

- [ ] `cd backend; ..\.venv\Scripts\python.exe -m pytest -q` → `97 passed` (90 before, + 4 seed, + 1 log hint, + 2 config).
- [ ] `cd AI; ..\.venv\Scripts\python.exe -m pytest -q` → `64 passed, 6 deselected` (63 before, + 1).
- [ ] `cd frontend\lvl2; npm run build` passes, and `grep -rn "mocks/users\|authenticateUser" src` finds nothing.
- [ ] Manual tests 1–4 in §6 pass with the logs shown.
- [ ] Eight commits, one per task, each subject ≤ 72 characters and ending in `[TASK-M1-P1B-FIX-nn]`.
- [ ] `AI-Harness/.env` is not committed, and no key value appears in any commit, log excerpt or document.
