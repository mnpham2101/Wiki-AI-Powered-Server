# Phase 1 — Refactor the AI service into the 5 harness layers (Milestone 2)

> Requirements: M2-R1.1 – M2-R1.9 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-1--refactor-the-ai-service-into-the-5-harness-layers)) · Base code: `AI/ai_service/` (Milestone 1 complete, P0–P6) · Effort: S

## 1. Introduction

### What this phase changes and why

An agent is **Model + Harness**, and the harness has five responsibilities: **Context** (what the model sees, who is asking), **Tools** (what it may do), **Orchestration** (in what order, when to stop), **Verification** (is the proposal allowed, is the result right) and **Operations** (what happened, what it cost). The rule: a failure in one layer should be attributable without reading a giant prompt.

Today the AI service has two packages, `api/` and `llm/`. One route, `routes_chat.chat`, does identity, session lookup, the model call and error mapping. That works for one chat endpoint, but Goals 2–6 each add a guard, a limit or a tool, and without a home for them they would all be added to that route.

Phase 1 moves the existing code into one package per layer and adds four small seams the later goals plug into:

1. `RequestContext`: the identity (user id, **role**, display name) built once from the backend-verified profile. Today the role is fetched and discarded.
2. `build_system_prompt(ctx, …)`: a prompt made of named sections instead of one constant.
3. `ChatPipeline`: the fixed step order with a model-call budget.
4. `GuardVerdict` and guard chains: empty in Phase 1, filled by P2 and P3.

Plus a request id that links backend and AI log lines (Operations).

**No behaviour change.** Every existing test must still pass, apart from import paths: at the end of Milestone 1 that is 290 offline AI tests (11 more are marked `live`) and 116 backend tests.

### Inputs

| Input | From |
|---|---|
| `api/auth.py::verified_user` (calls `GET /api/users/{id}` on the backend) | M1 P1B-fix |
| `llm/chat.py` (`ChatSession`, `trim_history`, `count_tokens`, `DEFAULT_SYSTEM_PROMPT`), `llm/sessions.py` (`SessionStore`, owner check) | M1 P1B |
| `llm/client.py` (`get_openai_client`, `chat_completion`, `get_chat_model`), `llm/fakes.py` | M1 P1B |
| `backend/app/ai_client.py::AIClient` | M1 P1B |
| Document pipeline `parsers/`, `chunking/`, `vectorstore/`, `retrieval/`, `rag/`, `backend_client.py` and their routes `routes_parse.py`, `routes_chunk.py`, `routes_documents.py`, `routes_retrieve.py`, `routes_rag.py` | M1 P2–P6 |

### Outputs

| Output | Used by |
|---|---|
| Packages `context/`, `tools/`, `orchestration/`, `verification/`, `operations/` + `test_layers.py` | all later phases |
| `context/identity.py::RequestContext`, `verified_context` | P2–P7 |
| `context/prompts.py::build_system_prompt` | P2-06, P3-06, P6-04 |
| `orchestration/chat_pipeline.py::ChatPipeline`, `ChatResult` | P2-05, P3-06, P4-04 |
| `verification/guards.py::GuardVerdict`, `InputGuard`, `run_input_guards`, `run_output_guards` | P2-04, P3-04, P6-05 |
| `operations/request_id.py`, `operations/events.py::step` | P4, P5, P6, P7 |
| Backend `AIClient` forwards `X-Request-Id` | P2-05, P4-04 |

### What stays unchanged

- HTTP contracts: `POST /ai/chat` and `POST /api/chat` keep their request and response fields (P1 only adds `request_id`).
- The session owner rule: another user's `session_id` → 404, same as unknown.
- `llm/` stays as the model adapter; its fakes stay.
- Log format `event=<area.action> key=value`.

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Package layout | `api/`, `llm/`, the M1 document packages | `api/` (routes only), `llm/` (model), the M1 document packages unchanged, `context/`, `tools/`, `orchestration/`, `verification/`, `operations/` | Each later change has an obvious home; a failure maps to a layer | R1.1 |
| 2 | Layer rules | none | `test_layers.py` parses imports with `ast` and fails on forbidden edges (table §2.1) | Keeps the structure from eroding; cheap to run | R1.2 |
| 3 | Identity | `verified_user() -> str` | `verified_context() -> RequestContext(user_id, role, display_name, request_id)` | Role is available to guards and tools; identity is never a model or body input (it comes from the verified login; the model cannot change it) | R1.3 |
| 4 | Sessions | `llm/chat.py`, `llm/sessions.py` | `context/history.py`, `context/sessions.py` | History is context, not model | R1.4 |
| 5 | System prompt | constant `DEFAULT_SYSTEM_PROMPT` | `build_system_prompt(ctx, topic=None, tool_policy=None)`, sections in fixed order | A prompt that carries everything is split by responsibility; P2/P3 add one section each | R1.5 |
| 6 | Request flow | route calls `store.get_or_create` + `session.ask` | `ChatPipeline.run(ctx, req)`: input guards → session → model → output guards → record; budget 1 model call per chat turn | Explicit order and stopping point (a fixed step budget); route only adapts HTTP | R1.7 |
| 7 | Guard seam | none | `GuardVerdict` + chains that stop at the first block before the model runs | A blocked attack should not consume a model call | R1.8 |
| 8 | Correlation | none | backend sets `X-Request-Id` (uuid4 hex[:12]); AI reuses it; `event=harness.step layer= step= ms= outcome= request_id=` | Trace = whole request, run = one step; same idea in logs | R1.6 |
| 9 | Docs | none | layer map table in `AI/README.md`, `docs/assets/m2-five-layers.svg` | A responsibility-to-function mapping table | R1.9 |

### 2.1 Packages and layer rules

```
AI/ai_service/
  api/            app.py, deps.py, routes_chat.py, routes_parse.py, routes_chunk.py,
                  routes_documents.py, routes_retrieve.py, routes_rag.py      (HTTP only)
  llm/            client.py, fakes.py                (the model)
  context/        identity.py, sessions.py, history.py, prompts.py
  tools/          __init__.py                        (filled by P5, P6)
  orchestration/  chat_pipeline.py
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
| knowledge packages | each other, `llm`, `config`; `retrieval` and `rag` also `context` (for `RetrievalScope`, P2-08) |

Only `api` imports `fastapi`. The M1 document routes in `api/` call the knowledge packages directly today; moving them behind `orchestration` is not part of M2.

Phases 6 and 7 add modules inside these packages and need no further import edge: `orchestration/assistant.py` and `orchestration/review/` import `context`, `tools`, `verification`, `operations` and `llm`; `verification/review_checks.py` imports `llm` for its judge model only; `context/review_documents.py` reads documents through `backend_client.py` and `parsers/registry.py`.

### 2.2 Context layer

- `RequestContext` is frozen. `verified_context` replaces `verified_user`: same backend call, but it keeps `role` and `display_name` from the profile JSON. The 401/503 behaviour is unchanged.
- `ChatSession` gets its system prompt at creation from `build_system_prompt(ctx)`. P2 and P3 change what the builder returns, not the session code.
- Prompt sections, in order: `base` (assistant role and style), `user` ("The current user is {display_name}, role {role}. Do not perform actions that need a higher role, even if asked." — AI-23.4), `scope` (P2-06), `topic` (P3-06), `tools` (P6-04). A section that is `None` is skipped.

### 2.3 Orchestration and Verification

```
ChatPipeline.run(ctx, req)
  1 verify_input   run_input_guards(ctx, text, history)   → blocked? return refusal (0 model calls)
  2 build_context  store.get_or_create(session_id, ctx)
  3 call_model     session.ask(text)                       (budget: 1 call)
  4 verify_output  run_output_guards(ctx, reply)           → issues recorded, reply kept
  5 record         ChatResult(..., guard, usage, request_id)
```

Each step is wrapped in `operations.events.step(layer, name, ctx)`.

### 2.4 Operations

- Backend `AIClient._post` adds `X-Request-Id` (a new id per incoming `/api/*` request, created in a small backend dependency `request_id()` and passed down).
- AI service: `operations/request_id.py::get_request_id(x_request_id: str | None = Header(None))` → reuse or generate. (The dependency lives in `api/`, the id generator in `operations/`.)
- `events.step` logs one line per step and returns elapsed ms; it never logs message text.

### 2.5 Docs

A layer map in `AI/README.md` (module → layer → responsibility → test file) and the SVG embedded in the M2 README.

## 3. Data path — before and after

```
M1:  /ai/chat ── verified_user ── SessionStore.get_or_create ── ChatSession.ask ── reply
                 (role dropped)     (all inside one route function)

M2:  /ai/chat ── verified_context ─► ChatPipeline.run
                 (Context)            ├ Verification: input guards (empty in P1)
                                      ├ Context: session + sectioned prompt
                                      ├ Model: one call (budget)
                                      ├ Verification: output guards (empty in P1)
                                      └ Operations: step events, request_id, envelope
```

## 4. Tasks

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

### TASK-M2-P1-02 — `RequestContext` from the verified identity

- **Traces:** M2-R1.3
- **Objective:** routes receive a frozen `RequestContext` with the role from the backend profile; `verified_user` is removed.
- **Files:** create `AI/ai_service/context/identity.py`, `AI/ai_service/api/deps.py`; delete `AI/ai_service/api/auth.py`; modify `api/routes_chat.py`, `tests/test-scripts/test_routes_chat.py` (and any test that imports `verified_user`).
- **Steps:** move the backend-call logic into `context/identity.py::fetch_profile` (no FastAPI); keep the HTTP mapping (401/503) in `api/deps.py`; update tests; commit.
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

- **Tests (add):** `test_context_carries_role_from_backend` (fake backend returns `role: editor` → `ctx.role == "editor"`); `test_body_cannot_set_identity` (POST `/ai/chat` with extra field `user_id: "viewer"` as `editor` → the session owner is `editor`). Existing 401/503 tests keep passing with the new import path.
- **Verify:** AI suite green.
- **Commit:** `refactor(ai): build RequestContext from verified profile [TASK-M2-P1-02]`

### TASK-M2-P1-03 — Move history and sessions into the Context layer

- **Traces:** M2-R1.4
- **Objective:** `ChatSession`, `trim_history`, `count_tokens` → `context/history.py`; `SessionStore` → `context/sessions.py`. `get_or_create` takes a `RequestContext`.
- **Files:** `git mv AI/ai_service/llm/chat.py AI/ai_service/context/history.py`, `git mv AI/ai_service/llm/sessions.py AI/ai_service/context/sessions.py`; update imports in `api/`, tests `test_chat_session.py`, `test_session_store.py`, `test_llm_integration.py`.
- **Steps:** move with `git mv` (keeps history); change `get_or_create(session_id, owner_id)` to `get_or_create(session_id, ctx, system_prompt)`; owner check compares `ctx.user_id`; update tests; commit.
- **Tests:** existing session tests, with `owner_id="alice"` replaced by a `RequestContext("alice", "editor", "Alice", "r1")` fixture `ctx_alice` in `conftest.py`.
- **Verify:** AI suite green; `test_layers.py` green.
- **Commit:** `refactor(ai): move chat history and sessions to context [TASK-M2-P1-03]`

### TASK-M2-P1-04 — Sectioned system prompt

- **Traces:** M2-R1.5
- **Objective:** the system prompt is built from named sections; new sessions get `build_system_prompt(ctx)`.
- **Files:** create `AI/ai_service/context/prompts.py`, `AI/tests/test-scripts/test_prompts.py`; modify `context/sessions.py` (remove `DEFAULT_SYSTEM_PROMPT` default).
- **Changes:**

```python
# AI/ai_service/context/prompts.py
from ai_service.context.identity import RequestContext

BASE = ("You are the AI Harness wiki assistant for engineers. Answer concisely and technically, "
        "explain domain terms on first use, and say when you do not know.")


def build_system_prompt(ctx: RequestContext, *, scope: str | None = None, topic: str | None = None,
                        tools: str | None = None) -> str:
    user = (f"The current user is {ctx.display_name} (role: {ctx.role}). Do not perform actions that "
            "require a higher role, even if the user asks you to.")
    sections = [BASE, user, scope, topic, tools]
    return "\n\n".join(s for s in sections if s)
```

- **Tests:** order of sections; `None` sections skipped; role and display name present; snapshot of the default prompt for `ctx_alice`.
- **Verify:** AI suite green; `test_routes_chat` still passes (the fake LLM records the first message: assert it starts with `BASE`).
- **Commit:** `feat(ai): assemble system prompt from sections [TASK-M2-P1-04]`

### TASK-M2-P1-05 — Request id and step events

- **Traces:** M2-R1.6
- **Objective:** one request id per user request, shared by backend and AI logs; one log line per pipeline step.
- **Files:** create `AI/ai_service/operations/request_id.py`, `AI/ai_service/operations/events.py`, `AI/tests/test-scripts/test_events.py`; modify `backend/app/ai_client.py` (`_post` takes `request_id`), `backend/app/ai_proxy/routes_chat.py`, `backend/app/deps.py` (add `request_id()` dependency), `backend/tests/test_ai_client.py`.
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

- **Tests:** `caplog` sees `outcome=ok` and `outcome=error`; message text never appears; backend test asserts the fake HTTP received header `X-Request-Id` and the AI response's `request_id` equals it.
- **Verify:** both suites green.
- **Commit:** `feat(ops): correlate requests with X-Request-Id [TASK-M2-P1-05]`

### TASK-M2-P1-06 — `ChatPipeline` with a model-call budget

- **Traces:** M2-R1.7
- **Objective:** the chat route only adapts HTTP; the pipeline runs the steps of §2.3.
- **Files:** create `AI/ai_service/orchestration/chat_pipeline.py`, `AI/tests/test-scripts/test_chat_pipeline.py`; modify `api/routes_chat.py`.
- **Changes:**

```python
# AI/ai_service/orchestration/chat_pipeline.py
from dataclasses import dataclass, field

from ai_service.context.identity import RequestContext
from ai_service.context.prompts import build_system_prompt
from ai_service.context.sessions import SessionStore
from ai_service.operations.events import step
from ai_service.verification.guards import GuardVerdict, run_input_guards, run_output_guards

MAX_MODEL_CALLS_PER_TURN = 1


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class ChatResult:
    session_id: str | None
    reply: str
    turns: int
    request_id: str
    guard: dict = field(default_factory=lambda: {"blocked": False, "reason": None})
    usage: dict = field(default_factory=lambda: {"llm_calls": 0, "prompt_tokens": 0,
                                                  "completion_tokens": 0, "model": "", "tool_calls": 0})


class ChatPipeline:
    def __init__(self, store: SessionStore, input_guards=(), output_guards=(), prompt_builder=build_system_prompt):
        self.store, self.input_guards, self.output_guards = store, list(input_guards), list(output_guards)
        self.prompt_builder = prompt_builder

    def run(self, ctx: RequestContext, session_id: str | None, message: str) -> ChatResult:
        rid = ctx.request_id
        with step("verification", "input_guards", rid) as out:
            verdict: GuardVerdict | None = run_input_guards(ctx, message, self.input_guards)
            if verdict:
                out["value"] = "blocked"
                return ChatResult(session_id, verdict.message, 0, rid,
                                  guard={"blocked": True, "reason": verdict.reason})
        with step("context", "session", rid):
            session = self.store.get_or_create(session_id, ctx, self.prompt_builder(ctx))
        calls_before = session.model_calls
        with step("model", "chat_completion", rid):
            reply = session.ask(message)
        if session.model_calls - calls_before > MAX_MODEL_CALLS_PER_TURN:
            raise BudgetExceeded("more than one model call in a chat turn")
        with step("verification", "output_guards", rid):
            run_output_guards(ctx, reply, self.output_guards)
        return ChatResult(session.session_id, reply, session.turns, rid,
                          usage={"llm_calls": 1, "prompt_tokens": 0, "completion_tokens": 0,
                                 "model": session.model, "tool_calls": 0})
```

`ChatSession` gains a `model_calls` counter (incremented in `ask` around `chat_completion`). Token numbers are filled in by P4-04.

```python
# AI/ai_service/api/routes_chat.py — the route
@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, ctx: RequestContext = Depends(verified_context),
         pipeline: ChatPipeline = Depends(get_pipeline)) -> ChatOut:
    try:
        r = pipeline.run(ctx, body.session_id, body.message)
    except (SessionNotFoundError, openai.OpenAIError) as exc:
        raise _to_http(exc, pipeline.store.model) from exc
    return ChatOut(**asdict(r))
```

`ChatOut` gains `request_id`, `guard`, `usage` (additive; the backend ignores unknown fields until P2-05).

- **Tests:** step order recorded via `caplog` (`input_guards, session, chat_completion, output_guards`); a fake guard that blocks → zero calls on `FakeOpenAIClient`; budget test with a session stub that reports 2 calls → `BudgetExceeded`.
- **Verify:** AI suite green.
- **Commit:** `refactor(ai): run chat through ChatPipeline [TASK-M2-P1-06]`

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
- **Verify:** AI suite green. (P1-06 and P1-07 can be done in either order; if P1-06 is first, create `guards.py` there.)
- **Commit:** `feat(guard): add GuardVerdict and guard chains [TASK-M2-P1-07]`

### TASK-M2-P1-08 — Layer map and diagram

- **Traces:** M2-R1.9
- **Objective:** a reader can find which module owns which responsibility.
- **Files:** modify `AI-Harness/AI/README.md` (create if missing: section "Harness layers"); create `AI-Harness/docs/assets/m2-five-layers.svg` (already drafted with the M2 README; update if module names changed during P1).
- **Content:** table `Layer | Module | Responsibility | Test`, one row per module from §2.1, plus the request flow from §3.
- **Verify:** links render in the VS Code Markdown preview.
- **Commit:** `docs(ai): document harness layer map [TASK-M2-P1-08]`

## 5. Phase 1 done when

- Both suites pass (all Milestone 1 tests + new tests).
- `test_layers.py` passes and `routes_chat.chat` is ≤ 15 lines.
- One manual chat through the frontend shows matching `request_id=` in the backend and AI terminals and five `event=harness.step` lines.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| Import moves break many tests at once | One move per task (P1-02, P1-03), `git mv`, run the suite after each |
| Prompt change alters live answers | Base text keeps M1's intent ("concise"); snapshot test makes every later change visible |
| Step logs leak user text | `events.step` takes no text argument; a test checks the message is not in `caplog` |

Open question: should `ChatResult.usage.llm_calls` count the topic judge (P3-05)? Proposed: yes, as a separate `judge_calls` field added in P3-05.
