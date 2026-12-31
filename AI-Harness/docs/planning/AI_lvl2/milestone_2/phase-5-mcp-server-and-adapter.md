# Phase 5 — MCP server (FastMCP) and the LangChain MCP adapter (Milestone 2)

> Requirements: M2-R5.1 – M2-R5.8 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-5--mcp-server-fastmcp-and-the-langchain-mcp-adapter)) · Level-2: CORE-06, AI-10, AI-23.1, BE-05 §5.4 · Design notes: host/client/server roles; `mcp.server.fastmcp.FastMCP`; `@mcp.tool()` and `@mcp.resource()`; streamable HTTP; `MultiServerMCPClient` / `load_mcp_tools(server_name=…, tool_name_prefix=True)`; the adapter translates and is not a security boundary; identity and authorisation at the server, deny by default; failures as explicit data · Depends on: P1, P2-02, P2-05, P4-02 · Effort: M

## 1. Introduction

### What this phase changes and why

An MCP server with a few narrow tools, connected to a LangChain agent through the adapter, gives this project two things:

1. **External clients** (MCP Inspector, Claude Desktop, IDE agents) can use the wiki through a standard protocol instead of private REST calls.
2. **The AI service's own agent** (Phase 6) gets its data tools from the same server, so a tool is defined once and every caller goes through the same identity, limit and audit checks.

Where it runs: **in the backend**, mounted at `/mcp`. The backend is the only public surface (D1), owns the users table (identity) and the services the tools wrap (files, the ask proxy, later retrieval). The protocol does not authorise anyone, so each tool resolves the caller from the HTTP request headers, checks the role, and denies by default. No tool takes a `user_id` argument: an identity argument would let the model (or an external client) choose whose data a tool reads, which is exactly what the Knowledge Isolation Principle and the M1 per-user collections (`user_<id>`) exist to prevent.

The AI service is an MCP **client**: `langchain-mcp-adapters` loads the backend's tools per request with the end user's headers, keeps only allow-listed names, and turns an outage into a controlled `MCP_UNAVAILABLE` result.

### Inputs

| Input | From |
|---|---|
| `users` table, `files` service (`list`, `get` with owner check), `AIClient.rag_query` (with `session_id` from P1-03) | M1 P1A, P1B, P1-03 |
| `backend/app/ai_proxy/relay.py::audit_guard` (shared audit of a guarded reply) | P2-05 |
| `admit(db, user, kind, chars)`, `usage_repo.record` | P4-02, P4-04 |
| `audit_repo.append`, service token | P2-01, P2-02 |
| Active topic profile (`topics.repo.active`) | P3-01 |
| `/ai/retrieve` with the P2-08 identity rule | M1 P5, P2-08 |

### Outputs

| Output | Used by |
|---|---|
| FastMCP server `ai-wiki` at `http://127.0.0.1:8001/mcp` (streamable HTTP) | MCP clients, P6 |
| Tools `whoami`, `list_my_documents`, `get_my_document`, `ask_wiki`, `get_active_topics`, `search_knowledge`; resources `wiki://policy/topics`, `wiki://me/limits` | P6, external clients |
| `tool_invocations` table | Operations, P6 |
| `AI/ai_service/tools/mcp_client.py::load_wiki_tools(ctx)` | P6-04 |

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Tool surface | none | FastMCP server mounted in the backend at `/mcp`, `MCP_ENABLED` flag, loopback | Standard protocol, official library, one public surface | R5.1 |
| 2 | Caller identity | n/a | `X-User-Id` + (`X-Service-Token` from the AI service, or `MCP_TOKEN` for external clients) read from the MCP HTTP request; user looked up in SQLite; role checked per tool | The server owns authorisation | R5.2 |
| 3 | Tool design | n/a | narrow, read-only, no identity args; another user's `doc_id` → "not found" | Least privilege; no existence leak | R5.3 |
| 4 | Limits and guards | n/a | `ask_wiki` → `admit(kind="ask")` + `AIClient.rag_query` (the same AskPipeline as `/api/ask`, all guards) + ledger (`endpoint="mcp.ask_wiki"`) | MCP is not a side door around Goals 2–4; one question path (S5) | R5.4 |
| 5 | Audit | n/a | `tool_invocations` row per call, args as digest | Who ran what, without storing content | R5.5 |
| 6 | LangChain side | n/a | `load_mcp_tools(None, connection=…, server_name="wiki", tool_name_prefix=True)`; allowlist; collision check; per-request headers | Same tools for MCP clients and the agent (CORE-06) | R5.6 |
| 7 | Failure | n/a | tool wrapper returns `{"error": "MCP_UNAVAILABLE", "message", "hint"}` | Degrade, don't crash | R5.7 |
| 8 | Evidence | n/a | integration test with a live backend; Inspector walkthrough; tool catalogue | Evidence: valid, invalid, unavailable calls | R5.8 |

### 2.1 Server, mounting and identity

```python
# backend/app/mcp_server/server.py
from mcp.server.fastmcp import Context, FastMCP

mcp = FastMCP("ai-wiki", instructions=(
    "Read-only tools for the AI Harness engineering wiki. Every call acts as the authenticated user; "
    "you can only see that user's own documents and the shared core knowledge."),
    stateless_http=True, streamable_http_path="/")
```

Mounting (`backend/app/main.py`), only when `MCP_ENABLED=true` (default `true` in `.env.example`):

```python
from contextlib import asynccontextmanager
from app.mcp_server.server import mcp

@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="AI Harness Backend", lifespan=lifespan)   # lifespan only when MCP is enabled
app.mount("/mcp", mcp.streamable_http_app())
```

Identity helper used by every tool:

```python
# backend/app/mcp_server/identity.py
import hmac

def caller(ctx: Context, db, settings, min_role: str) -> dict:
    headers = ctx.request_context.request.headers          # Starlette request of the MCP HTTP call
    token = headers.get("x-service-token") or headers.get("x-mcp-token")
    expected = {t for t in (settings.ai_service_token, settings.mcp_token) if t}
    if not token or not any(hmac.compare_digest(token, e) for e in expected):
        raise PermissionError("unauthenticated MCP caller")
    user = users_repo.get(db, headers.get("x-user-id", ""))
    if user is None:
        raise PermissionError("unknown user")
    if ROLE_RANK[user["role"]] < ROLE_RANK[min_role]:
        raise PermissionError(f"role {user['role']} may not use this tool")
    return user
```

`ROLE_RANK = {"viewer": 0, "editor": 1, "workspace_admin": 2, "knowledge_curator": 3, "system_admin": 4}` is defined in `identity.py` (the role names of `deps.py::ROLES`). It only gates MCP tools; agent tools are gated by the agent profiles (contract C9, P6-01). Every M2 tool has `min_role="viewer"`, so the rank exists for later write tools. A `PermissionError` becomes an MCP tool error (`isError: true`) with that message. Research step: confirm `ctx.request_context.request`, `stateless_http` and `streamable_http_path` against the installed `mcp` version in P5-01 and record it.

The DB connection and settings come from the FastAPI app state; the server module gets them through a small `bind(app)` call in `create_app` (no globals beyond the `mcp` instance).

### 2.2 Tools and resources

| Tool | Min role | Arguments | Returns | Wraps |
|---|---|---|---|---|
| `whoami` | viewer | — | `{user_id, display_name, role, topic_profile}` | users repo, topics repo |
| `list_my_documents` | viewer | `status: str \| None` | `[{doc_id, filename, version, status, updated_at}]` (own only) | `files.service.list_files(db, user)` |
| `get_my_document` | viewer | `doc_id: str` | metadata, or `{"error": "NOT_FOUND"}` for missing **or** another user's id | `files.service.get_file` |
| `ask_wiki` | viewer | `question: str` (≤ role max chars), `session_id: str \| None` | `{answer, sources, session_id, guard}` | `admit(kind="ask")` → `AIClient.rag_query` → `audit_guard` → `usage_repo.record` |
| `get_active_topics` | viewer | — | `{profile_id, name, allowed_topics}` | topics repo |
| `search_knowledge` | viewer | `query: str`, `k: int = 4` (1–8) | `[{label, source, owner_type, snippet}]` | `AIClient.retrieve` (scope from identity) |

| Resource | Content |
|---|---|
| `wiki://policy/topics` | active profile name and allowed topics (read-only text) |
| `wiki://me/limits` | caller's effective limits and today's quota status |

`ask_wiki` is for external MCP clients. It is **not** offered to the Phase 6 agent, because it would nest a full knowledge turn (retrieval, model call, guards) inside an agent turn (README open question 5).

### 2.3 Tool audit

```sql
CREATE TABLE IF NOT EXISTS tool_invocations (
  invocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL, user_id TEXT NOT NULL, tool TEXT NOT NULL,
  via TEXT NOT NULL,                 -- mcp_external | mcp_agent
  args_digest TEXT NOT NULL,         -- sha256 of canonical JSON args, first 16 hex
  args_bytes INTEGER NOT NULL,
  ok INTEGER NOT NULL, error TEXT NOT NULL DEFAULT '',
  ms INTEGER NOT NULL, request_id TEXT NOT NULL DEFAULT ''
);
```

`via` is `mcp_agent` when the caller used `X-Service-Token` (the AI service), else `mcp_external`. A denied call (`PermissionError`) also writes `audit_log` action `security.tool_denied`.

### 2.4 Client side (AI service)

```python
# AI/ai_service/tools/mcp_client.py
from langchain_mcp_adapters.tools import load_mcp_tools

AGENT_ALLOWLIST = {"wiki_whoami", "wiki_list_my_documents", "wiki_get_my_document",
                   "wiki_get_active_topics", "wiki_search_knowledge"}


def connection_for(ctx, settings) -> dict:
    return {"transport": "streamable_http", "url": settings.backend_mcp_url,
            "headers": {"X-User-Id": ctx.user_id, "X-Service-Token": settings.ai_service_token,
                        "X-Request-Id": ctx.request_id}}


async def load_wiki_tools(ctx, settings, loader=load_mcp_tools) -> list:
    try:
        tools = await loader(None, connection=connection_for(ctx, settings),
                             server_name="wiki", tool_name_prefix=True)
    except Exception as exc:                     # backend down, transport error
        log.warning("event=mcp.unavailable error=%s request_id=%s", type(exc).__name__, ctx.request_id)
        return []
    names = [t.name for t in tools]
    if len(names) != len(set(names)):
        raise RuntimeError(f"MCP tool name collision: {names}")
    return [safe(t) for t in tools if t.name in AGENT_ALLOWLIST]
```

`safe(tool)` wraps `ainvoke` so an exception during a call returns `{"error": "MCP_UNAVAILABLE", "message": "<type>: <msg>", "hint": "Retry later or answer without this tool."}`. The transport key (`"streamable_http"` vs `"http"`) is verified against the installed adapter in P5-01. New settings: `BACKEND_MCP_URL=http://127.0.0.1:8001/mcp/`.

### 2.5 Verification evidence

- Backend unit tests call the tool functions directly with a fake `Context` (headers dict) — fast, no network.
- One integration test (`@pytest.mark.integration`) starts the backend with `uvicorn` in a thread on a free port, then uses `langchain_mcp_adapters` to list and call tools: one valid call, one invalid (bad `doc_id`), one unauthenticated, and one "unavailable" (server stopped).
- Manual: MCP Inspector (`npx @modelcontextprotocol/inspector`) → transport Streamable HTTP → URL `http://127.0.0.1:8001/mcp/` → headers `X-User-Id: editor`, `X-MCP-Token: <MCP_TOKEN>` → list tools → call `list_my_documents`.

## 3. Data path

```
External MCP client ──(X-User-Id, X-MCP-Token)──┐
AI service agent (P6) ──(X-User-Id, X-Service-Token, X-Request-Id)──┤
                                                                    ▼
backend /mcp  FastMCP "ai-wiki" ── caller(): token ✔, user ✔, role ✔ ── tool body ── existing services
                                      │ denied → tool error + audit_log            │
                                      └──────────── tool_invocations row ◄──────────┘
ask_wiki ── admit(kind="ask") (P4) ── AIClient.rag_query ── AskPipeline (P2/P3 guards) ── usage_ledger
```

## 4. Tasks

### TASK-M2-P5-01 — Add the MCP libraries and verify their APIs

- **Traces:** M2-R5.1
- **Objective:** `mcp>=1.0` in the backend, `langchain-mcp-adapters>=0.3` (+ `mcp`) in the AI service; a short "verified APIs" note.
- **Files:** modify `backend/requirements.txt`, `AI/requirements.txt`; create `docs/planning/AI_lvl2/milestone_2/notes/mcp-api-check.md` (installed versions; confirmed names: `FastMCP(..., stateless_http=, streamable_http_path=)`, `streamable_http_app()`, `session_manager.run()`, `Context.request_context.request`, adapter transport key, `load_mcp_tools` signature; date checked).
- **Tests:** `backend/tests/test_isolation.py` still passes (it does not ban `mcp`); add `test_mcp_importable` in both suites.
- **Verify:** `pip install -r requirements.txt` in both venvs; both suites green.
- **Commit:** `chore(deps): add mcp and langchain-mcp-adapters [TASK-M2-P5-01]`

### TASK-M2-P5-02 — FastMCP server mounted at `/mcp` with caller identity

- **Traces:** M2-R5.1, M2-R5.2
- **Objective:** server mounted behind `MCP_ENABLED`; `caller()` enforces token, user and role.
- **Files:** create `backend/app/mcp_server/__init__.py`, `server.py`, `identity.py`, `backend/tests/test_mcp_identity.py`; modify `backend/app/main.py`, `backend/app/config.py` (`mcp_enabled`, `mcp_token` with `repr=False`), `.env.example` (`MCP_ENABLED=true`, `MCP_TOKEN=`).
- **Tests:** fake `Context` helper (`SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers={...})))`): no token → `PermissionError`; wrong token; unknown user; viewer on an editor-level tool; valid service token and valid `MCP_TOKEN` both pass. App test: `MCP_ENABLED=false` → `/mcp` 404; `true` → `POST /mcp/` with an `initialize` JSON-RPC body returns a result (TestClient inside the lifespan).
- **Verify:** backend suite green.
- **Commit:** `feat(mcp): mount FastMCP server with caller identity [TASK-M2-P5-02]`

### TASK-M2-P5-03 — Read-only tools and resources

- **Traces:** M2-R5.2, M2-R5.3, M2-R5.4
- **Objective:** the five tools other than `search_knowledge` and the two resources of §2.2.
- **Files:** create `backend/app/mcp_server/tools.py`, `backend/app/mcp_server/resources.py`, `backend/tests/test_mcp_tools.py`.
- **Changes (two examples):**

```python
@mcp.tool()
def list_my_documents(ctx: Context, status: str | None = None) -> list[dict]:
    """List the calling user's own uploaded documents (never other users')."""
    user = caller(ctx, *deps(), min_role="viewer")
    rows = files_service.list_files(db(), user)
    return [{k: r[k] for k in ("doc_id", "filename", "version", "status", "updated_at")}
            for r in rows if status is None or r["status"] == status]


@mcp.tool()
def ask_wiki(ctx: Context, question: str, session_id: str | None = None) -> dict:
    """Ask the wiki a question as the calling user. Topic and isolation guardrails apply."""
    user = caller(ctx, *deps(), min_role="viewer")
    admit(db(), user, "ask", len(question))
    data = ai_client().rag_query(user["user_id"], question, session_id=session_id)
    audit_guard(db(), user, data)
    usage_repo.record(db(), user, data.get("request_id", ""), "mcp.ask_wiki", outcome_of(data), data.get("usage", {}))
    return {"answer": data["answer"], "sources": data.get("sources", []),
            "session_id": data.get("session_id"), "guard": data.get("guard")}
```

`TooManyRequests`/`BadRequest` from `admit` become tool errors with the same message as REST.

- **Tests:** `list_my_documents` as editor returns only editor's docs (seed one doc for editor and one for viewer); `get_my_document` with viewer's doc id as editor → `NOT_FOUND` (same as a random id); `ask_wiki` with a fake AI client: normal reply, blocked cross-user reply passes `guard` through and the audit row is written by the shared helper `app/ai_proxy/relay.py::audit_guard` (P2-05, also used by `routes_ask.py`); the fake receives `rag_query` with the caller's id and `session_id`; ledger row has `endpoint="mcp.ask_wiki"` and the admission kind is `ask`; rate limit hit → tool error; `whoami` and resources return the caller's data only; tool list snapshot (names and input schemas contain no `user_id`).
- **Verify:** backend suite green.
- **Commit:** `feat(mcp): add read-only wiki tools and resources [TASK-M2-P5-03]`

### TASK-M2-P5-04 — Tool invocation audit

- **Traces:** M2-R5.5
- **Objective:** every tool call writes `tool_invocations`; denials also write `audit_log`.
- **Files:** modify `backend/app/db.py`; create `backend/app/mcp_server/audit.py` (decorator `audited(tool_name)`), apply it in `tools.py`; tests.
- **Changes:** the decorator measures ms, computes `args_digest = sha256(json.dumps(args, sort_keys=True)).hexdigest()[:16]`, catches `PermissionError` to add the audit row, re-raises, and always writes the invocation row in `finally`.
- **Tests:** one row per call with ok/error and `via`; args never stored raw (search the DB for the question text → not found); denial → `security.tool_denied` audit row.
- **Verify:** backend suite green.
- **Commit:** `feat(mcp): audit every MCP tool invocation [TASK-M2-P5-04]`

### TASK-M2-P5-05 — `search_knowledge` tool

- **Traces:** M2-R5.3
- **Depends on:** P2-08 (`/ai/retrieve` identity rule), P5-03.
- **Objective:** evidence search tool over the caller's scope (own + core).
- **Files:** modify `backend/app/ai_client.py` (`retrieve(user_id, query, k)` → `POST /ai/retrieve` with headers; reverses M1 X14), `backend/app/mcp_server/tools.py`; tests.
- **Changes:** `k` clamped to 1–8; result items trimmed to `snippet` ≤ 500 chars; label `[D<n>]`/`[K<n>]` as in M1; admission `kind="ask"` (counts as one request, 0 tokens unless embeddings are metered later).
- **Tests:** fake AI client receives no `user_id` in the body and the caller's `X-User-Id` header; results tagged `owner_type`; `k=50` → 8.
- **Verify:** backend suite green.
- **Commit:** `feat(mcp): add scoped search_knowledge tool [TASK-M2-P5-05]`

### TASK-M2-P5-06 — LangChain MCP adapter in the AI service

- **Traces:** M2-R5.6, M2-R5.7
- **Objective:** `load_wiki_tools(ctx)` as in §2.4 with allowlist, collision check and safe wrapper.
- **Files:** create `AI/ai_service/tools/mcp_client.py`, `AI/tests/test-scripts/test_mcp_client.py`; modify `AI/ai_service/config.py` (`backend_mcp_url`).
- **Tests:** inject a fake `loader` returning `StructuredTool`s: allowlist filters `wiki_ask_wiki` out; duplicate names → `RuntimeError`; loader raising `httpx.ConnectError` → `[]` and `event=mcp.unavailable`; a tool whose call raises → `MCP_UNAVAILABLE` dict; the connection headers contain the ctx user id, service token and request id, and no other user id.
- **Verify:** AI suite green.
- **Commit:** `feat(tools): load backend MCP tools via LangChain adapter [TASK-M2-P5-06]`

### TASK-M2-P5-07 — End-to-end MCP integration test

- **Traces:** M2-R5.8
- **Objective:** prove discovery and calls over real HTTP: valid, invalid, unauthenticated, unavailable.
- **Files:** create `integration_tests/test_mcp_e2e.py` (repo already has `AI-Harness/integration_tests/`), marked `@pytest.mark.integration`; a fixture that starts `uvicorn app.main:app` on a free port in a thread with a temp SQLite DB and `MCP_TOKEN=test-token`.
- **Tests:** `load_mcp_tools` lists ≥ 5 tools with prefix `wiki_`; `wiki_whoami` as `editor` → role `editor`; `wiki_get_my_document(doc_id="nope")` → `NOT_FOUND`; no token → error; stop the server → `load_wiki_tools` returns `[]`.
- **Verify:** `pytest -m integration integration_tests/test_mcp_e2e.py` green locally.
- **Commit:** `test(mcp): add end-to-end MCP integration test [TASK-M2-P5-07]`

### TASK-M2-P5-08 — MCP documentation and Inspector walkthrough

- **Traces:** M2-R5.8
- **Objective:** a reader can connect a client and knows every tool's rules.
- **Files:** modify `AI-Harness/backend/README.md` (section "MCP server"), `AI-Harness/README.md` (one line + link).
- **Content:** URL, headers, how to set `MCP_TOKEN`, tool catalogue table (§2.2), resources, error shapes, Inspector steps (§2.5), the known limits (read-only, loopback only, no stdio transport in M2).
- **Verify:** follow the steps once on a clean start and paste the Inspector tool list screenshot path in the PR.
- **Commit:** `docs(mcp): document MCP server and tool catalogue [TASK-M2-P5-08]`

## 5. Phase 5 done when

- Both suites and the integration test green; Inspector walkthrough done.
- A blocked prompt sent through `wiki_ask_wiki` gives the same refusal, audit row and ledger row as through `/api/ask`.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| FastMCP mounting/lifespan details differ by `mcp` version | P5-01 research note; integration test catches it |
| `MCP_TOKEN` shared by all external clients | Loopback only in M2; per-client tokens / OAuth (MCP authorization spec) in M3 |
| Tool descriptions are prompt-injection surface for agents | Descriptions are static strings in our code; tool outputs are data and pass through P6 verification |
| Agent → MCP → AI ask recursion | `ask_wiki` excluded from the agent allowlist |

Open questions: (1) stdio bridge for desktop clients now or M3 (proposed M3); (2) should resources expose the caller's recent sessions (proposed no: sessions are in-memory in the AI service until M3 memory work).
