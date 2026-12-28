# Phase 1A.3 — Files Service and API Implementation Report

## Introduction

This report covers two backend tasks that implement file management as a RESTful API through FastAPI:

**Tasks Covered:**
- **TASK-M1-P1A-05** — Files Service: Core file operations (upload, replace, delete) with versioning and archival
- **TASK-M1-P1A-06** — Files API: HTTP endpoints for file CRUD operations with owner-only access control

**Key Implementation Details:**
- Route layer enforces authentication via `Depends(current_user)` and permission checks for file ownership
- Service layer implements detailed file validation, versioning, and archival logic
- Repository layer handles raw SQL operations on the documents table
- Schemas layer validates input/output with Pydantic models
- Each operation is logged with event markers for audit trails
- Files are stored per-user with versioning tracked via `archive/v{N}/` folders
- Multi-part file uploads handled via FastAPI's `UploadFile`

## High-Level Architecture

![Backend Architecture Overview](../assets/backend-architecture-overview.svg)

The five-layer architecture from earlier phases is extended here:

- **Layer 1 (Routes):** HTTP endpoints accepting multipart file uploads (`POST /api/files`, `PUT /api/files/{doc_id}`, etc.)
- **Layer 2 (Deps):** Authentication (X-User-Id header), owner-only authorization checks, database connection
- **Layer 3 (Service):** Business logic, file validation, versioning, archival to `archive/v{N}/`, logging
- **Layer 4 (Repo):** Raw SQLite queries on the documents table (insert, update, delete, list)
- **Layer 5 (Schemas):** Pydantic model `DocumentOut` for validation

The Files service connects to the SQLite database documents table and the filesystem (`Knowledge/User-Workspace/<user_id>/{uploads,archive,curation}` folders). The diagram shows how the three services (Users, Files, Curation) each follow the same five-layer pattern, with the shared SQLite database and filesystem at the base.

---

## Detailed Data Flow Design

### File Upload with Versioning

Files can be uploaded with or without version markers in the filename:
- `travel-policy.md` → stored as-is, `doc_version` = None
- `travel-policy_v2.1.md` → stored as-is, `doc_version` = "2.1" (extracted from filename)

**File structure on disk:**
```
Knowledge/
└── User-Workspace/
    └── alice/
        ├── uploads/
        │   └── travel-policy.md         (current version)
        ├── archive/
        │   ├── v1/
        │   │   └── travel-policy.md     (archived when replaced)
        │   └── v2/
        │       └── travel-policy.md     (archived on second replace)
        └── curation/
```

**Upload flow:**
1. User sends `POST /api/files` with file and X-User-Id header
2. Route layer calls `service.upload()`
3. Service validates:
   - User role in `UPLOADER_ROLES` (system_admin, workspace_admin, editor, knowledge_curator)
   - Filename extension in allowed list (`.md`, `.txt`, `.pdf`, `.html`, `.svg`)
   - File size ≤ max_upload_mb
   - Filename is not already uploaded (no duplicates)
4. Service extracts version from filename: `split_version("policy_v1.2.md")` → ("policy", "1.2")
5. Service creates user workspace if missing: `ensure_user_dirs(root, user_id)`
6. Service writes bytes to `uploads/` folder
7. Service inserts document row in database with `version=1, status="uploaded"`
8. Service logs: `event=file.uploaded user=alice doc_id=12af3c filename=travel-policy.md version=1 size=4921 doc_version=None`

**Replace flow (PUT /api/files/{doc_id}):**
1. Service retrieves current document
2. Validates replacement file keeps same extension: `.md` → `.md` ✓
3. If filename has version suffix, enforces version bump: `policy_v1.0.md` → `policy_v2.0.md` (not `v1.1.md`)
4. Moves current file from `uploads/` to `archive/v{old_version}/`
5. Writes new file to `uploads/`
6. Updates database: increments `version`, updates `doc_version`, updates `path` and `size_bytes`
7. Logs: `event=file.replaced user=alice doc_id=12af3c version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md`

**Delete flow (DELETE /api/files/{doc_id}):**
1. Service retrieves document
2. Deletes current file from `uploads/`
3. Deletes ALL archived versions matching the same base+extension from `archive/v*/`
4. Deletes document row from database
5. Logs: `event=file.deleted user=alice doc_id=12af3c`

### Role-Based Restrictions

**Upload restrictions:**
- **editor, workspace_admin, system_admin, knowledge_curator** can upload
- **viewer** cannot upload (403 Forbidden)

**Access restrictions:**
- Owner can list, view, read content, replace, delete their own files
- Non-owner gets 404 Not Found (never reveals existence)
- AI service reads content by acting as the owner (X-User-Id = owner_id)

---

## Frontend-to-Backend File Operations

#### How the Frontend Calls Backend Files API

**Example 1: Upload File**

```typescript
// Frontend (TypeScript)
const formData = new FormData();
formData.append('file', fileInput.files[0]); // e.g., travel-policy.md

const response = await fetch('/api/files', {
    method: 'POST',
    headers: { 'X-User-Id': 'alice' },
    body: formData
});
const doc = await response.json();
// {doc_id, filename, version, path, size_bytes, ...}
```

**Backend execution:**
```
1. HTTP POST /api/files arrives with multipart/form-data
   ↓
2. FastAPI extracts X-User-Id header = "alice"
   ↓
3. Runs Depends(current_user):
   - Queries: SELECT * FROM users WHERE user_id='alice'
   - Returns: {"user_id": "alice", "role": "editor", ...}
   ↓
4. Endpoint receives:
   - file = UploadFile(filename="travel-policy.md", content_type="text/markdown")
   - user = {"user_id": "alice", "role": "editor", ...}
   - db = <sqlite3.Connection>
   - s = <BackendSettings>
   ↓
5. Calls service.upload(db, root, user, "travel-policy.md", <bytes>, max_bytes)
   - Checks role: editor in UPLOADER_ROLES? YES ✓
   - Validates filename: travel-policy.md extension in allowed? YES ✓
   - Validates size: 4921 bytes < 20 MB? YES ✓
   - Checks duplicate: SELECT * FROM documents WHERE owner_id='alice' AND filename='travel-policy.md'? NO ✓
   - Creates workspace: Knowledge/User-Workspace/alice/{uploads,archive,curation}
   - Writes: Knowledge/User-Workspace/alice/uploads/travel-policy.md
   - Inserts into documents table
   - Logs: event=file.uploaded user=alice doc_id=12af3c filename=travel-policy.md version=1
   ↓
6. Returns: DocumentOut = {doc_id, owner_id, filename, version, path, size_bytes, ...}
   ↓
7. HTTP 201 Created response sent to frontend
```

**Example 2: List Files (Any authenticated user)**

```typescript
// Frontend
const response = await fetch('/api/files', {
    method: 'GET',
    headers: { 'X-User-Id': 'alice' }
});
const fileList = await response.json(); // Array of DocumentOut
```

**Backend execution:**
1. Same auth chain as above
2. `service.list_files(db, user)` queries `SELECT * FROM documents WHERE owner_id='alice' ORDER BY created_at`
3. Logs: `event=file.listed user=alice count=3`
4. Returns array of documents

**Example 3: Read File Content (Owner only)**

```typescript
// Frontend
const response = await fetch('/api/files/{doc_id}/content', {
    method: 'GET',
    headers: { 'X-User-Id': 'alice' }
});
const content = await response.arrayBuffer();
const version = response.headers.get('X-Doc-Version'); // "1" or "2"
```

**Backend execution:**
1. `Depends(current_user)` validates alice
2. `service.read_content(db, root, user, doc_id)`:
   - `get_owned()` queries document, checks owner_id == alice
   - Reads file bytes from uploads folder
   - Returns (doc, bytes)
3. Route handler returns Response with:
   - Content bytes
   - Media type guessed from filename
   - Header: `X-Doc-Version: "1"`
   - Header: `X-Content-Type-Options: nosniff` (security)

**Example 4: Replace File (Owner only)**

```typescript
// Frontend
const formData = new FormData();
formData.append('file', newFileInput.files[0]); // travel-policy_v2.md

const response = await fetch('/api/files/{doc_id}', {
    method: 'PUT',
    headers: { 'X-User-Id': 'alice' },
    body: formData
});
const updated = await response.json();
// {doc_id, version: 2, filename, ...}
```

**Backend execution:**
1. Same auth chain
2. `service.replace(db, root, user, doc_id, "travel-policy_v2.md", <bytes>)`:
   - `get_owned()` retrieves doc, checks owner
   - Validates extension matches: .md == .md ✓
   - Extracts versions: old="policy", old_version=None; new="policy", new_version="2"
   - Moves old file: `uploads/policy.md` → `archive/v1/policy.md`
   - Writes new file: `uploads/policy_v2.md`
   - Updates db: version=2, doc_version="2", filename="policy_v2.md"
   - Logs: `event=file.replaced user=alice doc_id=12af3c version=2 doc_version=2`
3. Returns updated DocumentOut with version=2

**Example 5: Delete File (Owner only)**

```typescript
// Frontend
const response = await fetch('/api/files/{doc_id}', {
    method: 'DELETE',
    headers: { 'X-User-Id': 'alice' }
});
// HTTP 204 No Content
```

**Backend execution:**
1. Same auth chain
2. `service.delete(db, root, user, doc_id)`:
   - `get_owned()` retrieves doc
   - Deletes from `uploads/`
   - Deletes all versions from `archive/v*/`
   - Deletes from documents table
   - Logs: `event=file.deleted user=alice doc_id=12af3c`
3. Returns 204 No Content

**CRUD Summary**

| Operation | Frontend Call | Backend Route | Service Function | Storage Effect |
|-----------|---------------|---|---|---|
| **Upload** | `POST /api/files` | `upload_file(UploadFile)` | `service.upload()` | Write to uploads/, INSERT documents row |
| **List** | `GET /api/files` | `list_files()` | `service.list_files()` | SELECT documents by owner |
| **Get** | `GET /api/files/{doc_id}` | `get_file(doc_id)` | `service.get_file()` | SELECT one document, check owner |
| **Read Content** | `GET /api/files/{doc_id}/content` | `get_content(doc_id)` | `service.read_content()` | Read bytes from uploads/, return with X-Doc-Version header |
| **Replace** | `PUT /api/files/{doc_id}` | `replace_file(UploadFile)` | `service.replace()` | Move old to archive/v{N}/, write new to uploads/, UPDATE row, increment version |
| **Delete** | `DELETE /api/files/{doc_id}` | `delete_file(doc_id)` | `service.delete()` | Delete from uploads/ and all archive/v*/, DELETE row |

---

## Code Breakdown

### Files Service: Versioning and Archival

The Files service manages file lifecycle with version tracking:

**Upload validation (service.py:17-21):**
```python
def _check_payload(data: bytes, max_bytes: int) -> None:
    if not data:
        raise BadRequest("empty file")
    if len(data) > max_bytes:
        raise TooLarge(f"file is {len(data)} bytes; limit is {max_bytes}")
```

**Duplicate detection (service.py:40-42):**
Before upload, check if filename (with same base+extension) exists:
```python
if any((split_version(d["filename"])[0], Path(d["filename"]).suffix.lower()) == (base, ext)
       for d in repo.list_by_owner(conn, owner["user_id"])):
    raise Conflict(f"{name} already exists; use PUT /api/files/{{doc_id}} to replace it")
```

**Replace versioning (service.py:78-109):**
- Extracts version tuples from filenames using `split_version()` and `version_key()`
- Enforces version bump: `v1.0` → `v1.1` or `v2.0`, but not `v1.0` → `v1.0`
- Archives previous version to `archive/v{old_version}/`
- Uses `os.replace()` for atomic filesystem moves
- Updates database with new filename, version counter, and size

**Owner-only access (service.py:24-29):**
```python
def get_owned(conn: sqlite3.Connection, owner: dict, doc_id: str) -> dict:
    """Document of this owner, or 404 (never reveals other users' documents)."""
    doc = repo.get(conn, doc_id)
    if doc is None or doc["owner_id"] != owner["user_id"]:
        raise NotFound("document not found")
    return doc
```

**Complete delete with archival cleanup (service.py:112-120):**
```python
def delete(conn, root, owner, doc_id):
    doc = get_owned(conn, owner, doc_id)
    (uploads_dir(root, owner["user_id"]) / doc["filename"]).unlink(missing_ok=True)
    base, ext = split_version(doc["filename"])[0], Path(doc["filename"]).suffix.lower()
    for old in (user_dir(root, owner["user_id"]) / "archive").glob("v*/*"):
        if old.is_file() and (split_version(old.name)[0], old.suffix.lower()) == (base, ext):
            old.unlink()
    repo.delete(conn, doc_id)
```

### Files API: HTTP Endpoints and Async Upload

**Async file upload handler (routes.py:16-20):**
```python
@router.post("", status_code=201, response_model=DocumentOut)
async def upload_file(file: UploadFile = File(...), user=Depends(current_user),
                      db=Depends(get_db), s=Depends(get_app_settings)):
    data = await file.read()  # ← Async read of file bytes
    return service.upload(db, s.knowledge_root, user, file.filename or "", data, _max_bytes(s))
```

**Content endpoint with headers (routes.py:33-42):**
See [Example file content response](#example-file-content-response) for code walkthrough

**All routes use `Depends(current_user)`:**
- Authentication required for all endpoints (401 if missing/invalid X-User-Id)
- No explicit route-level role gates; ownership enforced at service layer

---

#### Example file content response

```python
@router.get("/{doc_id}/content")
def get_content(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    """Owner only. The AI service calls this with X-User-Id = owner_id (acting for the owner)."""
    doc, data = service.read_content(db, s.knowledge_root, user, doc_id)
    media_type = mimetypes.guess_type(doc["filename"])[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers={
        "X-Doc-Version": str(doc["version"]),
        "Content-Disposition": f'inline; filename="{doc["filename"]}"',
        "X-Content-Type-Options": "nosniff",  # Prevent MIME-sniffing attacks
    })
```

**Why these headers?**
- **X-Doc-Version:** Tells AI service which version of the file it received (for embedding tracking)
- **Content-Disposition:** Browser displays file inline or offers download
- **X-Content-Type-Options: nosniff:** Security header prevents browser from guessing MIME type

---

## Test Coverage

**Test Files:**
- `backend/tests/test_files_service.py` — 7 unit tests (service layer in isolation)
- `backend/tests/test_files_api.py` — 8 integration tests (over HTTP)

**Test cases:**

**Service layer (test_files_service.py):**
1. **Upload saves bytes and metadata** — file written to disk, row inserted, event logged
2. **Replace archives previous version** — v1 moved to archive/v1/, v2 written, version incremented
3. **Second replace creates v2 archive** — third upload creates archive/v2/, confirming multi-version archival
4. **Other users cannot access documents** — bob cannot view/read/delete alice's files (NotFound raised)
5. **Upload rules enforced** — duplicates rejected (409), viewers cannot upload (403), bad filenames (400), size limits (413)
6. **Replace must keep extension** — cannot change .txt to .md (400)
7. **Delete removes all versions** — current + all archived versions deleted, row removed

**API layer (test_files_api.py):**
1. **Upload→View→Replace→Delete flow** — full lifecycle over HTTP, folder structure verified, headers checked
2. **SVG and TXT uploads preserve bytes** — verify binary files stored correctly
3. **Isolation and error codes** — 404 for other users, 403 for viewers, 409 for duplicates, 413 for size, 401 for no auth
4. **AI service reads content** — acts as owner via X-User-Id header
5. **Delete returns 204** — proper HTTP status
6. **Versioned replace enforces version bump** — X_v12.34.55 → X_v12.34.56 ✓, but not → X_v12.34.55 ✗

**Run tests:**
```powershell
cd backend
..\.venv\Scripts\python -m pytest tests/test_files_service.py tests/test_files_api.py -v
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

---

## Integration with Other Phases

**Phase 1A Foundation (Tasks P1A-01 to P1A-02):**
- Builds on `deps.py` and `errors.py` from P1A-01
- Uses `workspace.py` helpers from P1A-02 for file paths, versioning utilities

**Phase 1A Users (Tasks P1A-03 to P1A-04):**
- Depends on Users Service/API; each file is owned by a user
- Uses user role checks for upload permissions

**Phase 1A Files (Tasks P1A-05 to P1A-06):**
- P1A-05 (Files Service) tested in isolation without HTTP; implements versioning, archival, ownership
- P1A-06 (Files API) wraps P1A-05 with HTTP endpoints and dependency injection

**Later Phases:**
- P1B uses Files API to list documents for embedding pipeline
- Embedding service reads content via `/api/files/{doc_id}/content` with X-User-Id = owner_id
- Phase 4 (embedding) retrieves documents via Files API; relies on user ownership for access control

---

## Commit

### TASK-M1-P1A-05 — Files Service

**Commit:** `feat(files): add file service with versioned replace [TASK-M1-P1A-05]`

**Files Created:**
- `backend/app/files/repo.py` — 7 SQL helper functions (insert, get, find_by_filename, list_by_owner, apply_replace, delete)
- `backend/app/files/service.py` — 7 service functions (upload, list_files, get_file, read_content, replace, delete, _check_payload)
- `backend/tests/test_files_service.py` — 7 unit tests

**What was implemented:**
- `upload()` validates payload, checks duplicates, writes to `uploads/`, inserts document row with version=1
- `replace()` archives old file to `archive/v{N}/`, writes new file, enforces version bump, increments version counter
- `delete()` removes from `uploads/` and all archived versions (`archive/v*/`)
- `get_owned()` ensures owner-only access; never reveals other users' documents via 404
- `read_content()` retrieves raw file bytes for the owner
- Full test coverage for versioning, archival, isolation, role restrictions

---

### TASK-M1-P1A-06 — Files API

**Commit:** `feat(files): expose files API with content endpoint [TASK-M1-P1A-06]`

**Files Created:**
- `backend/app/files/schemas.py` — `DocumentOut` Pydantic model
- `backend/app/files/routes.py` — Six FastAPI routes for file CRUD
- `backend/tests/test_files_api.py` — 8 integration tests over HTTP

**What was implemented:**
- Six routes:
  - `POST /api/files` — upload file (authenticated users, role-restricted)
  - `GET /api/files` — list user's documents (authenticated users)
  - `GET /api/files/{doc_id}` — get document metadata (owner only, 404 otherwise)
  - `GET /api/files/{doc_id}/content` — read raw file bytes (owner only, includes X-Doc-Version header)
  - `PUT /api/files/{doc_id}` — replace file (owner only, enforces version bump)
  - `DELETE /api/files/{doc_id}` — delete file and all versions (owner only, returns 204)
- Routes wrap service functions and handle async file uploads via `UploadFile`
- Content endpoint returns proper MIME type and security headers (X-Doc-Version, X-Content-Type-Options: nosniff)
- Tests verify upload→view→replace→delete flow and document isolation

---

## Objectives Achieved

✅ **M1-R03:** File upload, replace with versioning, and delete implemented; files stored per-user with archives  
✅ **M1-R05:** Files exposed via `/api/files` routes; owner-only access control; frontend access through HTTP with header-based auth  

**Key principles:**
- **Owner-only access:** Only the owner can list, view, read, replace, or delete their files; others get 404
- **Role-based upload:** Editors and curators can upload; viewers cannot (403 Forbidden)
- **Versioning:** Files track version counter; replacements optionally encode version in filename (e.g., `policy_v2.0.md`)
- **Archival:** Previous versions moved to `archive/v{N}/` before replacement; all archived versions deleted on file delete
- **Audit trail:** Every action logs one event line (`event=file.uploaded`, `event=file.replaced`, etc.)
- **Testable:** Service layer has no FastAPI knowledge; can be unit-tested independently

---

## Summary

**TASK-M1-P1A-05 to M1-P1A-06** implement a complete backend service layer and API for file management:

- **M1-P1A-05** (Files Service) establishes business logic with versioning, archival, and owner-only access
- **M1-P1A-06** (Files API) wraps the service layer with async file upload endpoints and security headers

**Architecture achieves:**
- Authentication via `Depends(current_user)` — invalid requests rejected at HTTP layer
- Owner-only isolation — users cannot access others' files (404 not found)
- Multi-version history — previous versions archived in `archive/v{N}/`
- Complete audit trails — every action logged with event markers
- Testable services — business logic independent of HTTP framework
- Security hardening — X-Content-Type-Options header prevents MIME-sniffing attacks
