# Phase 1 — Refactor the AI service into the 5 harness layers (Milestone 2)

> Requirements: M2-R1.1 – M2-R1.10 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-1--refactor-the-ai-service-into-the-5-harness-layers)) · Base code: `AI/ai_service/` (Milestone 1 complete, P0–P6) · Effort: S

## 1. Introduction

### What this phase changes and why

An agent is **Model + Harness**, and the harness has five responsibilities: **Context** (what the model sees, who is asking), **Tools** (what it may do), **Orchestration** (in what order, when to stop), **Verification** (is the proposal allowed, is the result right) and **Operations** (what happened, what it cost). The rule: a failure in one layer should be attributable without reading a giant prompt.

Users ask questions through one path, built in Milestone 1: the web chat calls `POST /api/ask` (`frontend/lvl2/src/context/ChatContext.tsx`), the backend relays to `POST /ai/rag/query`, and the AI service retrieves from the user's documents and the core knowledge base and answers with citations. In the AI service that route (`api/routes_rag.py`) takes `user_id` from the request body and calls `rag/chain.py::answer_question`, so identity, retrieval, prompt and model call are not separated. Goals 2–7 each add a guard, a limit, a tool or an agent to this path, and without a home for them they would all be added to that route.

A second, plain chat path also exists (`/api/chat` → `/ai/chat`, `ChatSession`), but the web app does not call it. M2 removes it (P1-09) so that every guard, limit and ledger row applies to the one path users use.

Phase 1 moves the existing code into one package per layer and adds four small seams the later goals plug into:

1. `RequestContext`: the identity (user id, **role**, display name) built once from the backend-verified profile. Today the role is fetched and discarded.
2. `build_system_prompt(ctx, …)`: the RAG system prompt made of named sections instead of one constant.
3. `AskPipeline`: the fixed step order of a question, with a model-call budget.
4. `GuardVerdict` and guard chains: empty in Phase 1, filled by P2 and P3.

Plus an owner-checked session for the question path and a request id that links backend and AI log lines (Operations).

**No behaviour change on the question path.** The answer, the citations and the "I don't know" reply stay as in Milestone 1. Every existing test must still pass, apart from import paths and the removed chat tests (P1-09). At the end of Milestone 1 there are 290 offline AI tests (11 more are marked `live`) and 116 backend tests.

### Inputs

| Input | From |
|---|---|
| `api/auth.py::verified_user` (calls `GET /api/users/{id}` on the backend) | M1 P1B-fix |
| `api/routes_rag.py` (`RagQueryIn` with body `user_id`), `rag/chain.py::answer_question`, `rag/prompt.py` (`SYSTEM`, `HUMAN`, `RAG_PROMPT`, `NOT_FOUND`, `format_context`) | M1 P5 |
| `retrieval/` (`retrieve`, scope collections), `vectorstore/`, `parsers/`, `chunking/`, `backend_client.py` and their routes | M1 P2–P5 |
| `llm/client.py` (`get_chat_model`, `chat_completion`), `llm/fakes.py` | M1 P1B |
| `llm/chat.py` (`ChatSession`, `ask_once`), `llm/sessions.py` (`SessionStore`), `api/routes_chat.py` | M1 P1B (removed in P1-09) |
| `backend/app/ai_client.py::AIClient` (`rag_query`, `chat`), `backend/app/ai_proxy/routes_ask.py`, `routes_chat.py` | M1 P1B, P6 |
| `frontend/lvl2/src/api/ask.ts`, `api/chat.ts` (unused), `context/ChatContext.tsx` | M1 P6-14 |

### Outputs

| Output | Used by |
|---|---|
| Packages `context/`, `tools/`, `orchestration/`, `verification/`, `operations/` + `test_layers.py` | all later phases |
| `context/identity.py::RequestContext`, `verified_context` | P2–P7 |
| `context/sessions.py::AskSessionStore`, `context/history.py::AskTurn` (owner-checked ask sessions) | P3-04 (follow-up topic), P6 (session id for the author thread), P7-18 (previous route) |
| `context/prompts.py::build_system_prompt` | P2-06, P3-06, P6-04 |
| `orchestration/ask_pipeline.py::AskPipeline`, `AskResult` | P2-05, P3-06, P3-09, P4-04, P6-01 (`KnowledgeQAAgent`) |
| `verification/guards.py::GuardVerdict`, `InputGuard`, `run_input_guards`, `run_output_guards` | P2-04, P2-08, P3-04, P6-05 |
| `operations/request_id.py`, `operations/events.py::step` | P4, P5, P6, P7 |
| Backend `AIClient` forwards `X-Request-Id`; `/api/ask` passes `session_id` | P2-05, P4-04, P6-06 |
| Plain chat path removed | every later phase (one path to protect) |

### What stays unchanged

- HTTP contract of `POST /api/ask` and `POST /ai/rag/query`: `question`, `strategy`, `k` in; `answer`, `sources` out. P1 adds optional `session_id` in and `session_id`, `request_id`, `guard`, `usage` out (additive).
- The RAG rules: answer only from the context, cite `[D<n>]`/`[K<n>]`, reply `NOT_FOUND` when the context has no answer.
- The RAG model call gets no conversation history; the session records turns for guards and routing, not for the answer.
- `llm/` stays as the model adapter; its fakes stay.
- Log format `event=<area.action> key=value`.

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Package layout | `api/`, `llm/`, the M1 document packages | `api/` (routes only), `llm/` (model), the M1 document packages unchanged, `context/`, `tools/`, `orchestration/`, `verification/`, `operations/` | Each later change has an obvious home; a failure maps to a layer | R1.1 |
| 2 | Layer rules | none | `test_layers.py` parses imports with `ast` and fails on forbidden edges (table §2.1) | Keeps the structure from eroding; cheap to run | R1.2 |
| 3 | Identity | `verified_user() -> str` on chat; body `user_id` on `/ai/rag/query` | `verified_context() -> RequestContext(user_id, role, display_name, request_id)` on `/ai/rag/query`; body `user_id` ignored until P2-08 removes it | Role is available to guards and tools; identity is never a model or body input | R1.3 |
| 4 | Sessions | none on the question path | `context/sessions.py::AskSessionStore` storing `AskTurn` records per owner; `session_id` on `/ai/rag/query` and `/api/ask` | Follow-up questions, routing and the author thread have a session; another user's id → 404 | R1.4 |
| 5 | System prompt | constant `rag/prompt.py::SYSTEM` | `build_system_prompt(ctx, …)`: base = the M1 RAG rules, then user, scope, topic, tools sections in fixed order | P2/P3 add one section each; the RAG rules are unchanged | R1.5 |
| 6 | Request flow | route calls `answer_question` | `AskPipeline.run(ctx, req)`: input guards → session → retrieve → evidence → RAG model → output guards → record; budget 1 model call per turn | Explicit order and stopping point; route only adapts HTTP | R1.7 |
| 7 | Guard seam | none | `GuardVerdict` + chains that stop at the first block before the model runs | A blocked attack should not consume a model call | R1.8 |
| 8 | Correlation | none | backend sets `X-Request-Id` (uuid4 hex[:12]); AI reuses it; `event=harness.step layer= step= ms= outcome= request_id=` | Trace = whole request, run = one step; same idea in logs | R1.6 |
| 9 | Docs | none | layer map table in `AI/README.md`, `docs/assets/m2-five-layers.svg` | A responsibility-to-function mapping table | R1.9 |
| 10 | Plain chat path | `/api/chat` → `/ai/chat`, `ChatSession`, `api/chat.ts`; not used by the web app | removed | One path for guards, limits, ledger and agents; no dead code to keep in step | R1.10 |

### 2.1 Packages and layer rules

```
AI/ai_service/
  api/            app.py, deps.py, routes_parse.py, routes_chunk.py,
                  routes_documents.py, routes_retrieve.py, routes_rag.py      (HTTP only)
  llm/            client.py, fakes.py                (the model)
  context/        identity.py, sessions.py, history.py, prompts.py
  tools/          __init__.py                        (filled by P5, P6)
  orchestration/  ask_pipeline.py                    (profiles, factory, agents added by P6, P7)
  verification/   guards.py
  operations/     request_id.py, events.py
  parsers/ chunking/ vectorstore/ retrieval/ rag/ backend_client.py
                  M1 document pipeline: knowledge packages, not layers; not moved in M2
```

Allowed imports (anything else fails `test_layers.py`). `knowledge` stands for the six M1 document packages; `config` and `logging_setup` may be imported by every package:

| Package | May import |
|---|---|
| `api` | `orchestration`, `context`, `operations`, `llm`, knowledge, `config` |
| `orchestration` | `context`, `tools`, `verification`, `operations`, `llm`, knowledge, `config` |
| `verification` | `context`, `operations`, `llm` (judge models only), `config` |
| `tools` | `context`, `operations`, `config` |
| `context` | `operations`, `llm` (token counting, client), `parsers`, `vectorstore` (collection names), `backend_client`, `config` |
| `operations` | `config` |
| `llm` | `config` |
| knowledge packages | each other, `llm`, `config`; `retrieval` and `rag` also `context` (for `RetrievalScope`, P2-08, and the prompt builder) |

Only `api` imports `fastapi`. The M1 document routes in `api/` (parse, chunk, documents, retrieve) call the knowledge packages directly today; moving them behind `orchestration` is not part of M2. `routes_rag.py` moves behind `AskPipeline` in P1-06.

Phases 6 and 7 add modules inside these packages and need no further import edge: `orchestration/profiles.py`, `orchestration/factory.py`, `orchestration/agents/`, `orchestration/review/` and `orchestration/router/` import `context`, `tools`, `verification`, `operations` and `llm`; `verification/review_checks.py` imports `llm` for its judge model only; `context/review_documents.py` reads documents through `backend_client.py` and `parsers/registry.py`.

### 2.2 Context layer

- `RequestContext` is frozen. `verified_context` replaces `verified_user`: same backend call, but it keeps `role` and `display_name` from the profile JSON. The 401/503 behaviour is unchanged.
- **Ask sessions.** `AskSessionStore` keeps, per session, its owner and a list of `AskTurn(question_chars, answer_chars, topic, route, request_id, at)`; the question text is kept only in memory for the short follow-up rules of P3-04 and P7-16. `get_or_create(session_id, ctx)` creates a session for `None`, returns it for its owner and raises `SessionNotFoundError` for an unknown id or another user's id (same error, so existence is not revealed). The store is in memory, like the Milestone 1 chat store, and keeps the last 50 sessions per user.
- **Prompt sections**, in order: `base` (the Milestone 1 RAG rules from `rag/prompt.py::SYSTEM`), `user` ("The current user is {display_name}, role {role}. Do not perform actions that need a higher role, even if asked." — AI-23.4), `scope` (P2-06), `topic` (P3-06), `tools` (P6-04). A section that is `None` is skipped. `rag/prompt.py` builds its `ChatPromptTemplate` from the assembled system text and keeps `HUMAN` and `format_context` unchanged.

### 2.3 Orchestration and Verification

```
AskPipeline.run(ctx, req)
  1 verify_input   run_input_guards(ctx, question)          → blocked? return refusal (0 model calls)
  2 session        store.get_or_create(session_id, ctx)
  3 retrieve       retrieve(scope, question, strategy, k)   (scope from ctx; P2-08 makes it a RetrievalScope)
  4 evidence       format_context(chunks); none → NOT_FOUND reply (0 model calls; P3-09 adds the score limit)
  5 call_model     rag_chain(system_prompt).invoke(...)     (budget: 1 call)
  6 verify_output  run_output_guards(ctx, answer, sources)  → issues recorded, answer kept (P2-08 scope check)
  7 record         session.add(AskTurn(...)); AskResult(..., guard, usage, request_id)
```

Each step is wrapped in `operations.events.step(layer, name, ctx)`.

### 2.4 Operations

- Backend `AIClient._post` adds `X-Request-Id` (a new id per incoming `/api/*` request, created in a small backend dependency `request_id()` and passed down).
- AI service: `api/deps.py::request_id(x_request_id: str | None = Header(None))` → reuse or generate (`operations/request_id.py::new_request_id`).
- `events.step` logs one line per step and returns elapsed ms; it never logs question or answer text.

### 2.5 Docs

A layer map in `AI/README.md` (module → layer → responsibility → test file) and the SVG embedded in the M2 README.

## 3. Data path — before and after

```
M1:  /api/ask ─► /ai/rag/query ── body user_id ── answer_question (retrieve, prompt, model) ── answer, sources
     /api/chat ─► /ai/chat ── ChatSession (unused by the web app)

M2:  /api/ask ─► /ai/rag/query ── verified_context ─► AskPipeline.run
                                  (Context)            ├ Verification: input guards (empty in P1)
                                                       ├ Context: ask session (owner-checked)
                                                       ├ Knowledge: retrieve, evidence
                                                       ├ Model: one RAG call (budget), sectioned prompt
                                                       ├ Verification: output guards (empty in P1)
                                                       └ Operations: step events, request_id, envelope
     /api/chat, /ai/chat: removed
```

## 4. Tasks

Order: P1-01 → P1-09 → P1-02 → P1-03 → P1-04 → P1-05 → P1-07 → P1-06 → P1-08. The chat path is removed right after the scaffold, so no later task refactors code that is about to be deleted.

### TASK-M2-P1-01 — Scaffold the layer packages and the layer-rule test

- **Traces:** M2-R1.1, M2-R1.2
- **Objective:** the five layer packages exist and a test enforces the import table in §2.1.
- **Files:** create `AI/ai_service/{context,tools,orchestration,verification,operations}/__init__.py`, `AI/tests/test-scripts/test_layers.py`.
- **Steps:** write the test → it passes on empty packages → add one forbidden import locally to see it fail → remove it → commit.
- **Changes:**

```python
# AI/tests/test-scripts/test_layers.py
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "ai_service"
KNOWLEDGE = {"parsers", "chunking", "vectorstore", "retrieval", "rag", "backend_client"}
BASE = {"config", "logging_setup"}                # shared by every package
ALLOWED = {
    "api": {"orchestration", "context", "operations", "llm", "config"} | KNOWLEDGE,
    "orchestration": {"context", "tools", "verification", "operations", "llm", "config"} | KNOWLEDGE,
    "verification": {"context", "operations", "llm", "config"},
    "tools": {"context", "operations", "config"},
    "context": {"operations", "llm", "parsers", "vectorstore", "backend_client", "config"},
    "operations": {"config"},
    "llm": {"config"},
    **{k: (KNOWLEDGE | {"llm", "config"}) for k in KNOWLEDGE},
}
ALLOWED["retrieval"] |= {"context"}
ALLOWED["rag"] |= {"context"}


def _files(name: str):
    single = PKG / f"{name}.py"                   # backend_client is a module, not a package
    return [single] if single.exists() else list((PKG / name).rglob("*.py"))


def _internal_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = [node.module] if isinstance(node, ast.ImportFrom) and node.module else \
                [a.name for a in node.names] if isinstance(node, ast.Import) else []
        for n in names:
            parts = n.split(".")
            if parts[0] == "ai_service" and len(parts) > 1:
                found.add(parts[1])
    return found


def test_layers_import_only_what_they_may():
    bad = []
    for layer, allowed in ALLOWED.items():
        for f in _files(layer):
            for target in _internal_imports(f) - allowed - BASE - {layer}:
                bad.append(f"{f.relative_to(PKG)} imports {target}")
    assert not bad, "\n".join(bad)


def test_only_api_imports_fastapi():
    for f in PKG.rglob("*.py"):
        if f.relative_to(PKG).parts[0] != "api":
            assert "fastapi" not in f.read_text(encoding="utf-8"), f
```

- **Verify:** `pytest -q` → all existing tests + 2 passed (290 + 2 offline at the end of Milestone 1); the new test passes on the M1 code as it is. (Note: `api/auth.py` imports fastapi and stays in `api/` until P1-02.)
- **Commit:** `refactor(ai): add 5 harness layer packages and rules [TASK-M2-P1-01]`

### TASK-M2-P1-09 — Retire the plain chat path

- **Traces:** M2-R1.10
- **Objective:** remove the chat path the web app does not use, so every later guard, limit and agent protects `/api/ask` only.
- **Files:** delete `AI/ai_service/api/routes_chat.py`, `AI/ai_service/llm/chat.py`, `AI/ai_service/llm/sessions.py`, `AI/tests/test-scripts/test_routes_chat.py`, `test_chat_session.py`, `test_session_store.py`, `backend/app/ai_proxy/routes_chat.py`, `backend/tests/test_ai_proxy_chat.py`, `frontend/lvl2/src/api/chat.ts`; modify `AI/ai_service/api/app.py` (drop the router), `AI/tests/test-scripts/test_llm_live.py` (drop the `ChatSession` and `/ai/chat` live tests; keep the embeddings check), `backend/app/main.py`, `backend/app/ai_client.py` (drop `chat()`), `backend/tests/test_ai_client.py`.
- **Steps:** search for every import of the files above (`grep -rn "routes_chat\|llm.chat\|llm.sessions\|postChat\|ai.chat("`) → delete or adjust → run the three suites and the frontend build → open the web app and ask one question → commit.
- **Tests:** `POST /ai/chat` and `POST /api/chat` → 404 (one test each); no module imports the removed files (the suites import cleanly); `test_llm_integration.py` (the `chat_completion` client test) stays.
- **Verify:** AI and backend suites green (the count drops by the removed chat tests; note the new totals in the PR); `npm run build` and `npm run lint` clean; manual: the web chat answers a question with citations as before.
- **Commit:** `refactor(chat): remove unused plain chat path [TASK-M2-P1-09]`

### TASK-M2-P1-02 — `RequestContext` from the verified identity

- **Traces:** M2-R1.3
- **Objective:** `/ai/rag/query` receives a frozen `RequestContext` with the role from the backend profile; `verified_user` is removed.
- **Files:** create `AI/ai_service/context/identity.py`, `AI/ai_service/api/deps.py` (or extend it); delete `AI/ai_service/api/auth.py`; modify `api/routes_rag.py`, `AI/tests/test-scripts/test_routes_rag.py` (and any test that imports `verified_user`); modify `backend/app/ai_client.py::rag_query` (send `X-User-Id`; keep the body `user_id` until P2-08).
- **Steps:** move the backend-call logic into `context/identity.py::fetch_profile` (no FastAPI); keep the HTTP mapping (401/503) in `api/deps.py`; add `ctx = Depends(verified_context)` to `rag_query` and use `ctx.user_id` for the scope; the body `user_id` is accepted but ignored (logged as `event=rag.body_user_ignored` when it differs) until P2-08 removes it; update tests; commit.
- **Changes:**

```python
# AI/ai_service/context/identity.py
import logging
from dataclasses import dataclass

import requests

from ai_service.config import get_settings

log = logging.getLogger("ai.auth")
ANONYMOUS = {"", "anonymous"}


@dataclass(frozen=True)
class RequestContext:
    user_id: str
    role: str
    display_name: str
    request_id: str


class IdentityError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def fetch_profile(user_id: str | None, http=requests) -> dict:
    """The backend is the only source of identity. No header, no anonymous, no fallback."""
    if user_id is None or user_id.strip().lower() in ANONYMOUS:
        log.warning("event=auth.rejected reason=missing_user")
        raise IdentityError(401, "missing or anonymous X-User-Id")
    url = f"{get_settings().backend_url.rstrip('/')}/api/users/{user_id}"
    try:
        r = http.request("GET", url, headers={"X-User-Id": user_id}, timeout=5)
    except requests.RequestException as exc:
        log.error("event=auth.backend_unreachable user=%s error=%s", user_id, type(exc).__name__)
        raise IdentityError(503, "cannot verify user: backend unreachable") from exc
    if r.status_code == 200:
        return r.json()
    if r.status_code in (401, 403, 404):
        log.warning("event=auth.rejected reason=unknown_user user=%s", user_id)
        raise IdentityError(401, "unknown user")
    raise IdentityError(503, "cannot verify user: backend error")


def context_from_profile(profile: dict, request_id: str) -> RequestContext:
    return RequestContext(profile["user_id"], profile["role"], profile["display_name"], request_id)
```

```python
# AI/ai_service/api/deps.py
from fastapi import Depends, Header, HTTPException

from ai_service.context.identity import IdentityError, context_from_profile, fetch_profile
from ai_service.operations.request_id import new_request_id


def get_backend_http():
    import requests
    return requests


def request_id(x_request_id: str | None = Header(default=None)) -> str:
    return x_request_id or new_request_id()


def verified_context(x_user_id: str | None = Header(default=None), http=Depends(get_backend_http),
                     rid: str = Depends(request_id)):
    try:
        return context_from_profile(fetch_profile(x_user_id, http), rid)
    except IdentityError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
```

- **Tests (add):** `test_context_carries_role_from_backend` (fake backend returns `role: editor` → `ctx.role == "editor"`); `test_body_cannot_set_identity` (POST `/ai/rag/query` as `editor` with body `user_id: "viewer"` → retrieval scope is `user_editor` + `core_kb`); no `X-User-Id` → 401; existing RAG tests pass with the header added.
- **Verify:** AI and backend suites green.
- **Commit:** `refactor(ai): build RequestContext from verified profile [TASK-M2-P1-02]`

### TASK-M2-P1-03 — Owner-checked ask sessions in the Context layer

- **Traces:** M2-R1.4
- **Objective:** `AskSessionStore` and `AskTurn` (§2.2); `/ai/rag/query` and `/api/ask` accept an optional `session_id` and return one.
- **Files:** create `AI/ai_service/context/sessions.py`, `AI/ai_service/context/history.py`, `AI/tests/test-scripts/test_ask_sessions.py`; modify `AI/ai_service/api/routes_rag.py` (`session_id` in and out; 404 on `SessionNotFoundError`), `backend/app/ai_proxy/routes_ask.py` (`AskIn.session_id`), `backend/app/ai_client.py::rag_query`, `backend/tests/test_ai_proxy_ask.py` (or the existing ask test file), `frontend/lvl2/src/api/ask.ts` and `context/ChatContext.tsx` (keep the returned `session_id` for the conversation).
- **Tests:** no `session_id` → a new id returned; the same owner reuses it and the turn count grows; another user's id → 404, same as an unknown id; the store keeps the last 50 sessions per user; the RAG model receives no history (the fake model records one system and one human message); existing `/api/ask` tests pass without `session_id`.
- **Verify:** AI and backend suites green; `test_layers.py` green; `npm run build` clean.
- **Commit:** `feat(context): add owner-checked sessions to the question path [TASK-M2-P1-03]`

### TASK-M2-P1-04 — Sectioned system prompt

- **Traces:** M2-R1.5
- **Objective:** the RAG system prompt is built from named sections, with the Milestone 1 rules as the base.
- **Files:** create `AI/ai_service/context/prompts.py`, `AI/tests/test-scripts/test_prompts.py`; modify `AI/ai_service/rag/prompt.py` (`build_rag_prompt(system_text)` returns the `ChatPromptTemplate`; `SYSTEM` becomes `context.prompts.RAG_RULES`), `AI/ai_service/rag/chain.py` (`build_rag_chain(llm, system_text)`).
- **Changes:**

```python
# AI/ai_service/context/prompts.py
from ai_service.context.identity import RequestContext

NOT_FOUND = "I don't know based on the provided documents."
RAG_RULES = (                                            # moved unchanged from rag/prompt.py::SYSTEM
    "You answer questions for the AI Harness using ONLY the context in the user's message.\n"
    "Rules:\n"
    "1. Use only facts that appear in the context. Do not use outside knowledge.\n"
    "2. After each fact, cite the tag of the context block it came from, e.g. [D1] or [K1].\n"
    f"3. If the context does not contain the answer, reply exactly: {NOT_FOUND}\n"
    "Format: a short answer (1-3 sentences), then a line 'Sources:' listing the tags you used."
)


def build_system_prompt(ctx: RequestContext, *, base: str = RAG_RULES, scope: str | None = None,
                        topic: str | None = None, tools: str | None = None) -> str:
    user = (f"The current user is {ctx.display_name} (role: {ctx.role}). Do not perform actions that "
            "require a higher role, even if the user asks you to.")
    return "\n\n".join(s for s in (base, user, scope, topic, tools) if s)
```

- **Tests:** order of sections; `None` sections skipped; role and display name present; the base equals the Milestone 1 rules word for word; snapshot of the default prompt for `ctx_alice`; `test_rag_prompt.py` and `test_rag_chain.py` still pass (the fake model's first message starts with the RAG rules).
- **Verify:** AI suite green.
- **Commit:** `feat(ai): assemble the RAG system prompt from sections [TASK-M2-P1-04]`

### TASK-M2-P1-05 — Request id and step events

- **Traces:** M2-R1.6
- **Objective:** one request id per user request, shared by backend and AI logs; one log line per pipeline step.
- **Files:** create `AI/ai_service/operations/request_id.py`, `AI/ai_service/operations/events.py`, `AI/tests/test-scripts/test_events.py`; modify `backend/app/ai_client.py` (`_post` takes `request_id`), `backend/app/ai_proxy/routes_ask.py`, `backend/app/deps.py` (add `request_id()` dependency), `backend/tests/test_ai_client.py`.
- **Changes:**

```python
# AI/ai_service/operations/request_id.py
import uuid


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]
```

```python
# AI/ai_service/operations/events.py
import logging
import time
from contextlib import contextmanager

log = logging.getLogger("ai.harness")


@contextmanager
def step(layer: str, name: str, request_id: str):
    started = time.perf_counter()
    outcome = {"value": "ok"}
    try:
        yield outcome
    except Exception:
        outcome["value"] = "error"
        raise
    finally:
        log.info("event=harness.step layer=%s step=%s ms=%d outcome=%s request_id=%s", layer, name,
                 (time.perf_counter() - started) * 1000, outcome["value"], request_id)
```

```python
# backend/app/deps.py — append
import uuid
from fastapi import Header

def request_id(x_request_id: str | None = Header(default=None)) -> str:
    return x_request_id or uuid.uuid4().hex[:12]
```

- **Tests:** `caplog` sees `outcome=ok` and `outcome=error`; question text never appears; backend test asserts the fake HTTP received header `X-Request-Id` and the `/api/ask` response's `request_id` equals it.
- **Verify:** both suites green.
- **Commit:** `feat(ops): correlate requests with X-Request-Id [TASK-M2-P1-05]`

### TASK-M2-P1-06 — `AskPipeline` with a model-call budget

- **Traces:** M2-R1.7
- **Objective:** `/ai/rag/query` only adapts HTTP; the pipeline runs the steps of §2.3.
- **Files:** create `AI/ai_service/orchestration/ask_pipeline.py`, `AI/tests/test-scripts/test_ask_pipeline.py`; modify `api/routes_rag.py`, `rag/chain.py` (`answer_question` becomes a thin wrapper used by tests, or is replaced by the pipeline's steps).
- **Changes:**

```python
# AI/ai_service/orchestration/ask_pipeline.py
from dataclasses import dataclass, field

from ai_service.context.identity import RequestContext
from ai_service.context.prompts import NOT_FOUND, build_system_prompt
from ai_service.context.sessions import AskSessionStore
from ai_service.context.history import AskTurn
from ai_service.operations.events import step
from ai_service.rag.chain import build_rag_chain
from ai_service.rag.prompt import format_context
from ai_service.retrieval import retrieve
from ai_service.verification.guards import GuardVerdict, run_input_guards, run_output_guards

MAX_MODEL_CALLS_PER_TURN = 1


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class AskRequest:
    question: str
    strategy: str = "dense"
    k: int = 4
    session_id: str | None = None


@dataclass
class AskResult:
    session_id: str
    answer: str
    sources: list[dict]
    request_id: str
    guard: dict = field(default_factory=lambda: {"blocked": False, "reason": None})
    usage: dict = field(default_factory=lambda: {"llm_calls": 0, "prompt_tokens": 0,
                                                  "completion_tokens": 0, "model": "", "tool_calls": 0})


class AskPipeline:
    """knowledge_qa: answer from the caller's documents and the core knowledge base, with citations."""

    def __init__(self, store: AskSessionStore, llm, retrieval_deps: dict, input_guards=(), output_guards=(),
                 prompt_builder=build_system_prompt):
        self.store, self.llm, self.retrieval_deps = store, llm, retrieval_deps
        self.input_guards, self.output_guards = list(input_guards), list(output_guards)
        self.prompt_builder = prompt_builder

    def run(self, ctx: RequestContext, req: AskRequest) -> AskResult:
        rid = ctx.request_id
        with step("context", "session", rid):
            session = self.store.get_or_create(req.session_id, ctx)
        with step("verification", "input_guards", rid) as out:
            verdict: GuardVerdict | None = run_input_guards(ctx, req.question, self.input_guards)
            if verdict:
                out["value"] = "blocked"
                session.add(AskTurn.blocked(req, verdict, rid))
                return AskResult(session.session_id, verdict.message, [], rid,
                                 guard={"blocked": True, "reason": verdict.reason})
        with step("knowledge", "retrieve", rid):
            chunks = retrieve(ctx.user_id, req.question, req.strategy, req.k, **self.retrieval_deps)
        if not chunks:
            session.add(AskTurn.answered(req, NOT_FOUND, 0, rid))
            return AskResult(session.session_id, NOT_FOUND, [], rid)
        context, sources = format_context(chunks)
        calls = 0
        with step("model", "rag_answer", rid):
            answer = build_rag_chain(self.llm, self.prompt_builder(ctx)).invoke(
                {"context": context, "question": req.question})
            calls += 1
        if calls > MAX_MODEL_CALLS_PER_TURN:
            raise BudgetExceeded("more than one model call in an ask turn")
        with step("verification", "output_guards", rid):
            run_output_guards(ctx, answer, self.output_guards)
        session.add(AskTurn.answered(req, answer, len(sources), rid))
        return AskResult(session.session_id, answer, sources, rid,
                         usage={"llm_calls": calls, "prompt_tokens": 0, "completion_tokens": 0,
                                "model": getattr(self.llm, "model_name", ""), "tool_calls": 0})
```

The session comes first so that a blocked turn is recorded too (P3-04 reads the previous turn's topic). Token numbers are filled in by P4-04; P2-08 replaces `ctx.user_id` in `retrieve` with a `RetrievalScope`; P3-09 adds the evidence score limit.

```python
# AI/ai_service/api/routes_rag.py — the route
@router.post("/rag/query", response_model=RagQueryOut)
def rag_query(body: RagQueryIn, ctx: RequestContext = Depends(verified_context),
              pipeline: AskPipeline = Depends(get_ask_pipeline)) -> RagQueryOut:
    try:
        r = pipeline.run(ctx, AskRequest(body.question, body.strategy, body.k, body.session_id))
    except SessionNotFoundError as exc:
        raise HTTPException(404, "session not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:                                   # provider/network failures → 502, as in M1
        log.error("event=rag.failed user=%s error=%s", ctx.user_id, type(exc).__name__)
        raise HTTPException(502, "LLM call failed") from exc
    return RagQueryOut(**asdict(r))
```

`RagQueryOut` gains `session_id`, `request_id`, `guard`, `usage` (additive; the backend passes them through and ignores unknown fields until P2-05).

- **Tests:** step order recorded via `caplog` (`session, input_guards, retrieve, rag_answer, output_guards`); a fake guard that blocks → zero model calls and the turn recorded as blocked; no chunks → `NOT_FOUND`, zero model calls; budget test with a model stub that is invoked twice → `BudgetExceeded`; the M1 RAG tests (`test_routes_rag.py`, `test_rag_chain.py`) pass with the same answers and sources.
- **Verify:** AI suite green.
- **Commit:** `refactor(ai): run the question path through AskPipeline [TASK-M2-P1-06]`

### TASK-M2-P1-07 — Guard contract and chains

- **Traces:** M2-R1.8
- **Objective:** `GuardVerdict`, `InputGuard`/`OutputGuard` protocols and chain runners exist (no guards registered yet).
- **Files:** create `AI/ai_service/verification/guards.py`, `AI/tests/test-scripts/test_guards.py`.
- **Changes:**

```python
# AI/ai_service/verification/guards.py
import logging
from dataclasses import dataclass
from typing import Protocol

from ai_service.context.identity import RequestContext

log = logging.getLogger("ai.guard")


@dataclass(frozen=True)
class GuardVerdict:
    guard: str
    allowed: bool
    reason: str | None = None
    message: str | None = None
    rules: tuple[str, ...] = ()


class InputGuard(Protocol):
    name: str
    def check(self, ctx: RequestContext, text: str) -> GuardVerdict: ...


class OutputGuard(Protocol):
    name: str
    def check(self, ctx: RequestContext, reply: str) -> list[str]: ...


def run_input_guards(ctx, text, guards) -> GuardVerdict | None:
    """First block wins. Returns None when every guard allows."""
    for g in guards:
        v = g.check(ctx, text)
        if not v.allowed:
            log.warning("event=guard.blocked guard=%s reason=%s rules=%s user=%s request_id=%s",
                        v.guard, v.reason, ",".join(v.rules), ctx.user_id, ctx.request_id)
            return v
    return None


def run_output_guards(ctx, reply, guards) -> list[str]:
    """Output guards report issues; they never rewrite the reply."""
    issues = [i for g in guards for i in g.check(ctx, reply)]
    if issues:
        log.warning("event=guard.output_issues issues=%s request_id=%s", ",".join(issues), ctx.request_id)
    return issues
```

- **Tests:** first blocking guard stops the chain (second guard never called); allowed chain returns `None`; output issues logged, reply untouched.
- **Verify:** AI suite green. (P1-07 comes before P1-06 in the order above; if done the other way, create `guards.py` in P1-06.)
- **Commit:** `feat(guard): add GuardVerdict and guard chains [TASK-M2-P1-07]`

### TASK-M2-P1-08 — Layer map and diagram

- **Traces:** M2-R1.9
- **Objective:** a reader can find which module owns which responsibility.
- **Files:** modify `AI-Harness/AI/README.md` (create if missing: section "Harness layers"); create `AI-Harness/docs/assets/m2-five-layers.svg` (already drafted with the M2 README; update if module names changed during P1).
- **Content:** table `Layer | Module | Responsibility | Test`, one row per module from §2.1, plus the request flow from §3.
- **Verify:** links render in the VS Code Markdown preview.
- **Commit:** `docs(ai): document harness layer map [TASK-M2-P1-08]`

## 5. Phase 1 done when

- All suites pass (all Milestone 1 tests except the removed chat tests, plus the new tests).
- `test_layers.py` passes and `routes_rag.rag_query` is ≤ 15 lines.
- `/api/chat` and `/ai/chat` return 404.
- One question through the web app returns the same cited answer as before and shows matching `request_id=` in the backend and AI terminals, with one `event=harness.step` line per step.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| Import moves break many tests at once | One move per task, `git mv` where a file moves, run the suite after each |
| Prompt change alters live answers | The base section is the M1 RAG rules word for word; a snapshot test makes every later change visible |
| Removing the chat path breaks a hidden caller | P1-09 searches all three sub-projects first; the web app uses `/api/ask` only (`ChatContext.tsx`) |
| Step logs leak user text | `events.step` takes no text argument; a test checks the question is not in `caplog` |
| The in-memory ask store grows without bound | Last 50 sessions per user; a persistent store is M3 |

Open question: should `AskResult.usage.llm_calls` count the topic judge (P3-05)? Proposed: yes, as a separate `judge_calls` field added in P3-05.
