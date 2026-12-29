# AI Harness Backend (Phase 1A)

FastAPI controller for users, user documents and Core-KB curation. SQLite stores metadata; files live under `Knowledge/`.
Frontend and AI-service developers: find your endpoint in section 2, send `X-User-Id`, check the role.

## 1. Run

From `AI-Harness/`:

**Windows (PowerShell):**
```powershell
cd backend
..\.venv\Scripts\python run_backend.py
```

**macOS / Linux (Bash):**
```bash
cd backend
../.venv/bin/python run_backend.py
```

`run_backend.py` starts uvicorn on `127.0.0.1:$BACKEND_PORT` with reload. Swagger UI: `http://localhost:8001/docs`.
Health check: `GET /api/health` returns `{"status":"ok","service":"backend"}` (no header needed).

**Tests:**

**Windows (PowerShell):**
```powershell
cd backend
..\.venv\Scripts\python -m pytest
```

**macOS / Linux (Bash):**
```bash
cd backend
../.venv/bin/python -m pytest
```

`.env` keys read by `app/config.py` (file: `AI-Harness/.env`; relative paths resolve against `AI-Harness/`):

| Key | Default | Meaning |
|---|---|---|
| `KNOWLEDGE_ROOT` | `../Knowledge` | root of `User-Workspace/` and `Core-KB/` |
| `SQLITE_PATH` | `backend/data/harness.db` | SQLite file (created on start) |
| `BACKEND_PORT` | `8001` | listen port |
| `AI_SERVICE_URL` | `http://localhost:8002` | AI service base URL |
| `SEED_ADMIN_ID` | `admin` | `system_admin` inserted at startup (`INSERT OR IGNORE`) |
| `MAX_UPLOAD_SIZE_MB` | `20` | upload limit, else 413 |
| `CORS_ORIGINS` | `http://localhost:5174` | comma-separated allowed origins |
| `LOG_LEVEL` | `INFO` | root log level |

## 2. API

Every `/api/users*`, `/api/files*`, `/api/curation*` call needs header `X-User-Id: <user_id>`. The role comes from SQLite, not from the client.
Roles: `system_admin`, `knowledge_curator`, `workspace_admin`, `editor`, `viewer`.
Allowed upload types: `.md .txt .pdf .html .svg`. `user_id`: `^[a-z0-9_-]{3,40}$` (`test-docs` reserved).

| Method & path | Who | Request | Response | Log event |
|---|---|---|---|---|
| `GET /api/health` | anyone | - | `{status, service}` | - |
| `POST /api/users` | system_admin, workspace_admin (only system_admin may create admin or curator roles) | JSON `{user_id, display_name (1-80), role="viewer"}` | 201 `UserOut` | `user.created` |
| `GET /api/users` | system_admin, workspace_admin | - | `[UserOut]` | `user.listed` |
| `GET /api/users/{user_id}` | admins, or self | - | `UserOut` | `user.viewed` |
| `DELETE /api/users/{user_id}` | system_admin, workspace_admin (same rule as create; not self) | - | 204; removes documents, curation rows and the user folder | `user.deleted` |
| `POST /api/files` | any role except viewer | multipart `file` | 201 `DocumentOut` (revision 1; `doc_version` from a `_v<ver>` filename suffix); 409 if the owner already has a document with the same base name and extension (use PUT) | `file.uploaded` |
| `GET /api/files` | owner (own list) | - | `[DocumentOut]` | `file.listed` |
| `GET /api/files/{doc_id}` | owner | - | `DocumentOut` | `file.viewed` |
| `GET /api/files/{doc_id}/content` | owner, or AI service with `X-User-Id: <owner_id>` | - | raw bytes; headers `X-Doc-Version`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` | `file.content_read` |
| `PUT /api/files/{doc_id}` | owner | multipart `file` (same extension) | `DocumentOut` (revision + 1). Versioned document: name must be `<same base>_v<higher version><same ext>` (400 wrong name, 409 not newer); new bytes are stored under the new name, old file goes to `archive/v<old doc_version>/<old filename>`. Unversioned: name kept, old bytes go to `archive/v<revision>/`, unless the new name is `<its stem>_v<ver><ext>`, which makes it versioned | `file.replaced` |
| `DELETE /api/files/{doc_id}` | owner | - | 204 (also removes archived versions) | `file.deleted` |
| `POST /api/files/{doc_id}/curation` | owner | optional JSON `{"core_version": "11.12"}` (digits and dots, max 20 chars, else 422). Defaults to the document's `doc_version`; 400 if there is neither, or if a given value differs from `doc_version` | 201 `CurationOut` (`pending`) | `curation.requested` |
| `GET /api/curation` | knowledge_curator | - | `[CurationOut]` pending, metadata only | `curation.listed` |
| `GET /api/curation/{doc_id}/content` | knowledge_curator | - | frozen snapshot bytes; headers `X-Doc-Version`, `X-Core-Version`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` | `curation.content_read` |
| `POST /api/curation/{doc_id}/accept` | knowledge_curator, not the uploader | JSON `{reason}` (default `""`, max 500) | `CurationOut` (+ `core_path`) | `curation.accepted` |
| `POST /api/curation/{doc_id}/reject` | knowledge_curator, not the uploader | JSON `{reason}` | `CurationOut` | `curation.rejected` |

One curator decides; there is no second approver. A re-request after a decision restarts the snapshot; a second request while `pending` returns 409. The snapshot keeps the filename it had at request time (`curation_requests.filename`), so a replace during a pending review does not affect it.

Versioned filename: the stem ends in `_v<digits(.digits)*>` (base + version), e.g. `X_v12.34.56.pdf`. Versions compare numerically per part (`1.10` > `1.9`). There is one document per (base name, extension) per owner. `documents.doc_version` and `curation_requests.filename` are added to older databases automatically.

Response shapes:

- `UserOut`: `user_id, display_name, role, workspace_path, created_at`
- `DocumentOut`: `doc_id, owner_id, filename, version (revision counter), doc_version (string or null), size_bytes, status (uploaded|embedded|failed), path, created_at, updated_at`
- `CurationOut`: `doc_id, owner_id, filename, version, status (pending|accepted|rejected), reviewer_id, reason, core_path, core_version, core_filename, created_at, reviewed_at`

### Core-KB naming

Accepted file name: `<base>_v<core_version><ext>`. `base` is the uploaded stem with any trailing `_v<digits.dots>` removed.
Example: `3gpp_mac_layer_v11.11.pdf` already exists in Core-KB. Alice uploads `3gpp_mac_layer.pdf` and requests review with `core_version` `11.12`.
After accept, Core-KB holds `3gpp_mac_layer_v11.11.pdf` (kept) and `3gpp_mac_layer_v11.12.pdf` (new). Older versions are never deleted.

Versioned example: Alice uploads `X_v12.34.55.pdf`, then `PUT`s `X_v12.34.56.pdf` (stored as `uploads/X_v12.34.56.pdf`, old file in `archive/v12.34.55/`). She requests review with no body (`core_version` defaults to `12.34.56`); the curator accepts; Core-KB gets `X_v12.34.56.pdf`. An older `X_v12.34.55.pdf` already in Core-KB stays, with `current: false` in the registry.

`Knowledge/Core-KB/registry.json` is `{"documents": [entry, ...]}`; each entry:
`filename, base_name, core_version, current, core_path, source_doc_id, source_owner_id, source_filename, file_version, accepted_by, accepted_at`.
`current` rule: the newly accepted entry has `current: true`; every other entry with the same `base_name` is set to `false`. An entry with the same `filename` is replaced.

## 3. Error codes (E7)

Body is always `{"detail": "<message>"}` for application errors.

| Code | Meaning | Examples |
|---|---|---|
| 400 | bad input | invalid `user_id` or filename, disallowed file type, empty file, replacement with another extension or (versioned document) another base name, review without `core_version` on an unversioned file, `core_version` different from `doc_version`, remove yourself |
| 401 | no or unknown identity | missing `X-User-Id`, unknown user |
| 403 | role or ownership rule | viewer uploads, non-admin manages users, non-curator reviews, uploader reviews own document |
| 404 | not found | unknown user or no review request; documents of other owners also return 404 |
| 409 | conflict | user or filename already exists, same base name and extension already uploaded (use PUT), replacement version not newer, review already pending or already decided |
| 413 | file larger than `MAX_UPLOAD_SIZE_MB` | - |
| 422 | request validation (FastAPI default) | bad `core_version`, missing multipart `file`; `detail` is a list of error objects, not a string |

## 4. AI-service rule (E13)

The AI service has no identity of its own. To read a user's document it calls `GET /api/files/{doc_id}/content` with `X-User-Id: <owner_id>`, acting for the owner.
Trust is by localhost only: the backend binds `127.0.0.1` and does no other authentication. Do not expose the port.

## 5. Folder layout written by the backend

Paths below are relative to `KNOWLEDGE_ROOT` (shown in API and logs as `Knowledge/...`; default root is the repo-level `Knowledge/`).

```
User-Workspace/<user_id>/
  profile.json                      user fields + created_by
  uploads/<filename>                current version (versioned files use the newest uploaded name)
  archive/v<tag>/<filename>         replaced files; tag = old doc_version if versioned, else revision N
  curation/<doc_id>/
    <filename>                      frozen snapshot taken at request time
    review.json                     request + decision (reviewer, reason, core_path, timestamps)
Core-KB/
  <base>_v<core_version><ext>       accepted files, all versions kept
  registry.json
```

## 6. Log events

Format: `%(asctime)s | %(levelname)-5s | %(name)s | event=<area.action> key=value ...` (logger names `backend.auth|users|files|curation|db`).

```
event=db.initialized path=%s seed_admin=%s
event=auth.unknown_user user=%s                                   (WARNING)
event=auth.denied user=%s role=%s need=%s path=%s                 (WARNING)
event=user.created actor=%s user=%s role=%s workspace=%s
event=user.listed actor=%s count=%d
event=user.viewed actor=%s user=%s
event=user.deleted actor=%s user=%s role=%s folder_removed=%s
event=file.uploaded user=%s doc_id=%s filename=%s version=1 size=%d path=%s doc_version=%s
event=file.listed user=%s count=%d
event=file.viewed user=%s doc_id=%s filename=%s version=%d
event=file.content_read user=%s doc_id=%s version=%d bytes=%d
event=file.replaced user=%s doc_id=%s filename=%s version=%d doc_version=%s archived=%s source_name=%s
event=file.deleted user=%s doc_id=%s filename=%s
event=curation.requested user=%s doc_id=%s filename=%s version=%d core_version=%s core_filename=%s folder=%s
event=curation.listed user=%s count=%d
event=curation.content_read reviewer=%s doc_id=%s core_version=%s bytes=%d
event=curation.accepted reviewer=%s doc_id=%s owner=%s version=%d core_version=%s core_path=%s
event=curation.rejected reviewer=%s doc_id=%s owner=%s version=%d core_version=%s reason=%r
```

## 7. Python service wrappers

Callable from other backend code (for example a later `ai_proxy`); the routes are thin calls to these.

- `app.users.service`: `create_user, list_users, get_user, delete_user`
- `app.files.service`: `upload, list_files, get_file, get_owned, read_content, replace, delete`
- `app.curation.service`: `request_review, list_pending, read_snapshot, decide` (plus helpers `validate_core_version, core_base_name, core_filename`)

## 8. Quick smoke (from `AI-Harness/`, backend running; `../Knowledge` is the default `KNOWLEDGE_ROOT`)

**Unix/Linux/macOS (Bash):**
```bash
curl -s -X POST http://127.0.0.1:8001/api/users \
  -H "X-User-Id: admin" -H "Content-Type: application/json" \
  -d '{"user_id":"alice","display_name":"Alice","role":"editor"}'

curl -s -X POST http://127.0.0.1:8001/api/users \
  -H "X-User-Id: admin" -H "Content-Type: application/json" \
  -d '{"user_id":"carol","display_name":"Carol","role":"knowledge_curator"}'

DOC_ID=$(curl -s -X POST http://127.0.0.1:8001/api/files \
  -H "X-User-Id: alice" \
  -F "file=@../Knowledge/User-Workspace/test-docs/p1a/travel-policy-v1.md" | jq -r '.doc_id')

curl -s -X POST "http://127.0.0.1:8001/api/files/$DOC_ID/curation" \
  -H "X-User-Id: alice" -H "Content-Type: application/json" \
  -d '{"core_version":"11.12"}'

curl -s http://127.0.0.1:8001/api/curation \
  -H "X-User-Id: carol"

curl -s -X POST "http://127.0.0.1:8001/api/curation/$DOC_ID/accept" \
  -H "X-User-Id: carol" -H "Content-Type: application/json" \
  -d '{"reason":"ok"}'

find ../Knowledge/User-Workspace/alice ../Knowledge/Core-KB -type f
```

**Windows (PowerShell):**
```powershell
$admin = @{ "X-User-Id" = "admin" }
Invoke-RestMethod -Method Post http://127.0.0.1:8001/api/users -Headers $admin -ContentType "application/json" `
  -Body '{"user_id":"alice","display_name":"Alice","role":"editor"}'
Invoke-RestMethod -Method Post http://127.0.0.1:8001/api/users -Headers $admin -ContentType "application/json" `
  -Body '{"user_id":"carol","display_name":"Carol","role":"knowledge_curator"}'
$doc = curl.exe -s -H "X-User-Id: alice" -F "file=@..\Knowledge\User-Workspace\test-docs\p1a\travel-policy-v1.md;filename=travel-policy.md" http://127.0.0.1:8001/api/files | ConvertFrom-Json
Invoke-RestMethod -Method Post "http://127.0.0.1:8001/api/files/$($doc.doc_id)/curation" -Headers @{ "X-User-Id" = "alice" } `
  -ContentType "application/json" -Body '{"core_version":"11.12"}'
Invoke-RestMethod http://127.0.0.1:8001/api/curation -Headers @{ "X-User-Id" = "carol" }
Invoke-RestMethod -Method Post "http://127.0.0.1:8001/api/curation/$($doc.doc_id)/accept" -Headers @{ "X-User-Id" = "carol" } `
  -ContentType "application/json" -Body '{"reason":"ok"}'
Get-ChildItem ..\Knowledge\User-Workspace\alice, ..\Knowledge\Core-KB -Recurse | Select-Object FullName
```

Clean up:

**Unix/Linux/macOS (Bash):**
```bash
rm -rf ../Knowledge/User-Workspace/alice ../Knowledge/User-Workspace/carol
rm -f ../Knowledge/Core-KB/travel-policy_v11.12.md ../Knowledge/Core-KB/registry.json
rm -f backend/data/harness.db
```

**Windows (PowerShell):**
```powershell
Remove-Item ..\Knowledge\User-Workspace\alice, ..\Knowledge\User-Workspace\carol -Recurse
Remove-Item ..\Knowledge\Core-KB\travel-policy_v11.12.md, ..\Knowledge\Core-KB\registry.json
Remove-Item backend\data\harness.db
```
