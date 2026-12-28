# Phase 1A.4 — Curation Service and API Implementation Report

## Introduction

This report covers two backend tasks that implement document curation as a RESTful API through FastAPI:

**Tasks Covered:**
- **TASK-M1-P1A-07** — Curation Service: Document review workflow with frozen snapshots and Core-KB registration
- **TASK-M1-P1A-08** — Curation API: HTTP endpoints for requesting curation and curator review with separation of duties

**Key Implementation Details:**
- Route layer enforces curator-only role gates via `Depends(require_roles())`
- Service layer implements review workflow with snapshot isolation and Core-KB registration
- Repository layer handles SQL operations on the curation_requests table
- Schemas layer validates input/output with Pydantic models
- Separation of duties: document owners request review; only knowledge_curators decide
- Snapshots frozen in `User-Workspace/{user_id}/curation/{doc_id}/` during review
- Core-KB maintains version registry tracking all accepted documents and their current status
- Each operation is logged with event markers for audit trails

## High-Level Architecture

![Backend Architecture Overview](../assets/backend-architecture-overview.svg)

The five-layer architecture from earlier phases is extended here:

- **Layer 1 (Routes):** HTTP endpoints for requesting curation and curator review (`POST /api/files/{doc_id}/curation`, `POST /api/curation/{doc_id}/accept`)
- **Layer 2 (Deps):** Authentication (X-User-Id header), role-based authorization (curator-only for review), database connection
- **Layer 3 (Service):** Business logic, frozen snapshot creation, Core-KB registration, role separation, logging
- **Layer 4 (Repo):** Raw SQLite queries on the curation_requests table (upsert_pending, list_pending, decide)
- **Layer 5 (Schemas):** Pydantic models `CurationOut`, `ReviewRequestIn`, `ReviewIn` for validation

The Curation service connects to the SQLite database curation_requests table, the filesystem (`Knowledge/User-Workspace/<user_id>/curation/<doc_id>` folders, `Knowledge/Core-KB/`), and coordinates with the Files service to manage document lifecycle through review and acceptance.

---

## Detailed Data Flow Design

### Document Curation Workflow

The curation workflow has three phases:

**Phase 1: Request (Owner initiates)**
- Document owner requests review with optional `core_version` parameter
- If not provided, version extracted from document filename (e.g., `policy_v7.md` → version "7")
- Frozen snapshot created in `curation/{doc_id}/` folder
- Review request stored in database with status "pending"

**Phase 2: Review (Curator inspects)**
- Knowledge curator lists all pending requests
- Curator reads frozen snapshot with both document content and review metadata
- Curator has full view without interference from owner's later edits

**Phase 3: Decide (Curator accepts/rejects)**
- If accepted: snapshot copied to Core-KB with version-specific naming
- Registry updated with metadata (source_doc_id, source_owner_id, version, current flag)
- If rejected: Core-KB unchanged, review marked rejected
- Review metadata persisted in `curation/{doc_id}/review.json`

**File structure during review:**
```
Knowledge/
├── User-Workspace/
│   └── alice/
│       ├── uploads/
│       │   └── lab-safety-handbook.md        (current version, may be replaced during review)
│       ├── archive/
│       └── curation/
│           └── <doc_id>/
│               ├── lab-safety-handbook.md    (frozen snapshot for curator)
│               └── review.json                (review metadata)
└── Core-KB/
    ├── lab-safety-handbook_v7.md             (accepted snapshot)
    ├── 3gpp_mac_layer_v11.11.pdf            (previous version - current=false)
    ├── 3gpp_mac_layer_v11.12.pdf            (latest version - current=true)
    └── registry.json                         (version history and metadata)
```

### Request Review Flow

**Scenario 1: Implicit version from filename**

```
1. Owner uploads: "3gpp_mac_layer_v11.12.pdf"
   ↓
2. Request POST /api/files/{doc_id}/curation with no body or empty {}
   ↓
3. Service extracts filename version: "11.12"
   ↓
4. Frozen snapshot created in curation/{doc_id}/
   ↓
5. Database record: status="pending", core_version="11.12", core_filename="3gpp_mac_layer_v11.12.pdf"
```

**Scenario 2: Explicit version override**

```
1. Owner uploads: "lab-safety-handbook.md"
   ↓
2. Request POST /api/files/{doc_id}/curation with body {"core_version": "7"}
   ↓
3. Service validates version format: digits and dots only, ≤20 chars
   ↓
4. Frozen snapshot created in curation/{doc_id}/
   ↓
5. Database record: status="pending", core_version="7", core_filename="lab-safety-handbook_v7.md"
```

**Scenario 3: Re-request after rejection**

```
1. Initial request accepted or rejected, review folder contains review.json
   ↓
2. Owner requests again with new core_version
   ↓
3. Service deletes old curation folder (shutil.rmtree)
   ↓
4. Fresh snapshot created with new core_version
   ↓
5. New database record: status="pending", core_version updated, previous decision cleared
```

### Curator Review and Decision Flow

**Accept flow:**

```
1. Curator lists pending: GET /api/curation
   ↓
2. Curator inspects snapshot: GET /api/curation/{doc_id}/content
   - Service validates curator role, retrieves rec, reads bytes from frozen snapshot
   - Returns bytes + headers (X-Core-Version, X-Doc-Version, X-Content-Type-Options: nosniff)
   ↓
3. Curator decides: POST /api/curation/{doc_id}/accept with optional reason
   ↓
4. Service executes:
   - Validates curator role
   - Checks rec exists, status is pending, curator != owner (separation of duties)
   - Copies frozen snapshot to Core-KB with core_filename
   - Calls _register_core() to update registry.json
   - Updates database: status="accepted", reviewer_id=curator, reviewed_at=now, core_path=...
   - Writes updated review.json with acceptance details
   ↓
5. Returns CurationOut with status="accepted" and core_path pointing to accepted file
   ↓
6. Event logged: event=curation.accepted reviewer=curator doc_id=... core_path=...
```

**Reject flow:**

```
1-3. Same as accept flow
   ↓
4. Service executes:
   - Validates curator role, rec exists, status pending, curator != owner
   - Core-KB NOT modified (no file copied)
   - Updates database: status="rejected", reviewer_id=curator, reason=..., reviewed_at=now, core_path=NULL
   - Writes updated review.json with rejection details
   ↓
5. Returns CurationOut with status="rejected" and core_path=NULL
   ↓
6. Event logged: event=curation.rejected reviewer=curator doc_id=... reason=...
```

### Core-KB Registry Management

The `Core-KB/registry.json` file maintains version history:

```json
{
  "documents": [
    {
      "filename": "3gpp_mac_layer_v11.11.pdf",
      "base_name": "3gpp_mac_layer",
      "core_version": "11.11",
      "current": false,
      "core_path": "Knowledge/Core-KB/3gpp_mac_layer_v11.11.pdf",
      "source_doc_id": "abc123",
      "source_owner_id": "alice",
      "source_filename": "3gpp_mac_layer_v11.11.pdf",
      "file_version": 1,
      "accepted_by": "carol",
      "accepted_at": "2026-12-17T15:30:00Z"
    },
    {
      "filename": "3gpp_mac_layer_v11.12.pdf",
      "base_name": "3gpp_mac_layer",
      "core_version": "11.12",
      "current": true,
      "core_path": "Knowledge/Core-KB/3gpp_mac_layer_v11.12.pdf",
      "source_doc_id": "abc123",
      "source_owner_id": "alice",
      "source_filename": "3gpp_mac_layer_v11.12.pdf",
      "file_version": 2,
      "accepted_by": "carol",
      "accepted_at": "2026-12-17T16:45:00Z"
    }
  ]
}
```

**Update logic (service.py:_register_core):**
1. Find all existing entries with same base_name
2. Mark them all as `current: false`
3. Add new entry with `current: true`
4. Write updated registry

This allows full version history while tracking which version is current.

### Frozen Snapshot Protection

When a document is under review, the owner may edit/replace it. The curator always reviews the frozen snapshot:

```
1. Owner requests review for doc with version 1
   - Snapshot copied to curation/{doc_id}/lab-safety-handbook.md
   - Database: core_version="7", core_filename="lab-safety-handbook_v7.md"
   ↓
2. Owner edits: PUT /api/files/{doc_id} with new version 2
   - Current uploads/ folder updated
   - Archive versions maintained
   - Curation snapshot NOT affected
   ↓
3. Curator reads content: GET /api/curation/{doc_id}/content
   - Reads from curation/{doc_id}/lab-safety-handbook.md (the original)
   - Returns bytes of version 1 content
   - Header: X-Doc-Version: 1 (original file version)
   - Header: X-Core-Version: 7 (the core_version requested)
   ↓
4. Curator accepts
   - Copies curation/{doc_id}/lab-safety-handbook.md to Core-KB/lab-safety-handbook_v7.md
   - Core-KB now has version 1 of the file, labeled as core_version 7
   ↓
5. Owner re-requests with version 2
   - New snapshot created from current uploads/ (version 2)
   - New request with status="pending", core_version="2"
   - Previous review.json cleared by shutil.rmtree
```

---

## Frontend-to-Backend Curation Operations

#### How the Frontend Calls Backend Curation API

**Example 1: Request Curation Review (Owner)**

```typescript
// Frontend (TypeScript) - owner has uploaded a document
const response = await fetch(`/api/files/${doc_id}/curation`, {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
        'X-User-Id': 'alice'  // Document owner
    },
    body: JSON.stringify({
        core_version: '7'  // Optional; extracted from filename if omitted
    })
});
const review = await response.json();
// {status: "pending", doc_id, owner_id, core_version, core_filename, ...}
```

**Backend execution:**

```
1. HTTP POST /api/files/{doc_id}/curation arrives with body and X-User-Id: alice
   ↓
2. FastAPI extracts X-User-Id header = "alice"
   ↓
3. Runs Depends(current_user):
   - Queries: SELECT * FROM users WHERE user_id='alice'
   - Returns: {"user_id": "alice", "role": "editor", ...}
   ↓
4. Endpoint receives:
   - doc_id = "12af3c"
   - body = ReviewRequestIn(core_version="7")
   - user = {"user_id": "alice", "role": "editor", ...}
   - db = <sqlite3.Connection>
   - s = <BackendSettings>
   ↓
5. Calls service.request_review(db, root, user, doc_id, "7")
   - Calls get_owned() to verify alice owns this document
   - Validates core_version: matches pattern ^\d+(\.\d+)*$
   - Checks for existing pending request → raises Conflict if found
   - Creates curation/{doc_id}/ folder
   - Copies uploads/lab-safety-handbook.md to curation/{doc_id}/lab-safety-handbook.md
   - Inserts into curation_requests: status="pending", core_version="7"
   - Writes review.json with pending decision
   - Logs: event=curation.requested user=alice doc_id=12af3c core_version=7 core_filename=lab-safety-handbook_v7.md
   ↓
6. Returns: CurationOut = {doc_id, owner_id, filename, version, status, core_version, core_filename, ...}
   ↓
7. HTTP 201 Created response sent to frontend
```

**Example 2: List Pending Reviews (Curator only)**

```typescript
// Frontend - curator viewing their queue
const response = await fetch('/api/curation', {
    method: 'GET',
    headers: { 'X-User-Id': 'carol' }  // Knowledge curator
});
const pending = await response.json();  // Array of CurationOut
```

**Backend execution:**

```
1. Same auth chain as above
   ↓
2. Runs Depends(require_roles("knowledge_curator")):
   - Calls current_user(db=...) → validates carol
   - Checks role: "knowledge_curator" in allowed? YES ✓
   ↓
3. Calls service.list_pending(db, curator)
   - Checks curator.role == "knowledge_curator" → Forbidden if not
   - Queries: SELECT ... WHERE status='pending' ORDER BY created_at
   - Logs: event=curation.listed user=carol count=3
   ↓
4. Returns array of pending CurationOut objects
```

**Example 3: Curator Reads Snapshot (Curator only)**

```typescript
// Frontend - curator inspects a pending document
const response = await fetch(`/api/curation/${doc_id}/content`, {
    method: 'GET',
    headers: { 'X-User-Id': 'carol' }  // Curator only
});
const content = await response.arrayBuffer();
const coreVersion = response.headers.get('X-Core-Version'); // "7"
const docVersion = response.headers.get('X-Doc-Version'); // "1"
```

**Backend execution:**

```
1. Runs Depends(require_roles("knowledge_curator"))
   ↓
2. Calls service.read_snapshot(db, root, curator, doc_id)
   - Checks curator.role == "knowledge_curator" → Forbidden if not
   - Gets rec from database
   - Reads frozen snapshot bytes from curation/{owner_id}/{doc_id}/filename
   - Logs: event=curation.content_read reviewer=carol doc_id=...
   ↓
3. Route handler returns Response with:
   - Content bytes (frozen snapshot)
   - Media type guessed from filename
   - Header: X-Core-Version: "7" (the requested core version)
   - Header: X-Doc-Version: "1" (the original file version)
   - Header: X-Content-Type-Options: nosniff (security)
```

**Example 4: Curator Accepts (Curator only)**

```typescript
// Frontend - curator approves document for Core-KB
const response = await fetch(`/api/curation/${doc_id}/accept`, {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
        'X-User-Id': 'carol'  // Curator
    },
    body: JSON.stringify({
        reason: 'Matches lab standard R7'  // Optional
    })
});
const result = await response.json();
// {status: "accepted", core_path: "Knowledge/Core-KB/lab-safety-handbook_v7.md", ...}
```

**Backend execution:**

```
1. Same curator auth chain
   ↓
2. Calls service.decide(db, root, curator, doc_id, accept=True, reason="...")
   - Retrieves rec from database
   - Checks rec.owner_id != curator.user_id (separation of duties)
   - Checks rec.status == "pending"
   - Copies frozen snapshot to Core-KB/core_filename
   - Calls _register_core() to update registry.json
   - Updates curation_requests: status="accepted", reviewer_id=carol, reviewed_at=now
   - Writes review.json with acceptance metadata
   - Logs: event=curation.accepted reviewer=carol doc_id=... core_path=...
   ↓
3. Returns CurationOut with status="accepted"
```

**Example 5: Curator Rejects (Curator only)**

```typescript
// Frontend - curator disapproves document
const response = await fetch(`/api/curation/${doc_id}/reject`, {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
        'X-User-Id': 'carol'
    },
    body: JSON.stringify({
        reason: 'Duplicate of v6'
    })
});
const result = await response.json();
// {status: "rejected", core_path: null, ...}
```

**Backend execution:**
- Same as accept, but Core-KB not modified
- Sets status="rejected", core_path=NULL
- Logs: event=curation.rejected reason=...

**CRUD Summary**

| Operation | Frontend Call | Backend Route | Dependency Chain | Storage Effect |
|-----------|---------------|---|---|---|
| **Request Review** | `POST /api/files/{doc_id}/curation` | `request_review(ReviewRequestIn)` | `current_user()` | Copy snapshot to curation/{doc_id}/, INSERT curation_requests, write review.json |
| **List Pending** | `GET /api/curation` | `list_pending()` | `require_roles("knowledge_curator")` | SELECT curation_requests WHERE status='pending' |
| **Read Snapshot** | `GET /api/curation/{doc_id}/content` | `get_content(doc_id)` | `require_roles("knowledge_curator")` | Read bytes from curation/{owner_id}/{doc_id}/filename |
| **Accept** | `POST /api/curation/{doc_id}/accept` | `accept(ReviewIn)` | `require_roles("knowledge_curator")` | Copy snapshot to Core-KB/, UPDATE curation_requests, UPDATE registry.json |
| **Reject** | `POST /api/curation/{doc_id}/reject` | `reject(ReviewIn)` | `require_roles("knowledge_curator")` | UPDATE curation_requests, write review.json |

---

## Code Breakdown

### Curation Service: Workflow and Separation of Duties

**Core version validation (service.py:20-23):**
```python
def validate_core_version(v: str) -> str:
    if not isinstance(v, str) or len(v) > 20 or not CORE_VERSION_RE.match(v):
        raise BadRequest(f"invalid core_version {v!r}: use digits separated by dots...")
    return v
```

**Request review — frozen snapshot creation (service.py:52-77):**
```python
def request_review(conn, root, owner, doc_id, core_version=None):
    doc = get_owned(conn, owner, doc_id)
    doc_version = doc["doc_version"]
    if core_version is None:
        if doc_version is None:
            raise BadRequest("core_version is required")
        core_version = doc_version
    validate_core_version(core_version)
    # Verify no pending request already exists
    existing = repo.get(conn, doc_id)
    if existing and existing["status"] == "pending":
        raise Conflict("a review is already pending")
    # Create fresh curation folder
    folder = curation_dir(root, owner["user_id"], doc_id)
    if folder.exists():
        shutil.rmtree(folder)  # Clear old review
    folder.mkdir(parents=True)
    # Copy current file as frozen snapshot
    shutil.copy2(uploads_dir(root, owner["user_id"]) / doc["filename"], folder / doc["filename"])
    # Insert pending request
    repo.upsert_pending(conn, doc_id, owner["user_id"], doc["version"], core_version, doc["filename"], now_iso())
    # Persist review metadata
    rec = _get(conn, doc_id)
    write_json(folder / REVIEW_FILE, _review_json(rec))
```

**List pending reviews — curator only (service.py:80-85):**
```python
def list_pending(conn, curator):
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    items = [_with_core_name(r) for r in repo.list_pending(conn)]
    log.info("event=curation.listed user=%s count=%d", curator["user_id"], len(items))
    return items
```

**Separation of duties enforcement (service.py:111-120):**
```python
def decide(conn, root, curator, doc_id, accept, reason=""):
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    rec = _get(conn, doc_id)
    if rec is None:
        raise NotFound("no review request")
    if rec["owner_id"] == curator["user_id"]:
        raise Forbidden("the uploader cannot review their own document")
    if rec["status"] != "pending":
        raise Conflict(f"review already {rec['status']}")
    # Decision logic...
```

**Core-KB registration (service.py:88-96):**
```python
def _register_core(root, entry):
    path = core_kb_dir(root) / REGISTRY_FILE
    registry = read_json(path) if path.exists() else {"documents": []}
    # Remove any existing entry with same filename
    docs = [d for d in registry["documents"] if d["filename"] != entry["filename"]]
    # Mark all entries with same base_name as not current
    for d in docs:
        if d["base_name"] == entry["base_name"]:
            d["current"] = False
    # Add new entry as current
    registry["documents"] = docs + [entry]
    write_json(path, registry)
```

### Curation API: HTTP Endpoints and Role Gates

**All curation routes require curator role (routes.py:10):**
```python
curator_only = require_roles("knowledge_curator")

@router.post("/api/curation/{doc_id}/accept", response_model=CurationOut)
def accept(doc_id, body, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    return service.decide(db, s.knowledge_root, curator, doc_id, accept=True, reason=body.reason)
```

**Content endpoint with version headers (routes.py:24-33):**
```python
@router.get("/api/curation/{doc_id}/content")
def get_content(doc_id, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    rec, data = service.read_snapshot(db, s.knowledge_root, curator, doc_id)
    media_type = mimetypes.guess_type(rec["filename"])[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers={
        "X-Doc-Version": str(rec["version"]),
        "X-Core-Version": rec["core_version"],
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="{rec["filename"]}"',
    })
```

**Why these headers?**
- **X-Doc-Version:** File version at time of snapshot (tracks which version is frozen)
- **X-Core-Version:** Requested core_version (what curator approved/rejected)
- **X-Content-Type-Options: nosniff:** Security header prevents browser MIME-sniffing

---

## Test Coverage

**Test Files:**
- `backend/tests/test_curation_service.py` — 11 unit tests (service layer in isolation)
- `backend/tests/test_curation_api.py` — 6 integration tests (over HTTP)

**Test cases:**

**Service layer (test_curation_service.py):**
1. **Request creates snapshot and pending review** — frozen snapshot written, review.json created with pending decision
2. **Accept copies to Core-KB and updates registry** — file copied, registry entry added with current=true, review.json updated with acceptance details
3. **Snapshot frozen when owner edits during review** — curator sees original content even if owner replaces file
4. **Reject keeps Core-KB empty** — no file copied, core_path=NULL, database marked rejected
5. **Separation of duties enforced** — owner cannot review own doc (Forbidden), non-curator cannot review (Forbidden), curator cannot list if not curator role
6. **Duplicate requests rejected** — raises Conflict if re-request with same doc while pending
7. **Curator reads frozen snapshot** — reads from curation folder, not current uploads
8. **Core version naming** — extracts version from filename or accepts explicit version, formats core_filename correctly
9. **Multiple versions tracked** — registry tracks all versions, marks current=true/false correctly
10. **Re-request after decision** — clears old review folder, creates fresh snapshot with new core_version
11. **Version mismatch validation** — rejects if core_version doesn't match doc's doc_version suffix

**API layer (test_curation_api.py):**
1. **Full accept flow over HTTP** — request→list→read content→accept, verify files in folder, registry updated
2. **Reject over HTTP** — request→reject flow, verify Core-KB untouched
3. **Permission checks** — non-owner cannot request (404), curator cannot list if not curator (403), curator cannot review own doc, cannot re-request while pending (409)
4. **Core version validation** — invalid formats (400), mismatched versions (422), missing required (400)
5. **Defaults to filename version** — extracts version if not provided explicitly
6. **Curator views full document** — reads snapshot with correct headers (X-Core-Version, X-Doc-Version)
7. **Multiple Core-KB versions tracked** — accept v11.11, then accept v11.12, both stored with current flag updated

**Run tests:**
```powershell
cd backend
..\.venv\Scripts\python -m pytest tests/test_curation_service.py tests/test_curation_api.py -v
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

---

## Integration with Other Phases

**Phase 1A Foundation (Tasks P1A-01 to P1A-02):**
- Builds on `deps.py` and `errors.py` from P1A-01
- Uses `workspace.py` helpers from P1A-02 for paths, versioning utilities, folder creation

**Phase 1A Users (Tasks P1A-03 to P1A-04):**
- Depends on Users Service/API; requests identified by user role (knowledge_curator)
- Role-based authorization enforced at route layer

**Phase 1A Files (Tasks P1A-05 to P1A-06):**
- Depends on Files Service/API; documents owned by users, versioning tracked
- Curation creates snapshots from uploaded files

**Phase 1A Curation (Tasks P1A-07 to P1A-08):**
- P1A-07 (Curation Service) implements review workflow with snapshot isolation and Core-KB registration
- P1A-08 (Curation API) wraps P1A-07 with HTTP endpoints and role-based authorization

**Later Phases:**
- P1B uses Curation API to manage document review queue
- Phase 4 (embedding) retrieves documents from Core-KB via registry.json
- Future phases depend on curated knowledge base established here

---

## Commit

### TASK-M1-P1A-07 — Curation Service

**Commit:** `feat(curation): add curation service with snapshot isolation and Core-KB registry [TASK-M1-P1A-07]`

**Files Created:**
- `backend/app/curation/repo.py` — 4 SQL helper functions (get, list_pending, upsert_pending, decide)
- `backend/app/curation/service.py` — 6 service functions (request_review, list_pending, read_snapshot, decide, validate_core_version, core_filename)
- `backend/tests/test_curation_service.py` — 11 unit tests

**What was implemented:**
- `request_review()` creates frozen snapshot in curation folder, validates core_version, stores pending request
- `list_pending()` returns all pending requests (curator-only), enforces role restriction
- `read_snapshot()` retrieves frozen snapshot for curator review, enforces curator-only access
- `decide()` accepts/rejects review with separation of duties (curator != owner), copies to Core-KB on accept
- `_register_core()` maintains version registry with current flag and metadata
- `validate_core_version()` enforces format and length constraints
- `core_filename()` generates versioned filenames for Core-KB storage
- Full test coverage for workflow, role restrictions, snapshot isolation, version management

---

### TASK-M1-P1A-08 — Curation API

**Commit:** `feat(curation): expose curation API with frozen snapshot endpoints [TASK-M1-P1A-08]`

**Files Created:**
- `backend/app/curation/schemas.py` — Pydantic models `CurationOut`, `ReviewRequestIn`, `ReviewIn`
- `backend/app/curation/routes.py` — Five FastAPI routes for curation workflow
- `backend/tests/test_curation_api.py` — 6 integration tests over HTTP

**What was implemented:**
- `CurationOut` response schema: all curation request metadata including core_version, core_filename, status, decision details
- `ReviewRequestIn` input schema: optional core_version with format validation pattern ^\d+(\.\d+)*$
- `ReviewIn` input schema: optional reason (max 500 chars)
- Five routes:
  - `POST /api/files/{doc_id}/curation` — request review (owner only)
  - `GET /api/curation` — list pending reviews (curator only)
  - `GET /api/curation/{doc_id}/content` — read frozen snapshot (curator only)
  - `POST /api/curation/{doc_id}/accept` — accept document (curator only, with optional reason)
  - `POST /api/curation/{doc_id}/reject` — reject document (curator only, with optional reason)
- Routes use `Depends(require_roles("knowledge_curator"))` for curator operations
- Content endpoint returns frozen snapshot with version headers (X-Core-Version, X-Doc-Version)
- Tests verify full workflow, role enforcement, snapshot isolation, registry updates

---

## Objectives Achieved

✅ **M1-R06:** Document curation workflow implemented with snapshot isolation; curators review frozen documents; accepted documents copied to Core-KB with version registry  
✅ **M1-R07:** Curation exposed via `/api/curation` routes; separation of duties enforced (uploader cannot review); curator-only access to review queue and decisions  

**Key principles:**
- **Separation of duties:** Document owners request review; only knowledge_curators decide
- **Frozen snapshots:** Curator reviews isolated snapshot; owner may edit during review without affecting curator's view
- **Version registry:** Core-KB maintains complete version history with current flag
- **Role-based access:** Curator-only endpoints enforced at route layer with `Depends(require_roles())`
- **Audit trail:** Every action logs one event line (`event=curation.requested`, `event=curation.accepted`, etc.)
- **Testable:** Service layer has no FastAPI knowledge; can be unit-tested independently

---

## Summary

**TASK-M1-P1A-07 to M1-P1A-08** implement a complete backend service layer and API for document curation:

- **M1-P1A-07** (Curation Service) establishes review workflow with snapshot isolation, Core-KB registration, and version history tracking
- **M1-P1A-08** (Curation API) wraps the service layer with role-aware HTTP routes and frozen snapshot endpoints

**Architecture achieves:**
- Fail-fast authorization via `Depends(require_roles())` gates — invalid requests rejected at HTTP layer
- Separation of duties enforcement — uploader cannot review own document; curator-only operations
- Frozen snapshot protection — curator reviews isolated snapshot; owner changes don't interfere
- Complete version history — registry tracks all Core-KB versions with current flag and metadata
- Audit trails — every action logged with event markers
- Testable services — business logic independent of HTTP framework
- Role hierarchy — only knowledge_curator can review and decide; editors/viewers can request
