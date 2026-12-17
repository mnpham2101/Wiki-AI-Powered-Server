# Phase 1A — Backend Controller and UI Flows (no AI)

Plan: `serve-user-files-users-and-curation-through-backend-apis`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

---

## 1. Introduction

### What this phase does

Phase 1A builds the **controller and UI logic** of the backend (`AI-Harness/backend/app`, FastAPI :8001) and connects the
existing React screens to it. It contains **no AI code**: the backend never imports `ai`, `openai`, `langchain*` or
`chromadb` (enforced by the Phase 0 test `backend/tests/test_isolation.py`).

| Req | What the user can do | Proof |
|---|---|---|
| **M1-R01** | Upload a file, list / get / read its content, **replace** it (`PUT`, version + 1, old file moved to `archive/v<N>/`), delete it | Tests find the bytes in `Knowledge/User-Workspace/<user_id>/uploads/`; one `event=file.*` log line per action |
| **M1-R02** | `system_admin` / `workspace_admin` add or remove a user | Tests find the SQLite `users` row, `profile.json` and the workspace folders; removal deletes row and folder; `event=user.*` log lines |
| **M1-R03** | Owner sends a document to knowledge-curator review; a curator (not the uploader) accepts or rejects | After accept, `Knowledge/User-Workspace/<owner>/curation/<doc_id>/` holds **exactly 2 files** (`<filename>`, `review.json`) and `Knowledge/Core-KB/<filename>` + `registry.json` exist |
| **M1-R04** | Frontend and AI service reach users / files / curation **only** through `/api` wrappers | Service layer + routers + `deps.py`; `GET /api/files/{doc_id}/content` for the AI service; API reference (TASK-M1-P1A-10) |

### Inputs from other phases

| From | What | Used for |
|---|---|---|
| Phase 0 (P0-02) | `app/config.py` → `get_settings()` (`knowledge_root`, `sqlite_path`, `max_upload_mb`, `seed_admin_id`, …) | all services |
| Phase 0 (P0-03) | `.venv`, `backend/requirements.txt` (fastapi, python-multipart, pytest, httpx), `backend/pytest.ini`, `test_isolation.py` | tests |
| Phase 0 (P0-04) | `app/db.py` (`connect`, `init_db`, §3.5 schema, seed admin) | repositories |
| Phase 0 (P0-05) | `app/logging_setup.py` (`event=<area.action> key=value`) | log lines |
| Phase 0 (P0-06) | `app/main.py` (`create_app`, `app.state.db`), `run_backend.py` | routers are included here |
| Existing frontend | `MaterialsTab.tsx`, `UserTable.tsx`, `NotificationsView.tsx`, `AuthContext.tsx` (localStorage key `wiki-ai-auth-user`), Vite proxy `/api → :8001` | UI tasks |

Nothing from Phase 1B is needed. Phase 1A runs **in parallel with Phase 1B**.

### Outputs of this phase

| Output | Used by |
|---|---|
| `GET /api/files/{doc_id}/content` (owner, or AI service acting for the owner) | P4 `AI/ai/backend_client.py` |
| `files` service + `documents` rows with `version`, `status` | P4 (`approve-embedding` sets `status`), P6 (UC-1 / UC-2) |
| `app/deps.py` (`current_user`, `require_roles`, `get_db`, `get_app_settings`) and `app/errors.py` | P1B, P4, P6 backend routes |
| `tests/conftest.py` fixtures (`env`, `app`, `client`, `add_user`) and `tests/helpers.py` | all later backend tests |
| `frontend/lvl2/src/api/http.ts` (X-User-Id) + `files.ts`, `users.ts`, `curation.ts` | P1B / P6 add `chat.ts`, `ask.ts` next to them |
| Folders `Knowledge/User-Workspace/<user_id>/…`, `Knowledge/Core-KB/registry.json` | P4 (embedding owner/core), P6 |

### High Level Architecture design

![Backend Architecture Overview](../../../assets/backend-architecture-overview.svg)

### Data flow and major API calls

![Phase 1A data flow and API calls](../../../assets/phase-1a-flow.svg)

### Subphases

| Subphase | Tasks | Order | Req |
|---|---|---|---|
| **1A.1 Foundation** | P1A-01 identity + role guard + errors + test fixtures · P1A-02 workspace path helpers | parallel with each other | M1-R04 |
| **1A.2 Users** | P1A-03 users service → P1A-04 users API | sequential | M1-R02 |
| **1A.3 Files** | P1A-05 files service → P1A-06 files API | sequential | M1-R01 |
| **1A.4 Curation** | P1A-07 curation service → P1A-08 curation API | sequential, after 1A.3 | M1-R03 |
| **1A.5 Integration & docs** | P1A-09 end-to-end flow test · P1A-10 API reference | parallel with each other, after 1A.2–1A.4 | M1-R04 |
| **1A.6 Frontend** | P1A-11 API client → (P1A-12 → P1A-13 → P1A-15) ‖ P1A-14 | P1A-12/13/15 edit `MaterialsTab.tsx` → sequential | M1-R01..R04 |

**Parallelism**

- 1A.1: P1A-01 ‖ P1A-02.
- After 1A.1: **1A.2 ‖ 1A.3** (different packages; each adds one `include_router` line to `main.py` — the second one to merge rebases a one-line adjacent change).
- 1A.4 needs 1A.3 (it calls `files.service.get_owned`).
- **1A.6 runs in parallel with the whole backend** — the client layer is written against the Phase 0 §3.3 contract plus the extensions in §2 below; only the manual verification of P1A-12…15 needs the backend running.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P1A-01 | Identity header, role guard, error mapping, test fixtures | M1-R04 | BE-05 §5.1, §5.2 (API isolation), CORE-08 |
| TASK-M1-P1A-02 | Workspace path helpers | M1-R01, M1-R02 | BE-05 §5.2, CORE-08 |
| TASK-M1-P1A-03 | Users service (row + profile.json + folders) | M1-R02 | BE-05 §5.1 (role assignment), §5.3, CORE-08 |
| TASK-M1-P1A-04 | Users API | M1-R02, M1-R04 | BE-05 §5.3, FE-06.5 |
| TASK-M1-P1A-05 | Files service (upload, view, replace, delete) | M1-R01 | BE-05 §5.2, §5.4 (upload rights), AI-16 (file versions), AI-17 (formats) |
| TASK-M1-P1A-06 | Files API incl. content endpoint for AI | M1-R01, M1-R04 | BE-05 §5.2, FE-06.1 |
| TASK-M1-P1A-07 | Curation service (2-file review folder, Core-KB copy) | M1-R03 | Overall "Document Promotion Flow" 1, 3, 6, 7 (simplified), BE-05 §5.4/§5.5.2, AI-23.7 (metadata-only) |
| TASK-M1-P1A-08 | Curation API | M1-R03, M1-R04 | BE-05 §5.4, AI-23.7 |
| TASK-M1-P1A-09 | Phase 1A end-to-end API flow test | M1-R01..R04 | CORE-08 |
| TASK-M1-P1A-10 | Backend API reference and run guide | M1-R04 | BE-17 |
| TASK-M1-P1A-11 | Frontend API client layer | M1-R04 | FE-13 (replace mocks), CORE-10 |
| TASK-M1-P1A-12 | MaterialsTab list / upload / view / delete via API | M1-R01 | FE-06.1, FE-08 |
| TASK-M1-P1A-13 | MaterialsTab Replace button | M1-R01 | FE-06.1, AI-16 |
| TASK-M1-P1A-14 | UserTable add / remove via API | M1-R02 | FE-06.5, FE-08, BE-05 §5.1 |
| TASK-M1-P1A-15 | Curation panel + Request review button | M1-R03 | FE-06.4 (curator notifications), AI-23.7, FE-08 |
| TASK-M1-P1A-16 | Replace stores the new versioned filename, archives the old version (E16) | M1-R01 | AI-16 |
| TASK-M1-P1A-17 | Review request defaults `core_version` to `doc_version`; snapshot keeps its filename (E14) | M1-R03 | AI-23.7 |
| TASK-M1-P1A-18 | MaterialsTab shows `doc_version`; Request review asks for a version only if the filename has none | M1-R01, M1-R03 | FE-06.1 |
| TASK-M1-P1A-19 | Document versioned replace and review default in README and this plan | M1-R01, M1-R03 | BE-17 |

Out of scope (later phases / milestones): `approve-embedding` (P4), chat proxy (P1B), Document Browser (FE-04) on real
Core-KB data, AI relevance classifier `classify_upload_relevance` (AI-23.7 automatic trigger — here the owner triggers review
manually), second-approver flow, Core-KB version history (AI-16.3), JWT (BE-05 §5.6), user deactivation / role change.

---

## 2. Contract extensions (additive to Phase 0 §3)

Nothing from Phase 0 is renamed. These additions are needed to make Phase 1A concrete:

| # | Extension | Why |
|---|---|---|
| E1 | `UserOut = {user_id, display_name, role, workspace_path, created_at}` (Phase 0 says only "profile"). `profile.json` = `UserOut` + `created_by`. | Frontend + tests need an exact shape |
| E2 | `CurationOut` gains `created_at`, `reviewed_at` (strings / `null`) and `core_version`, `core_filename` (E14). | Curator panel shows when review was requested and which Core-KB version it creates |
| E3 | New file `Knowledge/User-Workspace/<owner>/curation/<doc_id>/review.json` = `{doc_id, owner_id, filename, version, core_version, core_filename, decision:"pending"\|"accepted"\|"rejected", reviewer_id, reason, core_path, requested_at, reviewed_at}`. The snapshot `<filename>` is copied **when review is requested**, so the reviewed version is frozen even if the owner replaces the file later. | M1-R03 "2 files" |
| E4 | New file `Knowledge/Core-KB/registry.json` = `{"documents":[{filename, base_name, core_version, current, core_path, source_doc_id, source_owner_id, source_filename, file_version, accepted_by, accepted_at}]}`; one entry per Core-KB **filename**. Accepting a new `core_version` of the same `base_name` adds a new file + entry with `current: true` and sets `current: false` on the older entries (older files stay). Re-accepting the same filename replaces that file and entry. | Version-named Core-KB files (D3); AI-16 full history is later |
| E14 | **Core-KB version (D3).** `POST /api/files/{doc_id}/curation` takes JSON `{"core_version": "<digits[.digits]*>"}` (≤ 20 chars, e.g. `11.12`), stored in new column `curation_requests.core_version`. Core-KB filename = `<base>_v<core_version><ext>`, where `<base>` is the stem without a trailing `_v<digits[.digits]*>` (so `3gpp_mac_layer.pdf` and `3gpp_mac_layer_v11.11.pdf` both give base `3gpp_mac_layer`; with `11.12` → `3gpp_mac_layer_v11.12.pdf`). The backend trusts the given version; it does not compare it with older ones. **Amended (P1A-17):** the body is optional; `core_version` defaults to the document's `doc_version`; 400 if neither exists or a given value differs from `doc_version`; 422 if malformed. The curation snapshot keeps the filename it had at request time (new column `curation_requests.filename`), so a later replace does not affect a pending review. | User decision: version appended as filename postfix |
| E15 | **Curator reads the document (D1).** `GET /api/curation/{doc_id}/content` — `knowledge_curator` only — returns the frozen snapshot bytes with headers `X-Doc-Version`, `X-Core-Version`, `X-Content-Type-Options: nosniff`; log `event=curation.content_read`. `GET /api/curation` stays metadata-only. | User decision: curator opens the whole document |
| E5 | `GET /api/files/{doc_id}/content` adds response header `X-Doc-Version: <version>`. | AI service can log/verify which version it embeds |
| E6 | Logger `backend.auth` with `event=auth.denied` / `event=auth.unknown_user`. | Role refusals are visible in the log |
| E7 | Errors: body `{"detail": str}`. 400 invalid user id / filename / extension change on replace / removing yourself / empty file; 409 duplicate user, duplicate filename for the same owner (use `PUT`), review already pending, review already decided; 413 file above `MAX_UPLOAD_SIZE_MB`; 422 Pydantic validation (e.g. unknown role). | Deterministic tests |
| E8 | Allowed upload extensions: `.md .txt .pdf .html .svg` (what Phase 2 parsers read). User id `test-docs` is **reserved** (it is the test-data folder). | Avoids collisions |
| E9 | `documents.path` and `users.workspace_path` hold **display paths** relative to the parent of `KNOWLEDGE_ROOT` (e.g. `Knowledge/User-Workspace/alice/uploads/policy.md`). Code never reads them to find files — real locations are always derived from `KNOWLEDGE_ROOT` + ids. (The P0 seed admin row stores an absolute path; harmless.) | Same strings in DB, API and logs |
| E10 | Role rules beyond the matrix: `workspace_admin` may create/remove only `editor` and `viewer`; only `system_admin` creates/removes `system_admin`, `workspace_admin`, `knowledge_curator` (BE-05 §5.1). Nobody removes themselves. Only `knowledge_curator` accepts/rejects (Phase 0 §3.3; BE-05's "system_admin as second approver" is deferred). | BE-05 §5.1 / §5.3 |
| E11 | Replace keeps the stored filename (`uploads/<original filename>`) for **unversioned** documents; the new file must have the same extension. Versioned documents follow E16. | Stable path for P4/P6 |
| E12 | Delete removes `uploads/<filename>` and `archive/v*/<filename>`; it keeps `curation/<doc_id>/` as an audit record and any Core-KB copy. Removing a user deletes the whole workspace folder; SQLite cascades `documents` and `curation_requests`; Core-KB copies stay. | Transparency + simple rules |
| E13 | **AI service authentication (M1):** the AI service calls `GET /api/files/{doc_id}/content` with `X-User-Id: <owner_id>` (the owner id it received in `POST /ai/documents/embed`). The backend treats it exactly like the owner. Trust is "localhost only" in M1; a service token / JWT is BE-05 §5.6 (later). | M1-R04 |
| E16 | **Versioned filenames.** A filename is versioned when its stem ends in `_v<digits(.digits)*>` (base + version). `documents` gains `doc_version` (nullable; `DocumentOut.doc_version`); `version` stays the revision counter. One document per (base name, extension) per owner: `POST` of `X_v2.pdf` while `X_v1.pdf` exists → 409 "use PUT". `PUT` on a versioned document needs `<same base>_v<higher version><same ext>` (400 wrong name, 409 not newer; numeric per part, `1.10` > `1.9`); the new bytes are stored under the **new** name, `doc_id` is kept, the old file moves to `archive/v<old doc_version>/<old filename>`. An unversioned document keeps E11 unless the new name is `<its stem>_v<ver><ext>`, which makes it versioned. Delete removes every archived version of the base. | D4 |

---

## 3. Conventions for every task

- **Package layout** (Phase 0 §3.1): `backend/app/{errors.py, deps.py, workspace.py}`, `backend/app/users/`, `backend/app/files/`,
  `backend/app/curation/` — each module has `__init__.py`, `repo.py` (plain `sqlite3` SQL), `service.py` (rules, files on disk,
  logs), `schemas.py` (Pydantic), `routes.py` (FastAPI router). Services never import FastAPI; they raise `app.errors.*`.
- **Tests** live in `backend/tests/` (Phase 0 note). Use the fixtures of TASK-M1-P1A-01. Each test gets its own
  `tmp_path` for `KNOWLEDGE_ROOT` and `SQLITE_PATH`. Mock documents come from
  `Knowledge/User-Workspace/test-docs/p1a/` and `Knowledge/User-Workspace/test-docs/test-assets/p1a/` (read-only; tests upload their
  bytes into the tmp workspace through the API or the service).
- **Run tests** (PowerShell, from `AI-Harness/`):
  ```powershell
  Push-Location backend; ..\.venv\Scripts\python -m pytest tests\<file>.py -v; Pop-Location
  ```
  Full suite: `Push-Location backend; ..\.venv\Scripts\python -m pytest -v; Pop-Location`. Add `-o log_cli=true --log-cli-level=INFO` to see the log lines live.
- **caplog gotcha:** `create_app()` calls `setup_logging(force=True)`, which removes root handlers. Always build the app in a
  **fixture** (setup phase), never inside the test body, or `caplog` misses the records.
- **Commits:** subject as given per task, body + `Co-Authored-By` trailer per `CLAUDE.md`. One task = one commit.
- **Mock documents** (created with this plan):

| Path (repo root) | Distinctive details |
|---|---|
| `Knowledge/User-Workspace/test-docs/p1a/travel-policy-v1.md` | `Version 1.0`, `TRV-2026-A`, `42 EUR`, `120 EUR`, `Team Lead`, ext `2231` |
| `Knowledge/User-Workspace/test-docs/p1a/travel-policy-v2.md` | `Version 2.0`, `TRV-2026-B`, `57 EUR`, `145 EUR`, `Finance Partner`, ext `3390` |
| `Knowledge/User-Workspace/test-docs/p1a/lab-safety-handbook.md` | `Revision R7`, `SAF-R7-0912`, `3 people`, `18 litres`, ext `4417` |
| `Knowledge/User-Workspace/test-docs/p1a/meeting-notes.txt` | `D-118`, `A-77` |
| `Knowledge/User-Workspace/test-docs/p1a/README.md` | index of the above |
| `Knowledge/User-Workspace/test-docs/test-assets/p1a/upload-replace-flow.svg` | `<title>Upload and replace flow</title>`, `DGM-P1A-0042` |

---

## 4. Tasks

### TASK-M1-P1A-01 — Identity header, role guard, error mapping and test fixtures

- **Objective:** every backend request resolves `X-User-Id` to a SQLite user and can demand a role; domain errors map to HTTP codes.
- **Files:** create `backend/app/errors.py`, `backend/app/deps.py`, `backend/tests/conftest.py`, `backend/tests/helpers.py`, `backend/tests/test_deps.py`; modify `backend/app/main.py`.
- **Changes:**

```python
# backend/app/errors.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class BadRequest(AppError):
    status_code = 400


class Unauthorized(AppError):
    status_code = 401


class Forbidden(AppError):
    status_code = 403


class NotFound(AppError):
    status_code = 404


class Conflict(AppError):
    status_code = 409


class TooLarge(AppError):
    status_code = 413


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
```

```python
# backend/app/deps.py
import logging
import sqlite3

from fastapi import Depends, Header, Request

from app.config import BackendSettings
from app.errors import Forbidden, Unauthorized

log = logging.getLogger("backend.auth")

ROLES = ("system_admin", "knowledge_curator", "workspace_admin", "editor", "viewer")
ADMIN_ROLES = ("system_admin", "workspace_admin")


def get_db(request: Request) -> sqlite3.Connection:
    return request.app.state.db


def get_app_settings(request: Request) -> BackendSettings:
    return request.app.state.settings


def current_user(
    x_user_id: str | None = Header(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    if not x_user_id:
        raise Unauthorized("missing X-User-Id header")
    row = db.execute("SELECT * FROM users WHERE user_id = ?", (x_user_id,)).fetchone()
    if row is None:
        log.warning("event=auth.unknown_user user=%s", x_user_id)
        raise Unauthorized("unknown user")
    return dict(row)


def require_roles(*roles: str):
    def _guard(request: Request, user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            log.warning(
                "event=auth.denied user=%s role=%s need=%s path=%s",
                user["user_id"], user["role"], ",".join(roles), request.url.path,
            )
            raise Forbidden(f"role {user['role']} is not allowed here")
        return user
    return _guard
```

```python
# backend/app/main.py — inside create_app(), after app.state.db / init_db
from app.errors import register_error_handlers
...
    app.state.settings = s
    register_error_handlers(app)
```

```python
# backend/tests/helpers.py
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]          # Wiki-AI-Power-Server/
P1A_DOCS = REPO_ROOT / "Knowledge" / "User-Workspace" / "test-docs" / "p1a"
P1A_ASSETS = REPO_ROOT / "Knowledge" / "User-Workspace" / "test-docs" / "test-assets" / "p1a"


def hdr(user_id: str) -> dict:
    return {"X-User-Id": user_id}


def doc_bytes(name: str) -> bytes:
    path = P1A_DOCS / name
    return (path if path.exists() else P1A_ASSETS / name).read_bytes()
```

```python
# backend/tests/conftest.py
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def env(tmp_path, monkeypatch):
    knowledge = tmp_path / "Knowledge"
    db_path = tmp_path / "harness.db"
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(knowledge))
    monkeypatch.setenv("SQLITE_PATH", str(db_path))
    monkeypatch.setenv("SEED_ADMIN_ID", "admin")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    return SimpleNamespace(knowledge=knowledge, db_path=db_path)


@pytest.fixture
def app(env):
    from app.main import create_app
    application = create_app()
    yield application
    application.state.db.close()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def db(app):
    return app.state.db


@pytest.fixture
def add_user(app, env):
    """Insert a user directly (bypasses the users service, so files/curation tests stay independent)."""
    def _add(user_id: str, role: str = "editor") -> dict:
        ws = env.knowledge / "User-Workspace" / user_id
        for sub in ("uploads", "archive", "curation"):
            (ws / sub).mkdir(parents=True, exist_ok=True)
        row = (user_id, user_id.title(), role, f"Knowledge/User-Workspace/{user_id}",
               datetime.now(timezone.utc).isoformat())
        app.state.db.execute("INSERT INTO users VALUES (?,?,?,?,?)", row)
        app.state.db.commit()
        return {"user_id": user_id, "role": role, "display_name": user_id.title()}
    return _add
```

- **Tests** (`backend/tests/test_deps.py`):

```python
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.deps import current_user, require_roles
from app.errors import Conflict
from tests.helpers import hdr


@pytest.fixture
def probe(app):
    @app.get("/api/_probe/me")
    def me(user: dict = Depends(current_user)):
        return {"user_id": user["user_id"], "role": user["role"]}

    @app.get("/api/_probe/admin")
    def admin_only(user: dict = Depends(require_roles("system_admin"))):
        return {"ok": True}

    @app.get("/api/_probe/conflict")
    def conflict():
        raise Conflict("already there")

    return TestClient(app)


def test_missing_header_is_401(probe):
    r = probe.get("/api/_probe/me")
    assert r.status_code == 401
    assert r.json() == {"detail": "missing X-User-Id header"}


def test_unknown_user_is_401_and_logged(probe, caplog):
    caplog.set_level("INFO")
    assert probe.get("/api/_probe/me", headers=hdr("ghost")).status_code == 401
    assert "event=auth.unknown_user user=ghost" in caplog.text


def test_seed_admin_resolves(probe):
    assert probe.get("/api/_probe/me", headers=hdr("admin")).json() == {"user_id": "admin", "role": "system_admin"}


def test_wrong_role_is_403_and_logged(probe, add_user, caplog):
    caplog.set_level("INFO")
    add_user("bob", "editor")
    r = probe.get("/api/_probe/admin", headers=hdr("bob"))
    assert r.status_code == 403
    assert "event=auth.denied user=bob role=editor need=system_admin path=/api/_probe/admin" in caplog.text


def test_app_error_maps_to_status(probe):
    r = probe.get("/api/_probe/conflict")
    assert (r.status_code, r.json()) == (409, {"detail": "already there"})
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_deps.py -v; Pop-Location` → `5 passed`.
- **Expected log:**
```
… | WARNING | backend.auth | event=auth.unknown_user user=ghost
… | WARNING | backend.auth | event=auth.denied user=bob role=editor need=system_admin path=/api/_probe/admin
```
- **Dependencies:** Phase 0 complete · **Parallel:** yes (with P1A-02)
- **Commit:** `feat(auth): add X-User-Id guard and error handlers [TASK-M1-P1A-01]`

---

### TASK-M1-P1A-02 — Workspace path helpers

- **Objective:** one module that knows every folder/file location under `KNOWLEDGE_ROOT` and validates ids and filenames.
- **Files:** create `backend/app/workspace.py`, `backend/tests/test_workspace.py`.
- **Changes:**

```python
# backend/app/workspace.py
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.errors import BadRequest

USER_ID_RE = re.compile(r"^[a-z0-9_-]{3,40}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,120}$")
ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf", ".html", ".svg"}
RESERVED_IDS = {"test-docs"}
USER_SUBDIRS = ("uploads", "archive", "curation")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_user_id(user_id: str) -> str:
    if not USER_ID_RE.match(user_id or "") or user_id in RESERVED_IDS:
        raise BadRequest(f"invalid user_id {user_id!r}: use 3-40 chars a-z 0-9 _ -")
    return user_id


def safe_filename(name: str) -> str:
    base = Path(name or "").name
    if not FILENAME_RE.match(base):
        raise BadRequest(f"invalid filename {name!r}")
    if Path(base).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise BadRequest(f"file type not allowed: {base} (allowed: {sorted(ALLOWED_EXTENSIONS)})")
    return base


def user_dir(root: Path, user_id: str) -> Path:
    return root / "User-Workspace" / validate_user_id(user_id)


def uploads_dir(root: Path, user_id: str) -> Path:
    return user_dir(root, user_id) / "uploads"


def archive_dir(root: Path, user_id: str, version: int) -> Path:
    return user_dir(root, user_id) / "archive" / f"v{version}"


def curation_dir(root: Path, user_id: str, doc_id: str) -> Path:
    return user_dir(root, user_id) / "curation" / doc_id


def core_kb_dir(root: Path) -> Path:
    return root / "Core-KB"


def ensure_user_dirs(root: Path, user_id: str) -> Path:
    base = user_dir(root, user_id)
    for sub in USER_SUBDIRS:
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def remove_user_dir(root: Path, user_id: str) -> bool:
    base = user_dir(root, user_id)
    if not base.exists():
        return False
    shutil.rmtree(base)
    return True


def display_path(root: Path, path: Path) -> str:
    """Path shown in DB, API and logs, e.g. Knowledge/User-Workspace/alice/uploads/a.md."""
    return path.resolve().relative_to(root.resolve().parent).as_posix()


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
```

- **Tests** (`backend/tests/test_workspace.py`):

```python
import pytest

from app import workspace as ws
from app.errors import BadRequest


def test_ensure_user_dirs_creates_three_plain_folders(tmp_path):
    root = tmp_path / "Knowledge"
    base = ws.ensure_user_dirs(root, "alice")
    assert base == root / "User-Workspace" / "alice"
    assert sorted(p.name for p in base.iterdir()) == ["archive", "curation", "uploads"]


def test_paths_are_derived_from_root_and_ids(tmp_path):
    root = tmp_path / "Knowledge"
    assert ws.archive_dir(root, "alice", 3) == root / "User-Workspace" / "alice" / "archive" / "v3"
    assert ws.curation_dir(root, "alice", "abc123") == root / "User-Workspace" / "alice" / "curation" / "abc123"
    assert ws.core_kb_dir(root) == root / "Core-KB"


def test_display_path_starts_at_knowledge(tmp_path):
    root = tmp_path / "Knowledge"
    p = ws.uploads_dir(root, "alice") / "a.md"
    assert ws.display_path(root, p) == "Knowledge/User-Workspace/alice/uploads/a.md"


@pytest.mark.parametrize("bad", ["Al", "Alice", "a b c", "../x", "test-docs", "x" * 41])
def test_invalid_user_ids_rejected(bad):
    with pytest.raises(BadRequest):
        ws.validate_user_id(bad)


def test_safe_filename_strips_folders_and_checks_type():
    assert ws.safe_filename("C:\\tmp\\..\\policy.md") == "policy.md"
    assert ws.safe_filename("notes/meeting-notes.txt") == "meeting-notes.txt"
    for bad in ["", ".env", "run.exe", "../../etc/passwd"]:
        with pytest.raises(BadRequest):
            ws.safe_filename(bad)


def test_remove_user_dir(tmp_path):
    root = tmp_path / "Knowledge"
    ws.ensure_user_dirs(root, "alice")
    assert ws.remove_user_dir(root, "alice") is True
    assert not (root / "User-Workspace" / "alice").exists()
    assert ws.remove_user_dir(root, "alice") is False
```

  > `Path("C:\\tmp\\..\\policy.md").name` is `policy.md` on Windows; on POSIX the backslashes stay in the name and `FILENAME_RE` rejects it. The test runs on Windows (project platform); if CI is Linux, replace that line with `"tmp/../policy.md"`.

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_workspace.py -v; Pop-Location` → `11 passed` (6 parametrized cases included).
- **Expected log:** none (pure helpers).
- **Dependencies:** P1A-01 only for `app/errors.py` — to keep the two parallel, P1A-02 may be merged after P1A-01; the import is the only overlap · **Parallel:** yes (with P1A-01; merge P1A-01 first)
- **Commit:** `feat(workspace): add user workspace path helpers [TASK-M1-P1A-02]`

---

### TASK-M1-P1A-03 — Users service (row + profile.json + folders)

- **Objective:** create, list, get and remove users with BE-05 role rules; creation writes the SQLite row, `profile.json` and the workspace folders; removal deletes row and folder; each action logs one line.
- **Files:** create `backend/app/users/__init__.py`, `backend/app/users/repo.py`, `backend/app/users/service.py`, `backend/tests/test_users_service.py`.
- **Changes:**

```python
# backend/app/users/repo.py
import sqlite3


def insert(conn: sqlite3.Connection, user: dict) -> None:
    conn.execute(
        "INSERT INTO users (user_id, display_name, role, workspace_path, created_at) "
        "VALUES (:user_id, :display_name, :role, :workspace_path, :created_at)",
        user,
    )
    conn.commit()


def get(conn: sqlite3.Connection, user_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_all(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY created_at, user_id")]


def delete(conn: sqlite3.Connection, user_id: str) -> None:
    conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    conn.commit()
```

```python
# backend/app/users/service.py
import logging
import sqlite3
from pathlib import Path

from app.deps import ADMIN_ROLES, ROLES
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.users import repo
from app.workspace import display_path, ensure_user_dirs, now_iso, remove_user_dir, validate_user_id, write_json

log = logging.getLogger("backend.users")
PRIVILEGED_ROLES = {"system_admin", "workspace_admin", "knowledge_curator"}


def _check_admin_may_manage(actor: dict, target_role: str) -> None:
    if actor["role"] not in ADMIN_ROLES:
        raise Forbidden("only system_admin or workspace_admin manage users")
    if target_role in PRIVILEGED_ROLES and actor["role"] != "system_admin":
        raise Forbidden(f"only system_admin can manage role {target_role}")


def create_user(conn: sqlite3.Connection, root: Path, actor: dict,
                user_id: str, display_name: str, role: str) -> dict:
    validate_user_id(user_id)
    if role not in ROLES:
        raise BadRequest(f"unknown role {role}")
    _check_admin_may_manage(actor, role)
    if repo.get(conn, user_id):
        raise Conflict(f"user {user_id} already exists")
    base = ensure_user_dirs(root, user_id)
    profile = {
        "user_id": user_id,
        "display_name": display_name.strip(),
        "role": role,
        "workspace_path": display_path(root, base),
        "created_at": now_iso(),
    }
    repo.insert(conn, profile)
    write_json(base / "profile.json", {**profile, "created_by": actor["user_id"]})
    log.info("event=user.created actor=%s user=%s role=%s workspace=%s",
             actor["user_id"], user_id, role, profile["workspace_path"])
    return profile


def list_users(conn: sqlite3.Connection, actor: dict) -> list[dict]:
    if actor["role"] not in ADMIN_ROLES:
        raise Forbidden("only admins list users")
    users = repo.list_all(conn)
    log.info("event=user.listed actor=%s count=%d", actor["user_id"], len(users))
    return users


def get_user(conn: sqlite3.Connection, actor: dict, user_id: str) -> dict:
    if actor["user_id"] != user_id and actor["role"] not in ADMIN_ROLES:
        raise Forbidden("you can only view your own profile")
    user = repo.get(conn, user_id)
    if user is None:
        raise NotFound(f"user {user_id} not found")
    log.info("event=user.viewed actor=%s user=%s", actor["user_id"], user_id)
    return user


def delete_user(conn: sqlite3.Connection, root: Path, actor: dict, user_id: str) -> None:
    if user_id == actor["user_id"]:
        raise BadRequest("you cannot remove yourself")
    target = repo.get(conn, user_id)
    if target is None:
        _check_admin_may_manage(actor, "viewer")
        raise NotFound(f"user {user_id} not found")
    _check_admin_may_manage(actor, target["role"])
    repo.delete(conn, user_id)                      # documents + curation rows cascade
    removed = remove_user_dir(root, user_id)
    log.info("event=user.deleted actor=%s user=%s role=%s folder_removed=%s",
             actor["user_id"], user_id, target["role"], removed)
```

- **Tests** (`backend/tests/test_users_service.py`; uses `db`, `env` fixtures, no HTTP):

```python
import json

import pytest

from app.errors import BadRequest, Conflict, Forbidden
from app.users import service

ADMIN = {"user_id": "admin", "role": "system_admin"}
WS_ADMIN = {"user_id": "wsa", "role": "workspace_admin"}


def test_create_user_writes_row_profile_and_folders(db, env, caplog):
    caplog.set_level("INFO")
    out = service.create_user(db, env.knowledge, ADMIN, "alice", "Alice Nguyen", "editor")
    row = db.execute("SELECT * FROM users WHERE user_id='alice'").fetchone()
    assert (row["display_name"], row["role"]) == ("Alice Nguyen", "editor")
    base = env.knowledge / "User-Workspace" / "alice"
    profile = json.loads((base / "profile.json").read_text(encoding="utf-8"))
    assert profile == {**out, "created_by": "admin"}
    assert profile["workspace_path"] == "Knowledge/User-Workspace/alice"
    assert sorted(p.name for p in base.iterdir()) == ["archive", "curation", "profile.json", "uploads"]
    assert "event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice" in caplog.text


def test_workspace_admin_cannot_create_privileged_roles(db, env):
    for role in ("knowledge_curator", "workspace_admin", "system_admin"):
        with pytest.raises(Forbidden):
            service.create_user(db, env.knowledge, WS_ADMIN, "carol", "Carol", role)
    assert service.create_user(db, env.knowledge, WS_ADMIN, "dave", "Dave", "viewer")["role"] == "viewer"


def test_editor_cannot_create_users(db, env):
    with pytest.raises(Forbidden):
        service.create_user(db, env.knowledge, {"user_id": "bob", "role": "editor"}, "eve", "Eve", "viewer")


def test_duplicate_and_invalid_ids(db, env):
    service.create_user(db, env.knowledge, ADMIN, "alice", "Alice", "editor")
    with pytest.raises(Conflict):
        service.create_user(db, env.knowledge, ADMIN, "alice", "Alice 2", "editor")
    with pytest.raises(BadRequest):
        service.create_user(db, env.knowledge, ADMIN, "test-docs", "Reserved", "editor")


def test_delete_user_removes_row_and_folder(db, env, caplog):
    caplog.set_level("INFO")
    service.create_user(db, env.knowledge, ADMIN, "alice", "Alice", "editor")
    service.delete_user(db, env.knowledge, ADMIN, "alice")
    assert db.execute("SELECT COUNT(*) FROM users WHERE user_id='alice'").fetchone()[0] == 0
    assert not (env.knowledge / "User-Workspace" / "alice").exists()
    assert "event=user.deleted actor=admin user=alice role=editor folder_removed=True" in caplog.text


def test_workspace_admin_cannot_remove_curator_and_nobody_removes_self(db, env):
    service.create_user(db, env.knowledge, ADMIN, "carol", "Carol", "knowledge_curator")
    with pytest.raises(Forbidden):
        service.delete_user(db, env.knowledge, WS_ADMIN, "carol")
    with pytest.raises(BadRequest):
        service.delete_user(db, env.knowledge, ADMIN, "admin")
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_users_service.py -v; Pop-Location` → `6 passed`.
- **Expected log:**
```
… | INFO  | backend.users | event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice
… | INFO  | backend.users | event=user.deleted actor=admin user=alice role=editor folder_removed=True
```
- **Dependencies:** P1A-01, P1A-02 · **Parallel:** yes (with P1A-05)
- **Commit:** `feat(users): add user service with profile folders [TASK-M1-P1A-03]`

---

### TASK-M1-P1A-04 — Users API

- **Objective:** expose the users service as `POST/GET/DELETE /api/users` (Phase 0 §3.3).
- **Files:** create `backend/app/users/schemas.py`, `backend/app/users/routes.py`, `backend/tests/test_users_api.py`; modify `backend/app/main.py` (one `include_router` line).
- **Changes:**

```python
# backend/app/users/schemas.py
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["system_admin", "knowledge_curator", "workspace_admin", "editor", "viewer"]


class UserCreate(BaseModel):
    user_id: str
    display_name: str = Field(min_length=1, max_length=80)
    role: Role = "viewer"


class UserOut(BaseModel):
    user_id: str
    display_name: str
    role: Role
    workspace_path: str
    created_at: str
```

```python
# backend/app/users/routes.py
from fastapi import APIRouter, Depends, Response

from app.deps import ADMIN_ROLES, current_user, get_app_settings, get_db, require_roles
from app.users import service
from app.users.schemas import UserCreate, UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", status_code=201, response_model=UserOut)
def create_user(body: UserCreate, actor=Depends(require_roles(*ADMIN_ROLES)),
                db=Depends(get_db), s=Depends(get_app_settings)):
    return service.create_user(db, s.knowledge_root, actor, body.user_id, body.display_name, body.role)


@router.get("", response_model=list[UserOut])
def list_users(actor=Depends(require_roles(*ADMIN_ROLES)), db=Depends(get_db)):
    return service.list_users(db, actor)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: str, actor=Depends(current_user), db=Depends(get_db)):
    return service.get_user(db, actor, user_id)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: str, actor=Depends(require_roles(*ADMIN_ROLES)),
                db=Depends(get_db), s=Depends(get_app_settings)):
    service.delete_user(db, s.knowledge_root, actor, user_id)
    return Response(status_code=204)
```

```python
# backend/app/main.py — inside create_app()
from app.users.routes import router as users_router
...
    app.include_router(users_router)
```

- **Tests** (`backend/tests/test_users_api.py`):

```python
import json
import sqlite3

from tests.helpers import hdr


def test_admin_adds_user_profile_stored_on_server(client, env, caplog):
    caplog.set_level("INFO")
    r = client.post("/api/users", headers=hdr("admin"),
                    json={"user_id": "alice", "display_name": "Alice Nguyen", "role": "editor"})
    assert r.status_code == 201
    assert r.json()["workspace_path"] == "Knowledge/User-Workspace/alice"
    with sqlite3.connect(env.db_path) as fresh:                      # read back from the .db file itself
        assert fresh.execute("SELECT role FROM users WHERE user_id='alice'").fetchone() == ("editor",)
    profile = json.loads((env.knowledge / "User-Workspace" / "alice" / "profile.json").read_text(encoding="utf-8"))
    assert profile["display_name"] == "Alice Nguyen" and profile["created_by"] == "admin"
    assert "event=user.created actor=admin user=alice role=editor" in caplog.text


def test_role_rules_over_http(client, add_user, caplog):
    caplog.set_level("INFO")
    add_user("wsa", "workspace_admin"); add_user("bob", "editor")
    body = {"user_id": "carol", "display_name": "Carol", "role": "knowledge_curator"}
    assert client.post("/api/users", headers=hdr("wsa"), json=body).status_code == 403
    assert client.post("/api/users", headers=hdr("bob"), json=body).status_code == 403
    assert "event=auth.denied user=bob role=editor" in caplog.text
    assert client.post("/api/users", headers=hdr("admin"), json=body).status_code == 201
    assert client.post("/api/users", headers=hdr("wsa"),
                       json={"user_id": "dave", "display_name": "Dave", "role": "viewer"}).status_code == 201


def test_auth_and_validation_errors(client):
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=hdr("ghost")).status_code == 401
    ok = {"user_id": "alice", "display_name": "Alice", "role": "editor"}
    assert client.post("/api/users", headers=hdr("admin"), json=ok).status_code == 201
    assert client.post("/api/users", headers=hdr("admin"), json=ok).status_code == 409
    assert client.post("/api/users", headers=hdr("admin"), json={**ok, "user_id": "Bad Id!"}).status_code == 400
    assert client.post("/api/users", headers=hdr("admin"), json={**ok, "user_id": "zed", "role": "owner"}).status_code == 422


def test_list_and_get(client, add_user):
    add_user("bob", "editor"); add_user("eve", "viewer")
    ids = [u["user_id"] for u in client.get("/api/users", headers=hdr("admin")).json()]
    assert {"admin", "bob", "eve"} <= set(ids)
    assert client.get("/api/users/bob", headers=hdr("bob")).status_code == 200
    assert client.get("/api/users/eve", headers=hdr("bob")).status_code == 403
    assert client.get("/api/users", headers=hdr("bob")).status_code == 403


def test_admin_removes_user_row_and_folder(client, env, caplog):
    caplog.set_level("INFO")
    client.post("/api/users", headers=hdr("admin"), json={"user_id": "alice", "display_name": "Alice", "role": "editor"})
    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 204
    assert not (env.knowledge / "User-Workspace" / "alice").exists()
    with sqlite3.connect(env.db_path) as fresh:
        assert fresh.execute("SELECT COUNT(*) FROM users WHERE user_id='alice'").fetchone() == (0,)
    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 404
    assert client.delete("/api/users/admin", headers=hdr("admin")).status_code == 400
    assert "event=user.deleted actor=admin user=alice role=editor folder_removed=True" in caplog.text
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_users_api.py -v; Pop-Location` → `5 passed`.
- **Expected log:**
```
… | INFO  | backend.users | event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice
… | WARNING | backend.auth | event=auth.denied user=bob role=editor need=system_admin,workspace_admin path=/api/users
… | INFO  | backend.users | event=user.listed actor=admin count=3
… | INFO  | backend.users | event=user.deleted actor=admin user=alice role=editor folder_removed=True
```
- **Dependencies:** P1A-03 · **Parallel:** yes (with P1A-06; one-line merge in `main.py`)
- **Commit:** `feat(users): expose add, list and remove user API [TASK-M1-P1A-04]`

---

### TASK-M1-P1A-05 — Files service (upload, view, replace, delete)

- **Objective:** store a user's files in `uploads/`, read them back, replace with version + 1 while archiving the previous file to `archive/v<N>/`, delete; one log line per action.
- **Files:** create `backend/app/files/__init__.py`, `backend/app/files/repo.py`, `backend/app/files/service.py`, `backend/tests/test_files_service.py`.
- **Changes:**

```python
# backend/app/files/repo.py
import sqlite3

COLUMNS = "doc_id, owner_id, filename, version, path, size_bytes, status, created_at, updated_at"


def insert(conn: sqlite3.Connection, doc: dict) -> None:
    conn.execute(
        f"INSERT INTO documents ({COLUMNS}) VALUES (:doc_id, :owner_id, :filename, :version, :path, "
        ":size_bytes, :status, :created_at, :updated_at)", doc)
    conn.commit()


def get(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def find_by_filename(conn: sqlite3.Connection, owner_id: str, filename: str) -> dict | None:
    row = conn.execute("SELECT * FROM documents WHERE owner_id = ? AND filename = ?", (owner_id, filename)).fetchone()
    return dict(row) if row else None


def list_by_owner(conn: sqlite3.Connection, owner_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM documents WHERE owner_id = ? ORDER BY created_at, filename", (owner_id,))]


def bump_version(conn: sqlite3.Connection, doc_id: str, version: int, size_bytes: int, updated_at: str) -> None:
    conn.execute("UPDATE documents SET version = ?, size_bytes = ?, status = 'uploaded', updated_at = ? "
                 "WHERE doc_id = ?", (version, size_bytes, updated_at, doc_id))
    conn.commit()


def delete(conn: sqlite3.Connection, doc_id: str) -> None:
    conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
    conn.commit()
```

```python
# backend/app/files/service.py
import logging
import os
import sqlite3
import uuid
from pathlib import Path

from app.errors import BadRequest, Conflict, Forbidden, NotFound, TooLarge
from app.files import repo
from app.workspace import (archive_dir, display_path, ensure_user_dirs, now_iso,
                           safe_filename, uploads_dir, user_dir)

log = logging.getLogger("backend.files")
UPLOADER_ROLES = {"system_admin", "knowledge_curator", "workspace_admin", "editor"}
DEFAULT_MAX_BYTES = 20 * 1024 * 1024


def _check_payload(data: bytes, max_bytes: int) -> None:
    if not data:
        raise BadRequest("empty file")
    if len(data) > max_bytes:
        raise TooLarge(f"file is {len(data)} bytes; limit is {max_bytes}")


def get_owned(conn: sqlite3.Connection, owner: dict, doc_id: str) -> dict:
    """Document of this owner, or 404 (never reveals other users' documents)."""
    doc = repo.get(conn, doc_id)
    if doc is None or doc["owner_id"] != owner["user_id"]:
        raise NotFound("document not found")
    return doc


def upload(conn: sqlite3.Connection, root: Path, owner: dict, filename: str, data: bytes,
           max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    if owner["role"] not in UPLOADER_ROLES:
        raise Forbidden("viewers cannot upload documents")
    name = safe_filename(filename)
    _check_payload(data, max_bytes)
    if repo.find_by_filename(conn, owner["user_id"], name):
        raise Conflict(f"{name} already exists; use PUT /api/files/{{doc_id}} to replace it")
    ensure_user_dirs(root, owner["user_id"])
    target = uploads_dir(root, owner["user_id"]) / name
    target.write_bytes(data)
    now = now_iso()
    doc = {"doc_id": uuid.uuid4().hex[:12], "owner_id": owner["user_id"], "filename": name, "version": 1,
           "path": display_path(root, target), "size_bytes": len(data), "status": "uploaded",
           "created_at": now, "updated_at": now}
    repo.insert(conn, doc)
    log.info("event=file.uploaded user=%s doc_id=%s filename=%s version=1 size=%d path=%s",
             owner["user_id"], doc["doc_id"], name, len(data), doc["path"])
    return doc


def list_files(conn: sqlite3.Connection, owner: dict) -> list[dict]:
    docs = repo.list_by_owner(conn, owner["user_id"])
    log.info("event=file.listed user=%s count=%d", owner["user_id"], len(docs))
    return docs


def get_file(conn: sqlite3.Connection, owner: dict, doc_id: str) -> dict:
    doc = get_owned(conn, owner, doc_id)
    log.info("event=file.viewed user=%s doc_id=%s filename=%s version=%d",
             owner["user_id"], doc_id, doc["filename"], doc["version"])
    return doc


def read_content(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> tuple[dict, bytes]:
    doc = get_owned(conn, owner, doc_id)
    data = (uploads_dir(root, owner["user_id"]) / doc["filename"]).read_bytes()
    log.info("event=file.content_read user=%s doc_id=%s version=%d bytes=%d",
             owner["user_id"], doc_id, doc["version"], len(data))
    return doc, data


def replace(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str, filename: str, data: bytes,
            max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    doc = get_owned(conn, owner, doc_id)
    incoming = safe_filename(filename)
    if Path(incoming).suffix.lower() != Path(doc["filename"]).suffix.lower():
        raise BadRequest(f"replacement must keep the file type of {doc['filename']}")
    _check_payload(data, max_bytes)
    current = uploads_dir(root, owner["user_id"]) / doc["filename"]
    archived = archive_dir(root, owner["user_id"], doc["version"]) / doc["filename"]
    archived.parent.mkdir(parents=True, exist_ok=True)
    os.replace(current, archived)
    current.write_bytes(data)
    new_version = doc["version"] + 1
    repo.bump_version(conn, doc_id, new_version, len(data), now_iso())
    log.info("event=file.replaced user=%s doc_id=%s filename=%s version=%d archived=%s source_name=%s",
             owner["user_id"], doc_id, doc["filename"], new_version, display_path(root, archived), incoming)
    return repo.get(conn, doc_id)


def delete(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> None:
    doc = get_owned(conn, owner, doc_id)
    (uploads_dir(root, owner["user_id"]) / doc["filename"]).unlink(missing_ok=True)
    for old in (user_dir(root, owner["user_id"]) / "archive").glob(f"v*/{doc['filename']}"):
        old.unlink()
    repo.delete(conn, doc_id)
    log.info("event=file.deleted user=%s doc_id=%s filename=%s", owner["user_id"], doc_id, doc["filename"])
```

- **Tests** (`backend/tests/test_files_service.py`):

```python
import pytest

from app.errors import BadRequest, Conflict, Forbidden, NotFound, TooLarge
from app.files import service
from tests.helpers import doc_bytes


@pytest.fixture
def alice(add_user):
    return add_user("alice", "editor")


def test_upload_saves_bytes_in_user_uploads_folder(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    saved = env.knowledge / "User-Workspace" / "alice" / "uploads" / "travel-policy.md"
    assert saved.read_bytes() == doc_bytes("travel-policy-v1.md")
    assert doc["path"] == "Knowledge/User-Workspace/alice/uploads/travel-policy.md"
    assert (doc["version"], doc["status"], len(doc["doc_id"])) == (1, "uploaded", 12)
    assert f"event=file.uploaded user=alice doc_id={doc['doc_id']} filename=travel-policy.md version=1" in caplog.text


def test_replace_archives_previous_version(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "travel-policy-v2.md", doc_bytes("travel-policy-v2.md"))
    ws = env.knowledge / "User-Workspace" / "alice"
    assert out["version"] == 2 and out["filename"] == "travel-policy.md"
    assert b"57 EUR" in (ws / "uploads" / "travel-policy.md").read_bytes()
    assert b"42 EUR" in (ws / "archive" / "v1" / "travel-policy.md").read_bytes()
    _, data = service.read_content(db, env.knowledge, alice, doc["doc_id"])
    assert b"Version 2.0" in data and b"Finance Partner" in data
    assert "version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md" in caplog.text


def test_second_replace_creates_v2_archive(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v2.md"))
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v1.md"))
    assert out["version"] == 3
    assert b"57 EUR" in (env.knowledge / "User-Workspace/alice/archive/v2/travel-policy.md").read_bytes()


def test_other_users_documents_are_not_found(db, env, alice, add_user):
    bob = add_user("bob", "editor")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    with pytest.raises(NotFound):
        service.get_file(db, bob, doc["doc_id"])
    with pytest.raises(NotFound):
        service.read_content(db, env.knowledge, bob, doc["doc_id"])
    assert service.list_files(db, bob) == []


def test_upload_rules(db, env, alice, add_user):
    service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    with pytest.raises(Conflict):
        service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v2.md"))
    with pytest.raises(Forbidden):
        service.upload(db, env.knowledge, add_user("vic", "viewer"), "a.md", b"x")
    with pytest.raises(BadRequest):
        service.upload(db, env.knowledge, alice, "tool.exe", b"x")
    with pytest.raises(TooLarge):
        service.upload(db, env.knowledge, alice, "big.txt", b"x" * 11, max_bytes=10)


def test_replace_must_keep_extension(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "meeting-notes.txt", doc_bytes("meeting-notes.txt"))
    with pytest.raises(BadRequest):
        service.replace(db, env.knowledge, alice, doc["doc_id"], "travel-policy-v2.md", doc_bytes("travel-policy-v2.md"))


def test_delete_removes_current_and_archived_files(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v2.md"))
    service.delete(db, env.knowledge, alice, doc["doc_id"])
    ws = env.knowledge / "User-Workspace" / "alice"
    assert not (ws / "uploads" / "travel-policy.md").exists()
    assert not (ws / "archive" / "v1" / "travel-policy.md").exists()
    assert service.list_files(db, alice) == []
    assert f"event=file.deleted user=alice doc_id={doc['doc_id']}" in caplog.text
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_files_service.py -v; Pop-Location` → `7 passed`.
- **Expected log:**
```
… | INFO  | backend.files | event=file.uploaded user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md version=1 size=542 path=Knowledge/User-Workspace/alice/uploads/travel-policy.md
… | INFO  | backend.files | event=file.replaced user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md source_name=travel-policy-v2.md
… | INFO  | backend.files | event=file.content_read user=alice doc_id=3f9a1c2b7d0e version=2 bytes=548
… | INFO  | backend.files | event=file.deleted user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md
```
  (`size`/`bytes` values depend on line endings of the checkout; tests never hard-code them.)
- **Dependencies:** P1A-01, P1A-02 · **Parallel:** yes (with P1A-03)
- **Commit:** `feat(files): add file service with versioned replace [TASK-M1-P1A-05]`

---

### TASK-M1-P1A-06 — Files API including the content endpoint for the AI service

- **Objective:** expose the files service as `POST/GET/PUT/DELETE /api/files…` and `GET /api/files/{doc_id}/content` (raw bytes, used by the frontend viewer and by the AI service acting for the owner, E13).
- **Files:** create `backend/app/files/schemas.py`, `backend/app/files/routes.py`, `backend/tests/test_files_api.py`; modify `backend/app/main.py` (one `include_router` line).
- **Changes:**

```python
# backend/app/files/schemas.py
from typing import Literal

from pydantic import BaseModel


class DocumentOut(BaseModel):
    doc_id: str
    owner_id: str
    filename: str
    version: int
    size_bytes: int
    status: Literal["uploaded", "embedded", "failed"]
    path: str
    created_at: str
    updated_at: str
```

```python
# backend/app/files/routes.py
import mimetypes

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.deps import current_user, get_app_settings, get_db
from app.files import service
from app.files.schemas import DocumentOut

router = APIRouter(prefix="/api/files", tags=["files"])


def _max_bytes(s) -> int:
    return s.max_upload_mb * 1024 * 1024


@router.post("", status_code=201, response_model=DocumentOut)
async def upload_file(file: UploadFile = File(...), user=Depends(current_user),
                      db=Depends(get_db), s=Depends(get_app_settings)):
    data = await file.read()
    return service.upload(db, s.knowledge_root, user, file.filename or "", data, _max_bytes(s))


@router.get("", response_model=list[DocumentOut])
def list_files(user=Depends(current_user), db=Depends(get_db)):
    return service.list_files(db, user)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_file(doc_id: str, user=Depends(current_user), db=Depends(get_db)):
    return service.get_file(db, user, doc_id)


@router.get("/{doc_id}/content")
def get_content(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    """Owner only. The AI service calls this with X-User-Id = owner_id (acting for the owner)."""
    doc, data = service.read_content(db, s.knowledge_root, user, doc_id)
    media_type = mimetypes.guess_type(doc["filename"])[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers={
        "X-Doc-Version": str(doc["version"]),
        "Content-Disposition": f'inline; filename="{doc["filename"]}"',
    })


@router.put("/{doc_id}", response_model=DocumentOut)
async def replace_file(doc_id: str, file: UploadFile = File(...), user=Depends(current_user),
                       db=Depends(get_db), s=Depends(get_app_settings)):
    data = await file.read()
    return service.replace(db, s.knowledge_root, user, doc_id, file.filename or "", data, _max_bytes(s))


@router.delete("/{doc_id}", status_code=204)
def delete_file(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    service.delete(db, s.knowledge_root, user, doc_id)
    return Response(status_code=204)
```

```python
# backend/app/main.py — inside create_app()
from app.files.routes import router as files_router
...
    app.include_router(files_router)
```

- **Tests** (`backend/tests/test_files_api.py`):

```python
import pytest

from tests.helpers import doc_bytes, hdr


@pytest.fixture
def alice(add_user):
    return add_user("alice", "editor")


def _upload(client, user, name, payload_name, mime="text/markdown"):
    return client.post("/api/files", headers=hdr(user), files={"file": (name, doc_bytes(payload_name), mime)})


def test_upload_view_replace_flow_saves_in_user_folder(client, env, alice, caplog):
    caplog.set_level("INFO")
    r = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md")
    assert r.status_code == 201
    doc = r.json()
    uploads = env.knowledge / "User-Workspace" / "alice" / "uploads"
    assert (uploads / "travel-policy.md").read_bytes() == doc_bytes("travel-policy-v1.md")

    assert [d["doc_id"] for d in client.get("/api/files", headers=hdr("alice")).json()] == [doc["doc_id"]]
    assert client.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).json()["version"] == 1
    c = client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice"))
    assert b"42 EUR" in c.content and c.headers["X-Doc-Version"] == "1"

    r = client.put(f"/api/files/{doc['doc_id']}", headers=hdr("alice"),
                   files={"file": ("travel-policy-v2.md", doc_bytes("travel-policy-v2.md"), "text/markdown")})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["status"] == "uploaded"
    assert b"57 EUR" in (uploads / "travel-policy.md").read_bytes()
    assert b"42 EUR" in (env.knowledge / "User-Workspace/alice/archive/v1/travel-policy.md").read_bytes()
    c = client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice"))
    assert b"TRV-2026-B" in c.content and c.headers["X-Doc-Version"] == "2"

    for event in ("file.uploaded", "file.listed", "file.viewed", "file.content_read", "file.replaced"):
        assert f"event={event} user=alice" in caplog.text


def test_svg_and_txt_uploads_keep_bytes(client, env, alice):
    assert _upload(client, "alice", "upload-replace-flow.svg", "upload-replace-flow.svg", "image/svg+xml").status_code == 201
    assert _upload(client, "alice", "meeting-notes.txt", "meeting-notes.txt", "text/plain").status_code == 201
    uploads = env.knowledge / "User-Workspace" / "alice" / "uploads"
    assert b"DGM-P1A-0042" in (uploads / "upload-replace-flow.svg").read_bytes()
    assert b"D-118" in (uploads / "meeting-notes.txt").read_bytes()
    assert len(client.get("/api/files", headers=hdr("alice")).json()) == 2


def test_isolation_and_errors(client, alice, add_user):
    add_user("bob", "editor"); add_user("vic", "viewer")
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    for method, path in [("get", f"/api/files/{doc['doc_id']}"), ("get", f"/api/files/{doc['doc_id']}/content"),
                         ("delete", f"/api/files/{doc['doc_id']}")]:
        assert getattr(client, method)(path, headers=hdr("bob")).status_code == 404
    assert _upload(client, "vic", "a.md", "travel-policy-v1.md").status_code == 403
    assert _upload(client, "alice", "travel-policy.md", "travel-policy-v2.md").status_code == 409
    assert client.post("/api/files", headers=hdr("alice"),
                       files={"file": ("big.txt", b"x" * (1024 * 1024 + 1), "text/plain")}).status_code == 413
    assert client.get("/api/files").status_code == 401


def test_ai_service_reads_content_acting_for_owner(client, alice):
    """E13: AI service sends X-User-Id of the owner it received in /ai/documents/embed."""
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    r = client.get(f"/api/files/{doc['doc_id']}/content", headers={"X-User-Id": doc["owner_id"]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")


def test_delete_returns_204(client, env, alice):
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    assert client.delete(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).status_code == 204
    assert client.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).status_code == 404
```

  > `mimetypes` maps `.md` to `text/markdown` on Python 3.12; if a Windows registry overrides it, assert `r.status_code == 200` only.

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_files_api.py -v; Pop-Location` → `5 passed`.
- **Expected log:**
```
… | INFO  | backend.files | event=file.uploaded user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md version=1 size=542 path=Knowledge/User-Workspace/alice/uploads/travel-policy.md
… | INFO  | backend.files | event=file.listed user=alice count=1
… | INFO  | backend.files | event=file.viewed user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md version=1
… | INFO  | backend.files | event=file.content_read user=alice doc_id=3f9a1c2b7d0e version=1 bytes=542
… | INFO  | backend.files | event=file.replaced user=alice doc_id=3f9a1c2b7d0e filename=travel-policy.md version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md source_name=travel-policy-v2.md
```
- **Dependencies:** P1A-05 · **Parallel:** yes (with P1A-04; one-line merge in `main.py`)
- **Commit:** `feat(files): expose upload, view and replace API [TASK-M1-P1A-06]`

---

### TASK-M1-P1A-07 — Curation service (2-file review folder, Core-KB copy)

- **Objective:** an owner requests curator review of a document; a knowledge curator who is not the uploader lists pending requests (metadata only) and accepts or rejects; accept copies the snapshot to `Knowledge/Core-KB/` and registers it.
- **Files:** create `backend/app/curation/__init__.py`, `backend/app/curation/repo.py`, `backend/app/curation/service.py`, `backend/tests/test_curation_service.py`.
- **Changes:**

```python
# backend/app/curation/repo.py
import sqlite3

SELECT = ("SELECT c.doc_id, c.owner_id, d.filename, c.version, c.status, c.reviewer_id, c.reason, "
          "c.core_path, c.created_at, c.reviewed_at FROM curation_requests c "
          "JOIN documents d ON d.doc_id = c.doc_id")


def get(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute(f"{SELECT} WHERE c.doc_id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def list_pending(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(f"{SELECT} WHERE c.status = 'pending' ORDER BY c.created_at")]


def upsert_pending(conn: sqlite3.Connection, doc_id: str, owner_id: str, version: int, created_at: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO curation_requests "
        "(doc_id, owner_id, version, status, reviewer_id, reason, core_path, created_at, reviewed_at) "
        "VALUES (?, ?, ?, 'pending', NULL, NULL, NULL, ?, NULL)", (doc_id, owner_id, version, created_at))
    conn.commit()


def decide(conn: sqlite3.Connection, doc_id: str, status: str, reviewer_id: str, reason: str,
           core_path: str | None, reviewed_at: str) -> None:
    conn.execute("UPDATE curation_requests SET status = ?, reviewer_id = ?, reason = ?, core_path = ?, "
                 "reviewed_at = ? WHERE doc_id = ?", (status, reviewer_id, reason, core_path, reviewed_at, doc_id))
    conn.commit()
```

```python
# backend/app/curation/service.py
import logging
import shutil
import sqlite3
from pathlib import Path

from app.curation import repo
from app.errors import Conflict, Forbidden, NotFound
from app.files.service import get_owned
from app.workspace import (core_kb_dir, curation_dir, display_path, now_iso, read_json,
                           uploads_dir, write_json)

log = logging.getLogger("backend.curation")
REVIEW_FILE = "review.json"
REGISTRY_FILE = "registry.json"
CURATOR_ROLE = "knowledge_curator"


def _review_json(rec: dict) -> dict:
    return {"doc_id": rec["doc_id"], "owner_id": rec["owner_id"], "filename": rec["filename"],
            "version": rec["version"], "decision": rec["status"], "reviewer_id": rec["reviewer_id"],
            "reason": rec["reason"], "core_path": rec["core_path"],
            "requested_at": rec["created_at"], "reviewed_at": rec["reviewed_at"]}


def request_review(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> dict:
    doc = get_owned(conn, owner, doc_id)
    existing = repo.get(conn, doc_id)
    if existing and existing["status"] == "pending":
        raise Conflict("a review is already pending for this document")
    folder = curation_dir(root, owner["user_id"], doc_id)
    if folder.exists():
        shutil.rmtree(folder)                                 # re-request after a decision: start clean
    folder.mkdir(parents=True)
    shutil.copy2(uploads_dir(root, owner["user_id"]) / doc["filename"], folder / doc["filename"])
    repo.upsert_pending(conn, doc_id, owner["user_id"], doc["version"], now_iso())
    rec = repo.get(conn, doc_id)
    write_json(folder / REVIEW_FILE, _review_json(rec))
    log.info("event=curation.requested user=%s doc_id=%s filename=%s version=%d folder=%s",
             owner["user_id"], doc_id, doc["filename"], doc["version"], display_path(root, folder))
    return rec


def list_pending(conn: sqlite3.Connection, curator: dict) -> list[dict]:
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    items = repo.list_pending(conn)
    log.info("event=curation.listed user=%s count=%d", curator["user_id"], len(items))
    return items


def _register_core(root: Path, entry: dict) -> None:
    path = core_kb_dir(root) / REGISTRY_FILE
    registry = read_json(path) if path.exists() else {"documents": []}
    registry["documents"] = [d for d in registry["documents"] if d["filename"] != entry["filename"]] + [entry]
    write_json(path, registry)


def decide(conn: sqlite3.Connection, root: Path, curator: dict, doc_id: str, accept: bool, reason: str = "") -> dict:
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    rec = repo.get(conn, doc_id)
    if rec is None:
        raise NotFound("no review request for this document")
    if rec["owner_id"] == curator["user_id"]:
        raise Forbidden("the uploader cannot review their own document")
    if rec["status"] != "pending":
        raise Conflict(f"review already {rec['status']}")
    folder = curation_dir(root, rec["owner_id"], doc_id)
    now = now_iso()
    core_path = None
    if accept:
        dest = core_kb_dir(root) / rec["filename"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(folder / rec["filename"], dest)
        core_path = display_path(root, dest)
        _register_core(root, {"filename": rec["filename"], "core_path": core_path, "source_doc_id": doc_id,
                              "source_owner_id": rec["owner_id"], "version": rec["version"],
                              "accepted_by": curator["user_id"], "accepted_at": now})
    status = "accepted" if accept else "rejected"
    repo.decide(conn, doc_id, status, curator["user_id"], reason, core_path, now)
    rec = repo.get(conn, doc_id)
    write_json(folder / REVIEW_FILE, _review_json(rec))
    if accept:
        log.info("event=curation.accepted reviewer=%s doc_id=%s owner=%s version=%d core_path=%s",
                 curator["user_id"], doc_id, rec["owner_id"], rec["version"], core_path)
    else:
        log.info("event=curation.rejected reviewer=%s doc_id=%s owner=%s version=%d reason=%r",
                 curator["user_id"], doc_id, rec["owner_id"], rec["version"], reason)
    return rec
```

- **Tests** (`backend/tests/test_curation_service.py`):

```python
import json

import pytest

from app.curation import service
from app.errors import Conflict, Forbidden
from app.files import service as files
from tests.helpers import doc_bytes


@pytest.fixture
def setup(db, env, add_user):
    alice = add_user("alice", "editor")
    carol = add_user("carol", "knowledge_curator")
    doc = files.upload(db, env.knowledge, alice, "lab-safety-handbook.md", doc_bytes("lab-safety-handbook.md"))
    return alice, carol, doc


def test_request_creates_snapshot_and_pending_review(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, _, doc = setup
    rec = service.request_review(db, env.knowledge, alice, doc["doc_id"])
    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    assert rec["status"] == "pending"
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]
    assert json.loads((folder / "review.json").read_text(encoding="utf-8"))["decision"] == "pending"
    assert f"event=curation.requested user=alice doc_id={doc['doc_id']}" in caplog.text


def test_accept_leaves_exactly_two_files_and_copies_to_core_kb(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"])
    out = service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True, reason="Matches lab standard R7")

    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]   # exactly 2 files
    review = json.loads((folder / "review.json").read_text(encoding="utf-8"))
    assert (review["decision"], review["reviewer_id"], review["reason"]) == ("accepted", "carol", "Matches lab standard R7")
    assert review["requested_at"] and review["reviewed_at"]

    core_file = env.knowledge / "Core-KB" / "lab-safety-handbook.md"
    assert core_file.read_bytes() == doc_bytes("lab-safety-handbook.md")
    assert b"4417" in core_file.read_bytes()
    registry = json.loads((env.knowledge / "Core-KB" / "registry.json").read_text(encoding="utf-8"))
    assert registry["documents"][0]["source_doc_id"] == doc["doc_id"]
    assert out["core_path"] == "Knowledge/Core-KB/lab-safety-handbook.md"
    assert f"event=curation.accepted reviewer=carol doc_id={doc['doc_id']} owner=alice" in caplog.text


def test_snapshot_is_frozen_when_owner_replaces_during_review(db, env, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"])
    files.replace(db, env.knowledge, alice, doc["doc_id"], "x.md", b"# Revision R8 draft\n")
    service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True)
    assert b"Revision R7" in (env.knowledge / "Core-KB" / "lab-safety-handbook.md").read_bytes()


def test_reject_keeps_core_kb_empty(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"])
    out = service.decide(db, env.knowledge, carol, doc["doc_id"], accept=False, reason="Duplicate of R6")
    assert out["status"] == "rejected" and out["core_path"] is None
    assert not (env.knowledge / "Core-KB" / "lab-safety-handbook.md").exists()
    assert "reason='Duplicate of R6'" in caplog.text


def test_separation_of_duties_and_role_checks(db, env, add_user, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"])
    with pytest.raises(Forbidden):
        service.decide(db, env.knowledge, alice, doc["doc_id"], accept=True)          # editor
    with pytest.raises(Forbidden):
        service.list_pending(db, add_user("root", "system_admin"))
    own = files.upload(db, env.knowledge, carol, "own.md", b"# curator doc\n")
    service.request_review(db, env.knowledge, carol, own["doc_id"])
    with pytest.raises(Forbidden):
        service.decide(db, env.knowledge, carol, own["doc_id"], accept=True)          # uploader = reviewer
    with pytest.raises(Conflict):
        service.request_review(db, env.knowledge, alice, doc["doc_id"])                 # already pending


def test_pending_list_is_metadata_only(db, env, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"])
    [item] = service.list_pending(db, carol)
    assert set(item) == {"doc_id", "owner_id", "filename", "version", "status", "reviewer_id",
                         "reason", "core_path", "created_at", "reviewed_at"}
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_curation_service.py -v; Pop-Location` → `6 passed`.
- **Expected log:**
```
… | INFO  | backend.curation | event=curation.requested user=alice doc_id=8b21e0c4a915 filename=lab-safety-handbook.md version=1 folder=Knowledge/User-Workspace/alice/curation/8b21e0c4a915
… | INFO  | backend.curation | event=curation.listed user=carol count=1
… | INFO  | backend.curation | event=curation.accepted reviewer=carol doc_id=8b21e0c4a915 owner=alice version=1 core_path=Knowledge/Core-KB/lab-safety-handbook.md
… | INFO  | backend.curation | event=curation.rejected reviewer=carol doc_id=8b21e0c4a915 owner=alice version=1 reason='Duplicate of R6'
```
- **Dependencies:** P1A-05 · **Parallel:** no (needs `files.service.get_owned`; may run alongside P1A-06)
- **Commit:** `feat(curation): add review service with Core-KB copy [TASK-M1-P1A-07]`

---

### TASK-M1-P1A-08 — Curation API

- **Objective:** expose curation as `POST /api/files/{doc_id}/curation`, `GET /api/curation`, `POST /api/curation/{doc_id}/accept|reject`.
- **Files:** create `backend/app/curation/schemas.py`, `backend/app/curation/routes.py`, `backend/tests/test_curation_api.py`; modify `backend/app/main.py` (one `include_router` line).
- **Changes:**

```python
# backend/app/curation/schemas.py
from typing import Literal

from pydantic import BaseModel, Field


class CurationOut(BaseModel):
    doc_id: str
    owner_id: str
    filename: str
    version: int
    status: Literal["pending", "accepted", "rejected"]
    reviewer_id: str | None
    reason: str | None
    core_path: str | None
    created_at: str
    reviewed_at: str | None


class ReviewIn(BaseModel):
    reason: str = Field(default="", max_length=500)
```

```python
# backend/app/curation/routes.py
from fastapi import APIRouter, Depends

from app.curation import service
from app.curation.schemas import CurationOut, ReviewIn
from app.deps import current_user, get_app_settings, get_db, require_roles

router = APIRouter(tags=["curation"])
curator_only = require_roles("knowledge_curator")


@router.post("/api/files/{doc_id}/curation", status_code=201, response_model=CurationOut)
def request_review(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    return service.request_review(db, s.knowledge_root, user, doc_id)


@router.get("/api/curation", response_model=list[CurationOut])
def list_pending(curator=Depends(curator_only), db=Depends(get_db)):
    return service.list_pending(db, curator)


@router.post("/api/curation/{doc_id}/accept", response_model=CurationOut)
def accept(doc_id: str, body: ReviewIn, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    return service.decide(db, s.knowledge_root, curator, doc_id, accept=True, reason=body.reason)


@router.post("/api/curation/{doc_id}/reject", response_model=CurationOut)
def reject(doc_id: str, body: ReviewIn, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    return service.decide(db, s.knowledge_root, curator, doc_id, accept=False, reason=body.reason)
```

```python
# backend/app/main.py — inside create_app()
from app.curation.routes import router as curation_router
...
    app.include_router(curation_router)
```

- **Tests** (`backend/tests/test_curation_api.py`):

```python
import json

import pytest

from tests.helpers import doc_bytes, hdr


@pytest.fixture
def doc(client, add_user):
    add_user("alice", "editor"); add_user("carol", "knowledge_curator"); add_user("bob", "editor")
    r = client.post("/api/files", headers=hdr("alice"),
                    files={"file": ("lab-safety-handbook.md", doc_bytes("lab-safety-handbook.md"), "text/markdown")})
    return r.json()


def test_curation_accept_over_http_leaves_two_files(client, env, doc, caplog):
    caplog.set_level("INFO")
    r = client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"))
    assert r.status_code == 201 and r.json()["status"] == "pending"

    pending = client.get("/api/curation", headers=hdr("carol")).json()
    assert [(p["doc_id"], p["filename"], p["owner_id"]) for p in pending] == [(doc["doc_id"], "lab-safety-handbook.md", "alice")]

    r = client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("carol"), json={"reason": "Matches lab standard R7"})
    assert r.status_code == 200
    assert r.json()["core_path"] == "Knowledge/Core-KB/lab-safety-handbook.md"

    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    files_in_folder = sorted(p.name for p in folder.iterdir())
    print("curation folder:", folder, files_in_folder)
    assert files_in_folder == ["lab-safety-handbook.md", "review.json"]
    assert json.loads((folder / "review.json").read_text(encoding="utf-8"))["decision"] == "accepted"
    assert b"SAF-R7-0912" in (env.knowledge / "Core-KB" / "lab-safety-handbook.md").read_bytes()
    assert client.get("/api/curation", headers=hdr("carol")).json() == []
    for event in ("curation.requested", "curation.listed", "curation.accepted"):
        assert f"event={event}" in caplog.text


def test_reject_over_http(client, env, doc):
    client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"))
    r = client.post(f"/api/curation/{doc['doc_id']}/reject", headers=hdr("carol"), json={"reason": "Duplicate of R6"})
    assert r.json()["status"] == "rejected"
    assert not (env.knowledge / "Core-KB").exists()


def test_curation_permissions(client, doc):
    assert client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("bob")).status_code == 404     # not owner
    client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"))
    assert client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice")).status_code == 409   # pending
    assert client.get("/api/curation", headers=hdr("alice")).status_code == 403
    assert client.get("/api/curation", headers=hdr("admin")).status_code == 403
    assert client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("bob"), json={}).status_code == 403
    assert client.post("/api/curation/nope/accept", headers=hdr("carol"), json={}).status_code == 404
    client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("carol"), json={})
    assert client.post(f"/api/curation/{doc['doc_id']}/reject", headers=hdr("carol"), json={}).status_code == 409
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_curation_api.py -v -s; Pop-Location` → `3 passed` (`-s` shows the printed folder listing).
- **Expected output / log:**
```
curation folder: C:\…\Knowledge\User-Workspace\alice\curation\8b21e0c4a915 ['lab-safety-handbook.md', 'review.json']
… | INFO  | backend.curation | event=curation.requested user=alice doc_id=8b21e0c4a915 filename=lab-safety-handbook.md version=1 folder=Knowledge/User-Workspace/alice/curation/8b21e0c4a915
… | INFO  | backend.curation | event=curation.listed user=carol count=1
… | INFO  | backend.curation | event=curation.accepted reviewer=carol doc_id=8b21e0c4a915 owner=alice version=1 core_path=Knowledge/Core-KB/lab-safety-handbook.md
```
- **Dependencies:** P1A-06, P1A-07 · **Parallel:** no
- **Commit:** `feat(curation): expose review request and decide API [TASK-M1-P1A-08]`

---

### TASK-M1-P1A-09 — Phase 1A end-to-end API flow test

- **Objective:** one test that drives M1-R01..R03 purely through `/api` (as the frontend would), starting from the seeded admin, and checks the disk + DB + log sequence.
- **Files:** create `backend/tests/test_p1a_flow.py`.
- **Tests:**

```python
import json
import re
import sqlite3

from tests.helpers import doc_bytes, hdr


def _file(name, payload):
    return {"file": (name, doc_bytes(payload), "text/markdown")}


def test_phase_1a_flow(client, env, caplog):
    caplog.set_level("INFO")
    K = env.knowledge
    # M1-R02: admin adds an editor and a curator
    for uid, role in [("alice", "editor"), ("carol", "knowledge_curator")]:
        assert client.post("/api/users", headers=hdr("admin"),
                           json={"user_id": uid, "display_name": uid.title(), "role": role}).status_code == 201
        assert (K / "User-Workspace" / uid / "profile.json").exists()

    # M1-R01: upload v1, view, replace with v2
    doc = client.post("/api/files", headers=hdr("alice"), files=_file("travel-policy.md", "travel-policy-v1.md")).json()
    assert b"42 EUR" in client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice")).content
    v2 = client.put(f"/api/files/{doc['doc_id']}", headers=hdr("alice"), files=_file("travel-policy-v2.md", "travel-policy-v2.md")).json()
    assert v2["version"] == 2
    assert b"57 EUR" in client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice")).content
    assert b"42 EUR" in (K / "User-Workspace/alice/archive/v1/travel-policy.md").read_bytes()

    # M1-R03: curation request -> accept -> Core-KB
    hb = client.post("/api/files", headers=hdr("alice"), files=_file("lab-safety-handbook.md", "lab-safety-handbook.md")).json()
    client.post(f"/api/files/{hb['doc_id']}/curation", headers=hdr("alice"))
    client.post(f"/api/curation/{hb['doc_id']}/accept", headers=hdr("carol"), json={"reason": "R7 is current"})
    folder = K / "User-Workspace" / "alice" / "curation" / hb["doc_id"]
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]
    assert json.loads((K / "Core-KB" / "registry.json").read_text(encoding="utf-8"))["documents"][0]["accepted_by"] == "carol"

    # M1-R02: admin removes alice -> row, documents and folder gone; Core-KB copy stays
    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 204
    with sqlite3.connect(env.db_path) as fresh:
        assert fresh.execute("SELECT COUNT(*) FROM documents WHERE owner_id='alice'").fetchone() == (0,)
    assert not (K / "User-Workspace" / "alice").exists()
    assert (K / "Core-KB" / "lab-safety-handbook.md").exists()

    events = re.findall(r"event=([a-z_.]+)", caplog.text)
    expected = ["user.created", "user.created", "file.uploaded", "file.content_read", "file.replaced",
                "file.content_read", "file.uploaded", "curation.requested", "curation.accepted", "user.deleted"]
    assert [e for e in events if e in set(expected)] == expected
```

- **Run:** full backend suite: `Push-Location backend; ..\.venv\Scripts\python -m pytest -v; Pop-Location` → all green, including Phase 0 `test_isolation.py` (proves no AI import was added).
- **Expected log (excerpt, in order):**
```
event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice
event=user.created actor=admin user=carol role=knowledge_curator workspace=Knowledge/User-Workspace/carol
event=file.uploaded user=alice doc_id=… filename=travel-policy.md version=1 …
event=file.content_read user=alice doc_id=… version=1 …
event=file.replaced user=alice doc_id=… filename=travel-policy.md version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md …
event=curation.requested user=alice doc_id=… filename=lab-safety-handbook.md version=1 …
event=curation.accepted reviewer=carol doc_id=… owner=alice version=1 core_path=Knowledge/Core-KB/lab-safety-handbook.md
event=user.deleted actor=admin user=alice role=editor folder_removed=True
```
- **Dependencies:** P1A-04, P1A-06, P1A-08 · **Parallel:** yes (with P1A-10)
- **Commit:** `test(backend): add phase 1A end-to-end API flow test [TASK-M1-P1A-09]`

---

### TASK-M1-P1A-10 — Backend API reference and run guide

- **Objective:** one readable page that tells frontend and AI developers which wrapper to call, with which header and role.
- **Files:** create `backend/README.md`.
- **Changes:** the README contains (1) how to run (`run_backend.py`, `.env` keys from Phase 0 §3.2), (2) the API table below, (3) error codes (E7), (4) the AI-service rule E13, (5) the folder layout written by the backend, (6) the log events list.

| Method & path | Who | Request | Response | Log event |
|---|---|---|---|---|
| `POST /api/users` | system_admin, workspace_admin (E10) | JSON `{user_id, display_name, role}` | 201 `UserOut` | `user.created` |
| `GET /api/users` | system_admin, workspace_admin | — | `[UserOut]` | `user.listed` |
| `GET /api/users/{user_id}` | admins, or self | — | `UserOut` | `user.viewed` |
| `DELETE /api/users/{user_id}` | system_admin, workspace_admin (E10) | — | 204 | `user.deleted` |
| `POST /api/files` | any role except viewer | multipart `file` | 201 `DocumentOut` | `file.uploaded` |
| `GET /api/files` | owner (own list) | — | `[DocumentOut]` | `file.listed` |
| `GET /api/files/{doc_id}` | owner | — | `DocumentOut` | `file.viewed` |
| `GET /api/files/{doc_id}/content` | owner, or **AI service with `X-User-Id: <owner_id>`** | — | raw bytes, `X-Doc-Version` | `file.content_read` |
| `PUT /api/files/{doc_id}` | owner | multipart `file` (same extension) | `DocumentOut` (version + 1) | `file.replaced` |
| `DELETE /api/files/{doc_id}` | owner | — | 204 | `file.deleted` |
| `POST /api/files/{doc_id}/curation` | owner | — | 201 `CurationOut` (pending) | `curation.requested` |
| `GET /api/curation` | knowledge_curator | — | `[CurationOut]` pending, metadata only | `curation.listed` |
| `POST /api/curation/{doc_id}/accept` | knowledge_curator, not the uploader | JSON `{reason}` | `CurationOut` (+ `core_path`) | `curation.accepted` |
| `POST /api/curation/{doc_id}/reject` | knowledge_curator, not the uploader | JSON `{reason}` | `CurationOut` | `curation.rejected` |

  Python wrappers behind the routes (callable from later backend code, e.g. P4 `ai_proxy`):
  `app.users.service.{create_user, list_users, get_user, delete_user}`,
  `app.files.service.{upload, list_files, get_file, get_owned, read_content, replace, delete}`,
  `app.curation.service.{request_review, list_pending, decide}`.

- **Tests:** manual — `Push-Location backend; ..\.venv\Scripts\python run_backend.py` then open `http://localhost:8001/docs`; every row of the table appears in Swagger with the same method and path. Quick API smoke from a second PowerShell:
  ```powershell
  $admin = @{ "X-User-Id" = "admin" }
  Invoke-RestMethod -Method Post http://localhost:8001/api/users -Headers $admin -ContentType "application/json" `
    -Body '{"user_id":"alice","display_name":"Alice","role":"editor"}'
  curl.exe -s -H "X-User-Id: alice" -F "file=@..\Knowledge\User-Workspace\test-docs\p1a\travel-policy-v1.md;filename=travel-policy.md" http://localhost:8001/api/files
  Get-ChildItem ..\Knowledge\User-Workspace\alice -Recurse | Select-Object FullName
  ```
  Clean up afterwards: `Remove-Item ..\Knowledge\User-Workspace\alice -Recurse` and delete `backend\data\harness.db`.
- **Dependencies:** P1A-04, P1A-06, P1A-08 · **Parallel:** yes (with P1A-09)
- **Commit:** `docs(backend): add API reference and run guide [TASK-M1-P1A-10]`

---

### Frontend testing approach (applies to P1A-11 … P1A-15)

**Decision: no vitest in Phase 1A.** Every rule (roles, versions, folders, 2-file curation) is enforced and tested in the
backend; the frontend layer is thin fetch wrappers and buttons. Adding vitest + jsdom + Testing Library would be the
first test toolchain in the frontend and is more setup than the code it would test. Each frontend task is verified by:

1. **Type-check + build:** `Push-Location frontend\lvl2; npm run build; Pop-Location` (`tsc && vite build`, strict mode, `noUnusedLocals`) → exits 0.
2. **Manual verification script** (exact steps per task below) with backend + Vite running:

```powershell
# Terminal A (from AI-Harness) — seed the admin with the mock login id of admin@wiki.local
$env:SEED_ADMIN_ID = "user_001"
Push-Location backend; ..\.venv\Scripts\python run_backend.py
# Terminal B
Push-Location frontend\lvl2; npm run dev        # http://localhost:5174
```

The mock login (`AuthContext`) stores the user in `localStorage["wiki-ai-auth-user"]`; `http.ts` sends its `id` as
`X-User-Id`. Mock ids: `user_001` admin@wiki.local / admin123, `user_003` editor@wiki.local / editor123,
`user_004` viewer@wiki.local / viewer123. Backend roles come from SQLite, not from the UI role.

**Cleanup after manual runs:** delete `Knowledge/User-Workspace/user_0*`, `Knowledge/Core-KB/lab-safety-handbook.md`,
`Knowledge/Core-KB/registry.json`, `backend/data/harness.db` (Core-KB files are **not** git-ignored by Phase 0 rules).

---

### TASK-M1-P1A-11 — Frontend API client layer

- **Objective:** a single HTTP layer `src/api/` that adds `X-User-Id` and turns error bodies into exceptions; typed wrappers for files, users, curation.
- **Files:** create `frontend/lvl2/src/api/http.ts`, `files.ts`, `users.ts`, `curation.ts`.
- **Changes:**

```ts
// src/api/http.ts
const API_BASE = '/api';
const AUTH_STORAGE_KEY = 'wiki-ai-auth-user'; // same key as context/AuthContext.tsx

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function currentUserId(): string {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    return raw ? String(JSON.parse(raw).id ?? '') : '';
  } catch {
    return '';
  }
}

async function errorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
  } catch {
    return res.statusText;
  }
}

export async function requestRaw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('X-User-Id', currentUserId());
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json');
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) throw new ApiError(res.status, `${res.status}: ${await errorDetail(res)}`);
  return res;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await requestRaw(path, init);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
```

```ts
// src/api/files.ts
import { request, requestRaw } from './http';

export interface DocumentOut {
  doc_id: string;
  owner_id: string;
  filename: string;
  version: number;
  size_bytes: number;
  status: 'uploaded' | 'embedded' | 'failed';
  path: string;
  created_at: string;
  updated_at: string;
}

function asForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}

export const listFiles = () => request<DocumentOut[]>('/files');
export const getFile = (docId: string) => request<DocumentOut>(`/files/${docId}`);
export const uploadFile = (file: File) => request<DocumentOut>('/files', { method: 'POST', body: asForm(file) });
export const replaceFile = (docId: string, file: File) =>
  request<DocumentOut>(`/files/${docId}`, { method: 'PUT', body: asForm(file) });
export const deleteFile = (docId: string) => request<void>(`/files/${docId}`, { method: 'DELETE' });
export async function getFileText(docId: string): Promise<string> {
  return (await requestRaw(`/files/${docId}/content`)).text();
}
```

```ts
// src/api/users.ts
import type { UserRole } from '@/types';
import { request } from './http';

export interface UserOut {
  user_id: string;
  display_name: string;
  role: UserRole;
  workspace_path: string;
  created_at: string;
}

export interface UserCreate {
  user_id: string;
  display_name: string;
  role: UserRole;
}

export const listUsers = () => request<UserOut[]>('/users');
export const createUser = (body: UserCreate) =>
  request<UserOut>('/users', { method: 'POST', body: JSON.stringify(body) });
export const deleteUser = (userId: string) =>
  request<void>(`/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
```

```ts
// src/api/curation.ts
import { request } from './http';

export interface CurationOut {
  doc_id: string;
  owner_id: string;
  filename: string;
  version: number;
  status: 'pending' | 'accepted' | 'rejected';
  reviewer_id: string | null;
  reason: string | null;
  core_path: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export const requestCuration = (docId: string) =>
  request<CurationOut>(`/files/${docId}/curation`, { method: 'POST' });
export const listPendingCuration = () => request<CurationOut[]>('/curation');
export const acceptCuration = (docId: string, reason: string) =>
  request<CurationOut>(`/curation/${docId}/accept`, { method: 'POST', body: JSON.stringify({ reason }) });
export const rejectCuration = (docId: string, reason: string) =>
  request<CurationOut>(`/curation/${docId}/reject`, { method: 'POST', body: JSON.stringify({ reason }) });
```

- **Tests:** `npm run build` exits 0 (unused exports are allowed by `noUnusedLocals`). Manual: with backend running and logged in as admin, run in the browser console `await (await fetch('/api/users', {headers: {'X-User-Id': 'user_001'}})).json()` → list including `user_001` (proves the proxy + header path used by `http.ts`).
- **Dependencies:** none (contract only) · **Parallel:** yes (with all backend tasks)
- **Commit:** `feat(frontend): add API client layer with X-User-Id [TASK-M1-P1A-11]`

---

### TASK-M1-P1A-12 — MaterialsTab list / upload / view / delete via API

- **Objective:** replace the mock list in `MaterialsTab` with `GET /api/files`; upload through the drop zone, view content, delete — all through `src/api/files.ts`.
- **Files:** modify `frontend/lvl2/src/components/profile/MaterialsTab.tsx`, `MaterialsTab.module.css`.
- **Changes** (component body; storage bar and URL row kept as they are):

```tsx
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';
import { deleteFile, getFileText, listFiles, uploadFile, type DocumentOut } from '@/api/files';
import styles from './MaterialsTab.module.css';

type RowStatus = 'pending' | 'indexing' | 'indexed' | 'failed';
const toRowStatus: Record<DocumentOut['status'], RowStatus> = { uploaded: 'pending', embedded: 'indexed', failed: 'failed' };
const statusClass: Record<RowStatus, string> = {
  pending: styles.badgePending, indexing: styles.badgeIndexing, indexed: styles.badgeIndexed, failed: styles.badgeFailed,
};
const ACCEPT = '.md,.txt,.pdf,.html,.svg';

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function MaterialsTab() {
  const [docs, setDocs] = useState<DocumentOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ title: string; text: string } | null>(null);
  const [url, setUrl] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      setDocs(await listFiles());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const handleUpload = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = '';
    void run(async () => { for (const f of files) await uploadFile(f); });
  };
  const handleDelete = (docId: string) => void run(() => deleteFile(docId));
  const handleView = (doc: DocumentOut) =>
    void run(async () => setPreview({ title: `${doc.filename} (v${doc.version})`, text: await getFileText(doc.doc_id) }));

  // JSX: table columns Name | Format | Version | Size | Upload Date | Status | Actions
  //   <td>{doc.filename}</td><td>{doc.filename.split('.').pop()?.toUpperCase()}</td><td>v{doc.version}</td>
  //   <td>{formatSize(doc.size_bytes)}</td><td>{doc.created_at.slice(0, 10)}</td>
  //   <td><span className={`${styles.badge} ${statusClass[toRowStatus[doc.status]]}`}>{toRowStatus[doc.status]}</span></td>
  //   actions: <button className={styles.btnView} onClick={() => handleView(doc)}>View</button>
  //            <button className={styles.btnDelete} onClick={() => handleDelete(doc.doc_id)}>Delete</button>
  //            {doc.status === 'failed' && <button className={styles.btnReindex} disabled title="Embedding arrives in Phase 4">Re-index</button>}
  // below the table:
  //   {error && <div className={styles.error}>{error}</div>}
  //   {preview && <pre className={styles.preview} aria-label={preview.title}>{preview.text}</pre>}
  // drop-zone input: <input ref={fileRef} type="file" accept={ACCEPT} multiple hidden onChange={handleUpload} />
}
```

```css
/* MaterialsTab.module.css — additions */
.btnView { background: none; border: 1px solid var(--color-secondary); color: var(--color-secondary);
  padding: 2px var(--spacing-sm); border-radius: var(--radius-sm); font-size: var(--font-size-xs); cursor: pointer; }
.error { color: var(--color-error); font-size: var(--font-size-sm); margin: var(--spacing-sm) 0; }
.preview { max-height: 240px; overflow: auto; padding: var(--spacing-md); border: 1px solid var(--color-border);
  border-radius: var(--radius-md); background: var(--color-surface-elevated); font-size: var(--font-size-xs); white-space: pre-wrap; }
```

- **Tests:** `npm run build` → 0. Manual (after admin added `user_003` as editor via P1A-14 or the README smoke command):
  1. Log in `editor@wiki.local / editor123` → Profile → Materials: table is empty (mock rows gone).
  2. Click the drop zone, choose `Knowledge/User-Workspace/test-docs/p1a/travel-policy-v1.md` → one row `travel-policy-v1.md`, `v1`, status `pending`; backend log `event=file.uploaded user=user_003 … version=1`.
  3. `Get-ChildItem ..\Knowledge\User-Workspace\user_003\uploads` → `travel-policy-v1.md`.
  4. Click **View** → preview shows `42 EUR`; log `event=file.content_read`.
  5. Upload the same file again → red error `409: travel-policy-v1.md already exists; use PUT …`.
  6. **Delete** → row disappears; file gone from `uploads/`; log `event=file.deleted`.
- **Dependencies:** P1A-11 · **Parallel:** yes (with P1A-14)
- **Commit:** `feat(frontend): load MaterialsTab files from API [TASK-M1-P1A-12]`

---

### TASK-M1-P1A-13 — MaterialsTab Replace button

- **Objective:** add the missing **Replace** action: a hidden file input that sends `PUT /api/files/{doc_id}` and refreshes the row (version + 1).
- **Files:** modify `frontend/lvl2/src/components/profile/MaterialsTab.tsx`, `MaterialsTab.module.css`.
- **Changes:**

```tsx
import { deleteFile, getFileText, listFiles, replaceFile, uploadFile, type DocumentOut } from '@/api/files';
// inside MaterialsTab():
  const replaceRef = useRef<HTMLInputElement>(null);
  const replaceTarget = useRef<string | null>(null);

  const startReplace = (doc: DocumentOut) => {
    const input = replaceRef.current;
    if (!input) return;
    replaceTarget.current = doc.doc_id;
    input.accept = `.${doc.filename.split('.').pop()}`;   // backend requires the same extension
    input.click();
  };

  const handleReplace = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    const docId = replaceTarget.current;
    replaceTarget.current = null;
    if (!file || !docId) return;
    void run(() => replaceFile(docId, file));
  };

// in the actions cell, between View and Delete:
  <button className={styles.btnReplace} onClick={() => startReplace(doc)}>Replace</button>
// once, after the table:
  <input ref={replaceRef} type="file" hidden onChange={handleReplace} />
```

```css
.btnReplace { background: none; border: 1px solid var(--color-primary); color: var(--color-primary);
  padding: 2px var(--spacing-sm); border-radius: var(--radius-sm); font-size: var(--font-size-xs); cursor: pointer; }
```

- **Tests:** `npm run build` → 0. Manual:
  1. As editor, upload `travel-policy-v1.md` → row `v1`.
  2. Click **Replace**, pick `travel-policy-v2.md` → same row now `v2`, name unchanged (`travel-policy-v1.md`, E11).
  3. **View** → `57 EUR`, `Finance Partner`.
  4. `Get-ChildItem ..\Knowledge\User-Workspace\user_003 -Recurse` → `uploads\travel-policy-v1.md` (v2 content) and `archive\v1\travel-policy-v1.md` (v1 content).
  5. Backend log: `event=file.replaced user=user_003 doc_id=… version=2 archived=Knowledge/User-Workspace/user_003/archive/v1/travel-policy-v1.md source_name=travel-policy-v2.md`.
  6. Replace a `.md` row with `meeting-notes.txt` (pick "All files" in the dialog) → error `400: replacement must keep the file type …`.
- **Dependencies:** P1A-12 · **Parallel:** no (same file as P1A-12/15)
- **Commit:** `feat(frontend): add Replace button to MaterialsTab [TASK-M1-P1A-13]`

---

### TASK-M1-P1A-14 — UserTable add / remove via API

- **Objective:** the admin user table lists backend users and adds/removes them through `/api/users`; role options follow BE-05 §5.1.
- **Files:** modify `frontend/lvl2/src/components/admin/UserTable.tsx`, `UserTable.module.css` (add `.error`).
- **Changes:** remove `mockUsers`/`extraMockUsers`, Deactivate and role-change (no endpoint in the M1 contract; recorded as deferred). Columns become Name | User ID | Role | Registered | Workspace | Actions.

```tsx
import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { createUser, deleteUser, listUsers, type UserOut } from '@/api/users';
import { UserRole } from '@/types';
import styles from './UserTable.module.css';

// allRoles, roleBadgeClass, roleLabels, formatDate: unchanged
const PRIVILEGED: UserRole[] = ['system_admin', 'workspace_admin', 'knowledge_curator'];

export default function UserTable() {
  const { currentUser } = useAuth();
  const isSystemAdmin = currentUser?.role === 'system_admin';
  const assignableRoles = isSystemAdmin ? allRoles : allRoles.filter((r) => !PRIVILEGED.includes(r));

  const [users, setUsers] = useState<UserOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formId, setFormId] = useState('');
  const [formName, setFormName] = useState('');
  const [formRole, setFormRole] = useState<UserRole>('viewer');

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      setUsers(await listUsers());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const handleAdd = () => {
    if (!formId.trim() || !formName.trim()) return;
    void run(async () => {
      await createUser({ user_id: formId.trim(), display_name: formName.trim(), role: formRole });
      setFormId(''); setFormName(''); setFormRole('viewer'); setShowForm(false);
    });
  };

  const handleRemove = (userId: string) => {
    if (!window.confirm(`Remove ${userId} and delete their workspace folder?`)) return;
    void run(() => deleteUser(userId));
  };

  const canRemove = (u: UserOut) => u.user_id !== currentUser?.id && (isSystemAdmin || !PRIVILEGED.includes(u.role));

  // form: <input placeholder="User ID (a-z 0-9 _ -)" value={formId} onChange={(e) => setFormId(e.target.value)} />
  //       <input placeholder="Name" …/>  <select> {assignableRoles.map(…)} </select>  <button onClick={handleAdd}>Add</button>
  // {error && <div className={styles.error}>{error}</div>}
  // row: <td>{u.display_name}</td><td>{u.user_id}</td><td><badge/></td><td>{formatDate(u.created_at)}</td>
  //      <td>{u.workspace_path}</td>
  //      <td>{canRemove(u) && <button className={styles.deactivateBtn} onClick={() => handleRemove(u.user_id)}>Remove</button>}</td>
}
```

- **Tests:** `npm run build` → 0. Manual:
  1. Log in `admin@wiki.local / admin123` → Admin → Users: table shows `user_001` (Seed Admin) from the backend.
  2. Add `user_003` / `Editor User` / Editor → row appears; `Get-ChildItem ..\Knowledge\User-Workspace\user_003` → `archive`, `curation`, `uploads`, `profile.json`; log `event=user.created actor=user_001 user=user_003 role=editor`.
  3. Add `user_004` / `Viewer User` / Knowledge Curator (needed by P1A-15).
  4. Add `Bad Id!` → error `400: invalid user_id …`.
  5. Settings → Developer Tools role switcher → `workspace_admin` (UI only) → Admin → Users: role dropdown offers only Editor / Viewer; backend still treats `user_001` as system_admin (server-side rule is the authority, FE-08).
  6. Add `tmp_user` (viewer), then **Remove** it → row disappears, folder gone, log `event=user.deleted actor=user_001 user=tmp_user role=viewer folder_removed=True`.
- **Dependencies:** P1A-11 · **Parallel:** yes (with P1A-12/13)
- **Commit:** `feat(frontend): wire UserTable add and remove to API [TASK-M1-P1A-14]`

---

### TASK-M1-P1A-15 — Curation panel and Request review button

- **Objective:** an owner can send a document to review from MaterialsTab; a knowledge curator sees a small pending-review panel at the top of **NotificationsView** and accepts/rejects with a reason.
- **Placement decision:** `SystemManagementView` is behind `RoleGuard roles={['system_admin','workspace_admin']}` in `router.tsx`, so curators cannot open it. `NotificationsView` is visible to all roles and FE-06.4 lists "new material flagged for core knowledge review" as the curator's notification type → the panel lives there, rendered only when `currentUser.role === 'knowledge_curator'`.
- **Files:** create `frontend/lvl2/src/components/curation/CurationPanel.tsx`, `CurationPanel.module.css`; modify `frontend/lvl2/src/views/NotificationsView.tsx`, `frontend/lvl2/src/components/profile/MaterialsTab.tsx`.
- **Changes:**

```tsx
// src/components/curation/CurationPanel.tsx
import { useCallback, useEffect, useState } from 'react';
import { acceptCuration, listPendingCuration, rejectCuration, type CurationOut } from '@/api/curation';
import styles from './CurationPanel.module.css';

export default function CurationPanel() {
  const [items, setItems] = useState<CurationOut[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);

  const run = useCallback(async (action: () => Promise<string | undefined>) => {
    try {
      setMessage((await action()) ?? null);
      setItems(await listPendingCuration());
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void run(async () => undefined); }, [run]);

  const decide = (item: CurationOut, accept: boolean) =>
    void run(async () => {
      const reason = reasons[item.doc_id] ?? '';
      const out = accept ? await acceptCuration(item.doc_id, reason) : await rejectCuration(item.doc_id, reason);
      return accept ? `${out.filename} accepted → ${out.core_path}` : `${out.filename} rejected`;
    });

  return (
    <section className={styles.panel}>
      <h2 className={styles.title}>Core knowledge review ({items.length} pending)</h2>
      {message && <div className={styles.message}>{message}</div>}
      {items.length === 0 ? (
        <div className={styles.empty}>No documents waiting for review.</div>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr><th>Document</th><th>Version</th><th>Uploaded by</th><th>Requested</th><th>Reason</th><th>Decision</th></tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.doc_id}>
                <td>{item.filename}</td>
                <td>v{item.version}</td>
                <td>{item.owner_id}</td>
                <td>{item.created_at.slice(0, 10)}</td>
                <td>
                  <input className={styles.reason} placeholder="Reason (optional)" value={reasons[item.doc_id] ?? ''}
                    onChange={(e) => setReasons((r) => ({ ...r, [item.doc_id]: e.target.value }))} />
                </td>
                <td className={styles.actions}>
                  <button className={styles.accept} onClick={() => decide(item, true)}>Accept</button>
                  <button className={styles.reject} onClick={() => decide(item, false)}>Reject</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
```

```css
/* src/components/curation/CurationPanel.module.css */
.panel { border: 1px solid var(--color-border); border-radius: var(--radius-md); padding: var(--spacing-md); margin-bottom: var(--spacing-lg); }
.title { font-size: var(--font-size-base); color: var(--color-text-heading); margin: 0 0 var(--spacing-sm); }
.message { font-size: var(--font-size-sm); color: var(--color-info); margin-bottom: var(--spacing-sm); }
.empty { font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.table { width: 100%; border-collapse: collapse; font-size: var(--font-size-sm); }
.table th, .table td { text-align: left; padding: var(--spacing-xs) var(--spacing-sm); border-bottom: 1px solid var(--color-border); }
.reason { width: 100%; font-size: var(--font-size-xs); }
.actions { display: flex; gap: var(--spacing-sm); }
.accept, .reject { background: none; padding: 2px var(--spacing-sm); border-radius: var(--radius-sm); font-size: var(--font-size-xs); cursor: pointer; }
.accept { border: 1px solid var(--color-success); color: var(--color-success); }
.reject { border: 1px solid var(--color-error); color: var(--color-error); }
```

```tsx
// src/views/NotificationsView.tsx — import + render right after the header row
import CurationPanel from '@/components/curation/CurationPanel';
...
      {currentUser.role === 'knowledge_curator' && <CurationPanel />}
```

```tsx
// src/components/profile/MaterialsTab.tsx — Request review action
import { requestCuration } from '@/api/curation';
  const [notice, setNotice] = useState<string | null>(null);
  const handleRequestReview = (doc: DocumentOut) =>
    void run(async () => {
      await requestCuration(doc.doc_id);
      setNotice(`${doc.filename} v${doc.version} sent to knowledge curators`);
    });
// actions cell: <button className={styles.btnReplace} onClick={() => handleRequestReview(doc)}>Request review</button>
// below the table: {notice && <div className={styles.notice}>{notice}</div>}
// css: .notice { color: var(--color-success); font-size: var(--font-size-sm); margin: var(--spacing-sm) 0; }
```

- **Tests:** `npm run build` → 0. Manual (users from P1A-14: `user_003` editor, `user_004` knowledge_curator in the backend):
  1. Log in as editor (`user_003`) → Materials → upload `lab-safety-handbook.md` → **Request review** → notice "lab-safety-handbook.md v1 sent to knowledge curators"; log `event=curation.requested user=user_003 …`.
  2. `Get-ChildItem ..\Knowledge\User-Workspace\user_003\curation -Recurse` → one `<doc_id>` folder with `lab-safety-handbook.md` and `review.json` (`"decision": "pending"`).
  3. Click **Request review** again → error `409: a review is already pending …`.
  4. Log out; log in `viewer@wiki.local / viewer123` (`user_004`). Profile → Settings → Developer Tools role switcher → **knowledge_curator** (UI visibility only; the backend already knows `user_004` as curator).
  5. Notifications → panel "Core knowledge review (1 pending)" lists `lab-safety-handbook.md`, `v1`, `user_003`.
  6. Type reason `R7 is current`, click **Accept** → message `lab-safety-handbook.md accepted → Knowledge/Core-KB/lab-safety-handbook.md`; list becomes empty.
  7. `Get-ChildItem ..\Knowledge\User-Workspace\user_003\curation\<doc_id>` → exactly 2 files; `review.json` shows `"decision": "accepted"`, `"reviewer_id": "user_004"`; `..\Knowledge\Core-KB\lab-safety-handbook.md` and `registry.json` exist; log `event=curation.accepted reviewer=user_004 …`.
  8. Switch role to `editor` in the UI → the panel disappears (FE-08).
  9. Clean up per "Frontend testing approach".
- **Dependencies:** P1A-13 (same `MaterialsTab.tsx`) · **Parallel:** no
- **Commit:** `feat(frontend): add curator review panel and request [TASK-M1-P1A-15]`

---

## 5. Phase 1A done when

- [ ] `Push-Location backend; ..\.venv\Scripts\python -m pytest -v; Pop-Location` passes: Phase 0 tests (incl. `test_isolation.py` — no `ai`/`openai`/`langchain`/`chromadb` import in `backend/app`) + `test_deps`, `test_workspace`, `test_users_service`, `test_users_api`, `test_files_service`, `test_files_api`, `test_curation_service`, `test_curation_api`, `test_p1a_flow`.
- [ ] **M1-R01:** tests prove the uploaded bytes are in `Knowledge/User-Workspace/<user_id>/uploads/<filename>`, replace bumps `version` and moves the previous file to `archive/v<N>/`, and `event=file.uploaded|listed|viewed|content_read|replaced|deleted` lines are logged.
- [ ] **M1-R02:** tests prove `POST /api/users` creates the SQLite row, `profile.json` and `uploads/ archive/ curation/`; `DELETE` removes row and folder; editor → 403, workspace_admin → 403 for privileged roles; `event=user.*` and `event=auth.denied` are logged.
- [ ] **M1-R03:** tests prove that after accept `curation/<doc_id>/` contains exactly `[<filename>, review.json]`, `Knowledge/Core-KB/<filename>` and `registry.json` exist, the uploader cannot review their own document, and `event=curation.requested|listed|accepted|rejected` are logged.
- [ ] **M1-R04:** `backend/README.md` API table matches `/docs`; `GET /api/files/{doc_id}/content` works with the owner's `X-User-Id` (AI service path, E13).
- [ ] `Push-Location frontend\lvl2; npm run build; Pop-Location` exits 0; the manual steps of P1A-12…15 were run once and the `Knowledge/` folders cleaned up afterwards.
- [ ] MaterialsTab has a working **Replace** button; UserTable and CurationPanel use `src/api/*` (no mock data in these three views).
- [ ] 15 commits, one per task, subjects as listed, each ≤ 72 characters.

## 6. Decisions and open questions

Decided (2026-12-16) and built into P1A-07/08/09/10/11/15 — where the task code blocks above differ, E14/E15 and the committed code win:

- **D1 — Curator access to content:** the curator opens the whole document through `GET /api/curation/{doc_id}/content` (E15), served from the frozen snapshot. The CurationPanel has a **View** button.
- **D2 — Second approver:** not needed for now; one `knowledge_curator` (not the uploader) decides.
- **D3 — Core-KB versioning:** the version is appended to the filename (E14). The owner gives `core_version` when requesting review; the curator sees it in the pending list; the backend trusts it and only forwards the update.
- **D4 — Versioned replace (2026-12-16):** replace stores the new versioned filename and archives the older version. The base name must match and the version must be higher; unversioned files keep the old behaviour (E11); archive folder is `v<old version>` (E16).

Still open:

1. **Service identity.** E13 trusts `X-User-Id` from the AI service on localhost. A shared service token or JWT (BE-05 §5.6) should replace it before any non-local deployment.
2. **Git hygiene.** Resolved: `.gitignore` already ignores `Knowledge/Core-KB/*` except `tests-docs/`.
