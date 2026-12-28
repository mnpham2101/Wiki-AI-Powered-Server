# Phase 1A.2 — Users Service and API Implementation Report

## Introduction

This report covers two backend tasks that implement user management as a RESTful API through FastAPI:

**Tasks Covered:**
- **TASK-M1-P1A-03** — Users Service: Core user operations (create, list, get, delete) with role-based permission rules
- **TASK-M1-P1A-04** — Users API: `POST/GET/DELETE /api/users` endpoints with role-based authorization

**Key Implementation Details:**
- Route layer enforces basic role gates via `Depends(require_roles())`
- Service layer implements detailed permission rules and business logic
- Repository layer handles raw SQL operations
- Schemas layer validates input/output with Pydantic models
- Each operation is logged with event markers for audit trails
- Requests fail fast at the HTTP/auth layer before hitting business logic

## High-Level Architecture

![Backend Architecture Overview](../assets/backend-architecture-overview.svg)

The diagram illustrates the five-layer architecture:
- **Layer 1 (Routes):** HTTP endpoints accepting requests (`POST/GET/DELETE /api/users`)
- **Layer 2 (Deps):** Authentication (X-User-Id header), role-based authorization, database connection
- **Layer 3 (Service):** Business logic, validation, folder creation, logging
- **Layer 4 (Repo):** Raw SQLite queries with no business logic
- **Layer 5 (Schemas):** Pydantic models `UserCreate`, `UserOut` for validation

The Users service connects to the centralized SQLite database `users` table and the filesystem (`Knowledge/User-Workspace/<user_id>` folders).

---

## Detailed Data Flow Design

### FastAPI Dependency Injection Framework

FastAPI's `Depends()` mechanism enables clean, testable, layered architecture:

```python
# deps.py — Reusable dependencies
def get_db(request: Request) -> sqlite3.Connection:
    return request.app.state.db

def current_user(
    x_user_id: str | None = Header(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    if not x_user_id:
        raise Unauthorized("missing X-User-Id header")
    row = db.execute("SELECT * FROM users WHERE user_id = ?", (x_user_id,)).fetchone()
    if row is None:
        raise Unauthorized("unknown user")
    return dict(row)

def require_roles(*roles: str):
    def _guard(request: Request, user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise Forbidden(f"role {user['role']} is not allowed here")
        return user
    return _guard
```

**How it works:**

1. When a request arrives at an endpoint, FastAPI reads the endpoint's `Depends()` declarations
2. `Depends(get_db)` → FastAPI calls `get_db()` first, extracts the database connection from app state
3. `Depends(current_user)` → FastAPI calls `current_user(db=...)` with the injected database, validates the `X-User-Id` header, queries the database, and returns the authenticated user dict
4. `Depends(require_roles("system_admin"))` → FastAPI calls `require_roles("system_admin")`, which returns a function that depends on `current_user`, checks the role, and either returns the user or raises `Forbidden`

#### Example endpoint execution

```python
@router.post("", status_code=201, response_model=UserOut)
def create_user(
    body: UserCreate,
    actor=Depends(require_roles(*ADMIN_ROLES)),  # ← Runs first
    db=Depends(get_db),                          # ← Runs first
    s=Depends(get_app_settings)                  # ← Runs first
):
    # By the time this runs, all dependencies are injected and validated
    return service.create_user(db, s.knowledge_root, actor, body.user_id, body.display_name, body.role)
```

**Execution order:**
1. `get_db()` → returns database connection
2. `current_user(db=...)` → validates user from `X-User-Id` header
3. `require_roles(*ADMIN_ROLES)(user=...)` → checks role, returns user dict as `actor`
4. `get_app_settings(request)` → returns configuration
5. Endpoint receives `actor`, `db`, `s` and executes business logic

**Benefits:**
- **Separation of concerns:** Authentication, database access, settings are isolated from business logic
- **Reusability:** Same `current_user()` works in 20+ endpoints; no duplicate code
- **Testability:** Dependencies can be mocked in tests
- **Fail-fast:** Invalid requests are rejected before hitting business logic

---

### Frontend-to-Backend User Operations

#### How the Frontend Calls Backend User API

**Example 1: Create User (Admin only)**

```typescript
// Frontend (TypeScript)
const response = await fetch('/api/users', {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
        'X-User-Id': 'admin'  // Authentication header
    },
    body: JSON.stringify({
        user_id: 'alice',
        display_name: 'Alice Nguyen',
        role: 'editor'
    })
});
const newUser = await response.json();
```

**Backend execution:**

```
1. HTTP POST /api/users arrives with body and X-User-Id: admin
   ↓
2. FastAPI extracts X-User-Id header = "admin"
   ↓
3. Runs Depends(require_roles(*ADMIN_ROLES)):
   - Calls get_db() → gets database connection
   - Calls current_user(x_user_id="admin", db=...) 
     - Queries: SELECT * FROM users WHERE user_id='admin'
     - Returns: {"user_id": "admin", "role": "system_admin", ...}
   - Checks role: "system_admin" in ADMIN_ROLES? YES ✓
   ↓
4. Endpoint receives:
   - actor = {"user_id": "admin", "role": "system_admin", ...}
   - db = <sqlite3.Connection>
   - s = <BackendSettings>
   - body = UserCreate(user_id="alice", display_name="Alice Nguyen", role="editor")
   ↓
5. Calls service.create_user(db, root, actor, "alice", "Alice Nguyen", "editor")
   - Validates user_id format (3-40 chars, a-z 0-9 _ -)
   - Checks actor has permission to create "editor" role
   - Checks not duplicate: SELECT * FROM users WHERE user_id='alice'
   - Creates folders: Knowledge/User-Workspace/alice/{uploads,archive,curation}
   - Inserts into users table
   - Writes profile.json with created_by="admin"
   - Logs: event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice
   ↓
6. Returns: UserOut = {"user_id": "alice", "role": "editor", "workspace_path": "Knowledge/User-Workspace/alice", ...}
   ↓
7. HTTP 201 Created response sent to frontend
```

**Example 2: List Users (Admin only)**

```typescript
// Frontend
const response = await fetch('/api/users', {
    method: 'GET',
    headers: { 'X-User-Id': 'admin' }
});
const userList = await response.json();  // Array of UserOut
```

**Backend execution:**
1. Same auth chain as above
2. `service.list_users(db, actor)` queries `SELECT * FROM users ORDER BY created_at`
3. Logs: `event=user.listed actor=admin count=5`
4. Returns array of users

**Example 3: Get Own Profile (Any authenticated user)**

```typescript
// Frontend
const response = await fetch('/api/users/alice', {
    method: 'GET',
    headers: { 'X-User-Id': 'alice' }
});
const myProfile = await response.json();
```

**Backend execution:**
1. `Depends(current_user)` validates alice
2. `service.get_user(db, actor, user_id="alice")` checks:
   - If actor.user_id == user_id OR actor.role in ADMIN_ROLES → allow
   - Else → raise Forbidden
3. Query user, return UserOut

**Example 4: Delete User (Admin only)**

```typescript
// Frontend
const response = await fetch('/api/users/alice', {
    method: 'DELETE',
    headers: { 'X-User-Id': 'admin' }
});
// HTTP 204 No Content
```

**Backend execution:**
1. Same admin auth chain
2. `service.delete_user(db, root, actor, user_id="alice")`
   - Checks actor.user_id != "alice" (cannot remove yourself)
   - Checks actor has permission to remove target's role
   - DELETE from users table (cascade deletes documents, curation_requests)
   - Remove entire folder: `Knowledge/User-Workspace/alice/`
   - Logs: `event=user.deleted actor=admin user=alice role=editor folder_removed=True`
3. HTTP 204 No Content response

**CRUD Summary**

| Operation | Frontend Call | Backend Route | Dependency Chain | Storage Effect |
|-----------|---------------|---------------|------------------|-----------------|
| **Create User** | `POST /api/users` | `create_user(UserCreate)` | `require_roles(*ADMIN_ROLES)` | INSERT users, mkdir folders, write profile.json |
| **List Users** | `GET /api/users` | `list_users()` | `require_roles(*ADMIN_ROLES)` | SELECT users, return list |
| **Get User** | `GET /api/users/{id}` | `get_user(user_id)` | `current_user()` | SELECT user, check role rules |
| **Delete User** | `DELETE /api/users/{id}` | `delete_user(user_id)` | `require_roles(*ADMIN_ROLES)` | DELETE user row, rmtree workspace folder |

---

## Code Breakdown

### Users API: Dual-Layer Authorization

Authorization is enforced at two levels:

**Layer 1: Route-level (Coarse-grained in routes.py):**
- `Depends(require_roles(*ADMIN_ROLES))` gates all user management endpoints
- Only `system_admin` and `workspace_admin` pass; others get 403 Forbidden immediately
- Rejects requests before business logic runs
- See [Example endpoint execution:](#example-endpoint-execution) for code walkthrough


**Layer 2: Service-level (Fine-grained in services.py):**
- `_check_admin_may_manage()` enforces role hierarchy:

```python
def _check_admin_may_manage(actor: dict, target_role: str) -> None:
    if actor["role"] not in ADMIN_ROLES:
        raise Forbidden("only system_admin or workspace_admin manage users")
    if target_role in PRIVILEGED_ROLES and actor["role"] != "system_admin":
        raise Forbidden(f"only system_admin can manage role {target_role}")
```

**Permission Rules:**
- **system_admin** can create/remove any role (including other system_admins)
- **workspace_admin** can create/remove `editor` and `viewer` only; cannot touch `knowledge_curator`, `workspace_admin`, or `system_admin`
- **editor, viewer, knowledge_curator** cannot create/remove users (blocked at Layer 1)

**Create User Flow (service.py):**
1. Pydantic validates input (user_id, display_name, role)
2. `_check_admin_may_manage()` verifies actor can assign target role
3. `validate_user_id()` ensures `a-z 0-9 _ -` and not in reserved list (e.g., `test-docs`)
4. `repo.get(user_id)` checks for duplicates → raises Conflict if exists
5. `ensure_user_dirs()` creates `Knowledge/User-Workspace/alice/{uploads,archive,curation}` folders  (Task TASK-M1-P1A-02)
6. `repo.insert()` inserts into users table
7. `write_json()` writes profile.json with `created_by` audit field
8. Event logged: `event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice`

**Delete User Flow (service.py):**
1. `repo.get(user_id)` to verify user exists
2. `_check_admin_may_manage()` checks actor permission
3. Special check: raise BadRequest if user tries to remove themselves
4. `repo.delete()` removes from users table (database cascade deletes related documents and curation_requests)
5. `remove_user_dir()` deletes entire `Knowledge/User-Workspace/{user_id}` folder
6. Event logged: `event=user.deleted actor=admin user=alice role=editor folder_removed=True`

---

## Test Coverage

**Test File:** `backend/tests/test_users_api.py`

**5 Test Cases:**
1. **Admin creates user** — POST succeeds, profile.json written, row in database
2. **Role rules enforced** — workspace_admin cannot create curator; editor cannot create users; workspace_admin can create editor
3. **Auth and validation errors** — missing header (401), unknown user (401), duplicate user_id (409), bad user_id format (400), unknown role (422)
4. **List and get operations** — list returns all users; get returns own profile; non-admin cannot list
5. **Admin removes user** — DELETE succeeds, folder removed, row deleted; cannot self-delete

**Run tests:**
```powershell
cd backend
..\.venv\Scripts\python -m pytest tests\test_users_api.py -v
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

---

## Integration with Other Phases

**Phase 1A Foundation (Tasks P1A-01 to P1A-02):**
- Builds on `deps.py` and `errors.py` from P1A-01
- Uses `workspace.py` helpers from P1A-02 for user_id validation and folder paths

**Phase 1A Users (Tasks P1A-03 to P1A-04):**
- P1A-03 (Users Service) tested in isolation without HTTP; implements business logic and permission rules
- P1A-04 (Users API) wraps P1A-03 with HTTP endpoints and dependency injection

**Later Phases:**
- P1B uses Users API to verify identity of chat requesters
- Downstream phases depend on user accounts and permission enforcement established here

---

## Commit

### TASK-M1-P1A-03 — Users Service

**Commit:** `feat(users): add user service with role-based permission rules [TASK-M1-P1A-03]`

**Files Created:**
- `backend/app/users/repo.py` — 4 SQL helper functions (get, insert, delete, list)
- `backend/app/users/service.py` — 4 service functions (create_user, list_users, get_user, delete_user)
- `backend/tests/test_users_service.py` — 5 unit tests

**What was implemented:**
- `create_user()` validates user_id format, checks permissions, creates workspace folders, inserts into database
- `list_users()` returns all users (admin-only via service parameter checks)
- `get_user()` retrieves a single user with permission checks
- `delete_user()` removes user from database and deletes workspace folder
- `_check_admin_may_manage()` enforces role hierarchy (system_admin > workspace_admin > others)
- Full test coverage for permission rules, duplicate detection, folder creation

---

### TASK-M1-P1A-04 — Users API

**Commit:** `feat(users): expose add, list and remove user API [TASK-M1-P1A-04]`

**Files Created:**
- `backend/app/users/schemas.py` — Pydantic models `UserCreate`, `UserOut`
- `backend/app/users/routes.py` — Four FastAPI routes for user CRUD
- `backend/tests/test_users_api.py` — 5 integration tests over HTTP

**What was implemented:**
- `UserCreate` input schema: `user_id`, `display_name`, `role` (default: "viewer")
- `UserOut` response schema: all user metadata including `workspace_path`, `created_at`
- Four routes:
  - `POST /api/users` — create user (admin only)
  - `GET /api/users` — list users (admin only)
  - `GET /api/users/{user_id}` — get one user (self or admin)
  - `DELETE /api/users/{user_id}` — delete user (admin only)
- Routes use `Depends(require_roles(*ADMIN_ROLES))` to restrict endpoints
- Tests verify role rules, auth errors, database persistence, and profile.json creation

---

## Objectives Achieved

✅ **M1-R02:** Admin can create/remove users with role-based permission checking; workspace folders created on creation; deleted on removal  
✅ **M1-R04:** User management exposed via `/api/users` routes; frontend access only through HTTP with header-based auth  

**Key principles:**
- **Role-based access control:** Only admins can manage users; workspace_admin restricted to editor/viewer roles
- **Fail-fast validation:** Role checks happen in `Depends()`; invalid requests never reach business logic
- **Audit trail:** Every action logs one event line (`event=user.created`, `event=user.deleted`, etc.)
- **Testable:** Service layer has no FastAPI knowledge; can be unit-tested independently

---

## Summary

**TASK-M1-P1A-03 to M1-P1A-04** implement a complete backend service layer and API for user management:

- **M1-P1A-03** (Users Service) establishes business logic with role-based permission rules and workspace folder management
- **M1-P1A-04** (Users API) wraps the service layer with role-aware HTTP routes and FastAPI dependency injection

**Architecture achieves:**
- Fail-fast validation via `Depends()` gates — invalid requests rejected at HTTP layer
- Dual-layer authorization — coarse-grained route-level (require_roles), fine-grained service-level (_check_admin_may_manage)
- Complete audit trails — every action logged with event markers
- Testable services — business logic independent of HTTP framework
- Role hierarchy enforcement — system_admin > workspace_admin > editor/viewer
