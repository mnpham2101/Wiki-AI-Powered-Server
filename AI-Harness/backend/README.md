# AI Harness Backend (Phase 1A)

FastAPI controller for users, user documents and Core-KB curation. SQLite stores metadata; files live under `Knowledge/`.
Frontend and AI-service developers: find your endpoint in section 2, send `X-User-Id`, check the role.

## 1. Run

From `AI-Harness/`:

```powershell
Push-Location backend; ..\.venv\Scripts\python run_backend.py
```

`run_backend.py` starts uvicorn on `127.0.0.1:$BACKEND_PORT` with reload. Swagger UI: `http://localhost:8001/docs`.
Health check: `GET /api/health` returns `{"status":"ok","service":"backend"}` (no header needed).
Tests: `Push-Location backend; ..\.venv\Scripts\python -m pytest`.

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
| `POST /api/files` | any role except viewer | multipart `file` | 201 `DocumentOut` (version 1) | `file.uploaded` |
| `GET /api/files` | owner (own list) | - | `[DocumentOut]` | `file.listed` |
| `GET /api/files/{doc_id}` | owner | - | `DocumentOut` | `file.viewed` |
| `GET /api/files/{doc_id}/content` | owner, or AI service with `X-User-Id: <owner_id>` | - | raw bytes; headers `X-Doc-Version`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` | `file.content_read` |
| `PUT /api/files/{doc_id}` | owner | multipart `file` (same extension) | `DocumentOut` (version + 1; old bytes go to `archive/v<N>`) | `file.replaced` |
| `DELETE /api/files/{doc_id}` | owner | - | 204 (also removes archived versions) | `file.deleted` |
| `POST /api/files/{doc_id}/curation` | owner | JSON `{"core_version": "11.12"}` (digits and dots, max 20 chars, else 422) | 201 `CurationOut` (`pending`) | `curation.requested` |
| `GET /api/curation` | knowledge_curator | - | `[CurationOut]` pending, metadata only | `curation.listed` |
| `GET /api/curation/{doc_id}/content` | knowledge_curator | - | frozen snapshot bytes; headers `X-Doc-Version`, `X-Core-Version`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` | `curation.content_read` |
| `POST /api/curation/{doc_id}/accept` | knowledge_curator, not the uploader | JSON `{reason}` (default `""`, max 500) | `CurationOut` (+ `core_path`) | `curation.accepted` |
| `POST /api/curation/{doc_id}/reject` | knowledge_curator, not the uploader | JSON `{reason}` | `CurationOut` | `curation.rejected` |

One curator decides; there is no second approver. A re-request after a decision restarts the snapshot; a second request while `pending` returns 409.

Response shapes:

- `UserOut`: `user_id, display_name, role, workspace_path, created_at`
- `DocumentOut`: `doc_id, owner_id, filename, version, size_bytes, status (uploaded|embedded|failed), path, created_at, updated_at`
- `CurationOut`: `doc_id, owner_id, filename, version, status (pending|accepted|rejected), reviewer_id, reason, core_path, core_version, core_filename, created_at, reviewed_at`

### Core-KB naming

Accepted file name: `<base>_v<core_version><ext>`. `base` is the uploaded stem with any trailing `_v<digits.dots>` removed.
Example: `3gpp_mac_layer_v11.11.pdf` already exists in Core-KB. Alice uploads `3gpp_mac_layer.pdf` and requests review with `core_version` `11.12`.
After accept, Core-KB holds `3gpp_mac_layer_v11.11.pdf` (kept) and `3gpp_mac_layer_v11.12.pdf` (new). Older versions are never deleted.

`Knowledge/Core-KB/registry.json` is `{"documents": [entry, ...]}`; each entry:
`filename, base_name, core_version, current, core_path, source_doc_id, source_owner_id, source_filename, file_version, accepted_by, accepted_at`.
`current` rule: the newly accepted entry has `current: true`; every other entry with the same `base_name` is set to `false`. An entry with the same `filename` is replaced.

## 3. Error codes (E7)

Body is always `{"detail": "<message>"}` for application errors.

| Code | Meaning | Examples |
|---|---|---|
| 400 | bad input | invalid `user_id` or filename, disallowed file type, empty file, replacement with another extension, remove yourself |
| 401 | no or unknown identity | missing `X-User-Id`, unknown user |
| 403 | role or ownership rule | viewer uploads, non-admin manages users, non-curator reviews, uploader reviews own document |
| 404 | not found | unknown user or no review request; documents of other owners also return 404 |
| 409 | conflict | user or filename already exists, review already pending or already decided |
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
  uploads/<filename>                current version
  archive/v<N>/<filename>           replaced versions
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
event=file.uploaded user=%s doc_id=%s filename=%s version=1 size=%d path=%s
event=file.listed user=%s count=%d
event=file.viewed user=%s doc_id=%s filename=%s version=%d
event=file.content_read user=%s doc_id=%s version=%d bytes=%d
event=file.replaced user=%s doc_id=%s filename=%s version=%d archived=%s source_name=%s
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

## 8. Quick smoke (PowerShell, from `AI-Harness/`, backend running; `..\Knowledge` is the default `KNOWLEDGE_ROOT`)

```powershell
$admin = @{ "X-User-Id" = "admin" }
Invoke-RestMethod -Method Post http://localhost:8001/api/users -Headers $admin -ContentType "application/json" `
  -Body '{"user_id":"alice","display_name":"Alice","role":"editor"}'
Invoke-RestMethod -Method Post http://localhost:8001/api/users -Headers $admin -ContentType "application/json" `
  -Body '{"user_id":"carol","display_name":"Carol","role":"knowledge_curator"}'
$doc = curl.exe -s -H "X-User-Id: alice" -F "file=@..\Knowledge\User-Workspace\test-docs\p1a\travel-policy-v1.md;filename=travel-policy.md" http://localhost:8001/api/files | ConvertFrom-Json
Invoke-RestMethod -Method Post "http://localhost:8001/api/files/$($doc.doc_id)/curation" -Headers @{ "X-User-Id" = "alice" } `
  -ContentType "application/json" -Body '{"core_version":"11.12"}'
Invoke-RestMethod http://localhost:8001/api/curation -Headers @{ "X-User-Id" = "carol" }
Invoke-RestMethod -Method Post "http://localhost:8001/api/curation/$($doc.doc_id)/accept" -Headers @{ "X-User-Id" = "carol" } `
  -ContentType "application/json" -Body '{"reason":"ok"}'
Get-ChildItem ..\Knowledge\User-Workspace\alice, ..\Knowledge\Core-KB -Recurse | Select-Object FullName
```

Clean up: `Remove-Item ..\Knowledge\User-Workspace\alice, ..\Knowledge\User-Workspace\carol -Recurse`, delete `..\Knowledge\Core-KB\travel-policy_v11.12.md` and `..\Knowledge\Core-KB\registry.json`, and delete `backend\data\harness.db`.
