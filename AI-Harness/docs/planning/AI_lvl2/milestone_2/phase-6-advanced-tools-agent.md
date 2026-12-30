# Phase 6 — Advanced tools: a role-aware tool-calling assistant (Milestone 2)

> Requirements: M2-R6.1 – M2-R6.14 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-6--advanced-tools-a-role-aware-tool-calling-assistant)) · Level-2: CORE-06, CORE-07, CORE-08, CORE-10, AI-09 (short-term memory), AI-10, AI-12, AI-22, AI-23.1, AI-23.4, AI-23.6 · Depends on: P1, P2-02, P4-02, P4-04, P4-07, P5-06 · Effort: L

## 1. Introduction

### What this phase changes and why

M1 chat is a single model call: the model answers from its prompt and retrieved evidence. It cannot look anything up on demand, it does arithmetic in its head, and it cannot hand the user a file. An *agent* is the model plus a harness that decides which tools exist, what they may receive, when the loop stops and how the answer is checked.

Phase 6 adds an **assistant mode** next to plain chat. It is one agent, created with LangChain v1 `create_agent`, whose harness parts all live in the layers built in Phase 1:

| Layer | Phase 6 part |
|---|---|
| Context | `HarnessCtx` passed as runtime context (identity, never in a tool schema); thread key `{user_id}:{session_id}` |
| Tools | `tools/registry.py` with `ToolSpec` (role order or exact role list); local tools `glossary_lookup`, `can_bus_load`, `draft_artifact`; MCP tools from Phase 5 |
| Orchestration | `orchestration/assistant.py`: `create_agent` + model-call limit 5, tool-call limit 6, bounded tool retry; collects drafts from accepted tool calls |
| Verification | `verification/tool_guard.py` (allowlist, identity arguments, per-tool string limits, draft rules), `verification/drafts.py` (draft validation), `verification/output_numbers.py` (answer numbers vs calculator) |
| Operations | tool trace, usage per call (P4 meter), audit of rejected tool calls |

Two additions make the assistant useful for writing, not only for answering:

- **Drafts.** Editors and knowledge curators can ask for a Markdown document or a diagram (Mermaid or PlantUML). The `draft_artifact` tool only validates and returns a draft; it writes nothing.
- **Saving is a user action.** The reply shows each draft as a preview card. **Save to my workspace** uploads it through the existing `POST /api/files` path, so the file lands in the caller's workspace, follows the version rules and is not embedded until the user approves. An SVG is exported in the browser from a rendered Mermaid draft; the model never writes SVG markup.

The phase stays small on purpose: no tool has side effects, there is one agent, and the checkpointer is in memory. Because the agent's entry point `Assistant.run` has no HTTP dependency, a later entry point can call it unchanged.

Phase 6 also closes an output-handling gap that exists today: chat replies are rendered without HTML sanitising. Drafts make that gap larger, so sanitising comes first (P6-12).

### Inputs

| Input | From |
|---|---|
| `RequestContext`, `verified_context`, `ChatPipeline` input/output guards, `build_system_prompt` | P1-02, P1-04, P1-06, P1-07 |
| Isolation and topic guards as `InputGuard`s | P2-05, P3-05 |
| `admit(kind="assistant")`, `assistant_enabled` per role, usage ledger | P4-02, P4-04 |
| `UsageMeter`, `run_config(ctx, name)` (usage callback, tracing metadata) | P4-04, P4-07 |
| `load_wiki_tools(ctx)` | P5-06 |
| `get_chat_model(settings)`, `FakeChatModel` | M1, `llm/fakes.py` |
| Upload service (`backend/app/files/service.py::upload`), Materials list, `RichRenderer` | M1 |

### Outputs

| Output | Used by |
|---|---|
| `POST /ai/assistant`, `POST /api/assistant` | frontend, demo |
| `orchestration/assistant.py::Assistant.run(ctx, session_id, message)` | `/ai/assistant`; the P7 prompt router (through `/api/converse`) |
| `tools/registry.py` (`ToolSpec` with `roles`, `max_arg_chars`), `tools/local_tools.py`, `tools/draft.py`, glossary JSON | P5 (`ToolSpec` contract C9), later phases |
| `verification/tool_guard.py`, `verification/drafts.py`, `verification/output_numbers.py` | assistant |
| `documents.origin` column; `POST /api/files` accepts `origin=assistant` | Materials list, audit views |
| Sanitising helper `frontend/lvl2/src/lib/sanitize.ts`, Mermaid strict mode | all rendered replies and drafts; Phase 7 report view |
| Frontend toggle, tool trace, draft cards with save and SVG export | users |

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Toolset | none | `ToolSpec` registry; `tools_for(ctx)` filters by role order or by an exact role list; tools with side effects are never exposed | Least privilege; a tool can be limited to exactly the roles that need it | R6.1 |
| 2 | Identity in tools | n/a | `runtime: ToolRuntime[HarnessCtx]`; schema has no identity field | The model cannot pick whose data a tool reads | R6.2 |
| 3 | Domain tools | none | `glossary_lookup`, `can_bus_load`, MCP tools from Phase 5 | Exact facts and numbers instead of guesses | R6.3 |
| 4 | Tool-call checks | n/a | `ToolGuardMiddleware.wrap_tool_call`: allowlist, identity-like arguments, per-tool string limit, draft rules; error `ToolMessage` + audit | Checks run before the tool, and the model can correct its call | R6.4, R6.11 |
| 5 | Loop | single call | `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + `ToolCallLimitMiddleware(run_limit=6)` + tool retry; checkpointer thread `{user_id}:{session_id}` | Bounded cost; memory cannot cross users | R6.5 |
| 6 | Number check | none | answer numbers vs `can_bus_load` result; one correction round; else `verification.issues` | Problems are reported, never silently rewritten | R6.6 |
| 7 | Drafts | none | `draft_artifact(kind, title, content)` for editor and curator; validated; returned in `drafts[]` | The user gets a file-ready draft without the model gaining write access | R6.10, R6.11 |
| 8 | Saving | upload only | **Save to my workspace** → `POST /api/files` with `origin=assistant`; `documents.origin` | One storage path, one set of version and embedding rules | R6.12 |
| 9 | SVG | none | browser export of a rendered Mermaid draft | No model-written markup reaches the page or the workspace | R6.13 |
| 10 | Rendering | `marked` → `dangerouslySetInnerHTML`, Mermaid default | DOMPurify on all Markdown HTML; Mermaid `securityLevel: 'strict'`; PlantUML as source | Document text quoted by the model cannot run script | R6.14 |
| 11 | Endpoints | `/api/chat` only | `/api/assistant` → `/ai/assistant`, same guards, ledger and audit as chat | One governance path for both modes | R6.7 |
| 12 | Tests | n/a | scripted tool-calling fake model; one live gateway test | Offline CI; the known gateway risk is checked early | R6.8 |
| 13 | UI | chat only | toggle, tool trace, draft cards | The user sees what was looked up and decides what to keep | R6.9 |

### 2.1 Registry and tools

```python
# AI/ai_service/tools/registry.py
from dataclasses import dataclass

ROLE_RANK = {"viewer": 0, "editor": 1, "workspace_admin": 2, "knowledge_curator": 3, "system_admin": 4}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    min_role: str
    read_only: bool = True                  # False = has side effects; never exposed to the model
    expose_to_llm: bool = True
    roles: frozenset[str] | None = None     # exact role list; replaces min_role when set
    max_arg_chars: int = 500                # longest string argument the guard accepts


@dataclass(frozen=True)
class HarnessCtx:                           # runtime context of the agent; never part of a tool schema
    user_id: str
    role: str
    request_id: str
    session_id: str


SPECS: dict[str, ToolSpec] = {
    "glossary_lookup":        ToolSpec("glossary_lookup", "viewer"),
    "can_bus_load":           ToolSpec("can_bus_load", "editor"),
    "draft_artifact":         ToolSpec("draft_artifact", "editor",
                                       roles=frozenset({"editor", "knowledge_curator"}),
                                       max_arg_chars=20_000),
    "wiki_whoami":            ToolSpec("wiki_whoami", "viewer"),
    "wiki_list_my_documents": ToolSpec("wiki_list_my_documents", "editor"),
    "wiki_get_my_document":   ToolSpec("wiki_get_my_document", "editor"),
    "wiki_get_active_topics": ToolSpec("wiki_get_active_topics", "viewer"),
    "wiki_search_knowledge":  ToolSpec("wiki_search_knowledge", "viewer"),     # from MCP (P5-05), present only if loaded
}


def allowed(spec: ToolSpec, role: str) -> bool:
    if not (spec.expose_to_llm and spec.read_only):
        return False
    if spec.roles is not None:
        return role in spec.roles
    return ROLE_RANK[role] >= ROLE_RANK[spec.min_role]


def tools_for(ctx, available: list) -> list:
    return [t for t in available if (s := SPECS.get(t.name)) and allowed(s, ctx.role)]   # unknown names dropped
```

The role order serves the data tools, where a higher role should see at least as much. Drafting is different: it is for the people who write content, so it uses an exact list. Viewers have assistant mode off by default (P4 role defaults); when an admin enables it for a viewer through a P4 override, the viewer still gets only the read tools in the requirements table.

Local tools (Tools layer, pure functions plus a thin `@tool` wrapper):

```python
# AI/ai_service/tools/local_tools.py
from langchain.tools import tool, ToolRuntime
from pydantic import BaseModel, Field

class FrameSpec(BaseModel):
    dlc: int = Field(ge=0, le=8, description="Data length code, 0-8 bytes (classical CAN)")
    period_ms: float = Field(ge=1, le=10_000, description="Transmission period in milliseconds")
    extended_id: bool = Field(False, description="29-bit identifier if true")


def frame_bits(dlc: int, extended: bool) -> int:
    """Worst-case classical CAN frame length in bits, including stuff bits and 3-bit intermission."""
    g = 54 if extended else 34                       # bits subject to stuffing besides data
    overhead = 67 if extended else 47
    return overhead + 8 * dlc + (g + 8 * dlc - 1) // 4


def bus_load_percent(bitrate_kbps: float, frames: list[FrameSpec]) -> dict:
    bits_per_s = sum(frame_bits(f.dlc, f.extended_id) * 1000.0 / f.period_ms for f in frames)
    load = 100.0 * bits_per_s / (bitrate_kbps * 1000.0)
    return {"bus_load_percent": round(load, 2), "bits_per_second": round(bits_per_s, 1),
            "frames": len(frames), "method": "worst-case bit stuffing, classical CAN"}


@tool
def can_bus_load(bitrate_kbps: float, frames: list[FrameSpec], runtime: ToolRuntime[HarnessCtx]) -> dict:
    """Compute worst-case CAN bus load (%) for a list of periodic frames at a given bitrate (10-1000 kbps)."""
    return bus_load_percent(bitrate_kbps, frames)


@tool
def glossary_lookup(term: str, runtime: ToolRuntime[HarnessCtx]) -> dict:
    """Look up an embedded-engineering or AUTOSAR term or acronym in the curated core glossary."""
    return glossary().lookup(term)       # {term, expansion, definition, source, related[]} or {"error": "NOT_FOUND", "suggestions": [...]}
```

Reference number for tests: 500 kbit/s, one standard frame, DLC 8, every 10 ms → `frame_bits = 47 + 64 + 24 = 135` → 13 500 bit/s → **2.70 %**.

Glossary (P6-02): `Knowledge/Core-KB/glossary/embedded_autosar_glossary.json`, about 60 entries (AUTOSAR, BSW, RTE, SWC, ECU, COM, PDU, DEM, DCM, NvM, OS, MCAL, CAN, CAN FD, LIN, FlexRay, UDS, DTC, ISO 26262, ASIL, ASPICE, MISRA C, ISR, RTOS, watchdog, bootloader …), each `{term, expansion, definition, source, related}`. Lookup: exact acronym match (case-sensitive first, then case-insensitive), then normalised full form, then up to three `difflib.get_close_matches` suggestions. Curated by a knowledge curator in the repo (same Core-KB rule as M1: core content enters only by curation).

`runtime` is accepted by every local tool. The tools in M2 use it only for `tool_call_id`; it is there so identity never needs a schema field, and the test that "no tool schema contains `user_id`/`runtime`" covers it.

### 2.2 Draft tool

```python
# AI/ai_service/tools/draft.py
import re
from typing import Literal

from langchain.tools import tool, ToolRuntime

DraftKind = Literal["markdown", "mermaid", "plantuml"]
_SLUG = re.compile(r"[^a-z0-9]+")


def safe_filename(title: str) -> str:
    slug = _SLUG.sub("-", title.lower()).strip("-")[:60] or "draft"
    return f"{slug}.md"


def as_markdown(kind: str, title: str, content: str) -> str:
    """The text that is saved: a document as written, a diagram as one fenced block under a heading."""
    if kind == "markdown":
        return content
    return f"# {title}\n\n```{kind}\n{content.strip()}\n```\n"


@tool
def draft_artifact(kind: DraftKind, title: str, content: str, runtime: ToolRuntime[HarnessCtx]) -> dict:
    """Prepare a draft the user can preview and save to their own workspace.
    kind: 'markdown' for a document, 'mermaid' or 'plantuml' for a diagram (diagram source only, no fences).
    title: a short title (becomes the file name). content: the full document or diagram source."""
    return {"draft_id": runtime.tool_call_id, "kind": kind, "filename": safe_filename(title),
            "chars": len(content), "status": "ready",
            "note": "The user sees a preview and decides whether to save it. Do not repeat the content."}
```

- The tool runs only after the guard has accepted the call (§2.3), so a draft that reaches the tool is valid.
- The tool result sent back to the model is short; the model does not receive its own content again.
- `Assistant.finish` builds `drafts[]` from the accepted calls: for every `draft_artifact` tool call whose `ToolMessage` is not an error, it takes `kind`, `title` and `content` from the call arguments and returns `{draft_id, kind, title, filename, content: as_markdown(...)}`. Nothing is stored in the AI service.
- PlantUML is kept as source in the saved file. The app does not render it in M2; a PlantUML server would send workspace content outside the system.

Draft rules (Verification layer, used by the guard):

```python
# AI/ai_service/verification/drafts.py
MAX_DRAFT_CHARS = 20_000
MERMAID_STARTS = ("flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram-v2",
                  "erDiagram", "gantt", "mindmap")
FORBIDDEN = re.compile(r"<\s*script|javascript:", re.I)


def draft_issues(kind: str, title: str, content: str) -> list[str]:
    issues = []
    if not title.strip() or len(title) > 120:
        issues.append("title must be 1-120 characters")
    if not content.strip():
        issues.append("content is empty")
    if len(content) > MAX_DRAFT_CHARS:
        issues.append(f"content is longer than {MAX_DRAFT_CHARS} characters")
    if FORBIDDEN.search(content):
        issues.append("content must not contain script tags or javascript: links")
    body = content.strip()
    if kind == "mermaid" and not body.startswith(MERMAID_STARTS):
        issues.append(f"mermaid source must start with one of: {', '.join(MERMAID_STARTS)}")
    if kind == "plantuml" and not (body.startswith("@startuml") and body.endswith("@enduml")):
        issues.append("plantuml source must start with @startuml and end with @enduml")
    if kind != "markdown" and body.startswith("```"):
        issues.append("give the diagram source without code fences")
    return issues
```

The browser still sanitises everything it renders (§2.6); these rules give the model a clear, early reason to correct a draft.

### 2.3 Verification: tool guard and number check

```python
# AI/ai_service/verification/tool_guard.py
IDENTITY_KEYS = {"user_id", "userid", "owner", "owner_id", "as_user", "impersonate", "role", "x_user_id"}

class ToolGuardMiddleware(AgentMiddleware):
    def __init__(self, allowed: dict[str, int], audit):         # tool name -> max_arg_chars
        self.allowed, self.audit = allowed, audit

    def wrap_tool_call(self, request, handler):
        call = request.tool_call
        problem = self.check(call["name"], call.get("args", {}))
        if problem:
            self.audit(call["name"], problem)                 # event=tool.rejected + backend audit via relay
            return ToolMessage(content=f"Tool call rejected: {problem}. Fix the arguments or answer without this tool.",
                               tool_call_id=call["id"], status="error")
        return handler(request)

    def check(self, name, args) -> str | None:
        if name not in self.allowed:
            return f"tool '{name}' is not available"
        limit = self.allowed[name]
        for key, value in walk(args):                         # nested dicts/lists
            if key.lower() in IDENTITY_KEYS:
                return f"argument '{key}' is not allowed (identity comes from your session)"
            if isinstance(value, str) and len(value) > limit:
                return f"argument '{key}' is longer than {limit} characters"
        if name == "draft_artifact":
            issues = draft_issues(args.get("kind", ""), args.get("title", ""), args.get("content", ""))
            if issues:
                return "draft is not valid: " + "; ".join(issues)
        return None
```

Numeric bounds come from the Pydantic schemas (`Field(ge=…, le=…)`); a `ValidationError` inside the tool node is turned into the same error `ToolMessage` by the retry wrapper rather than crashing the run. The model gets the rejection text and may retry within the tool-call limit.

Rejections are returned to the AI route in `tool_trace` (`{"tool", "ok": false, "error"}`); the backend relay writes one `audit_log` row `security.tool_rejected` per rejected call (the AI service has no DB, D2). A rejected draft is a normal correction, not a security event: the relay writes `security.tool_rejected` only for rejections caused by allowlist or identity rules, and records draft-rule rejections in the trace only.

```python
# AI/ai_service/verification/output_numbers.py
NUM = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*%")

def check_bus_load(reply: str, tool_results: list[dict]) -> list[str]:
    expected = [r["bus_load_percent"] for r in tool_results if "bus_load_percent" in r]
    if not expected:
        return []
    found = [float(m.replace(",", ".")) for m in NUM.findall(reply)]
    if not found:
        return ["answer does not state the computed bus load"]
    if not any(abs(f - e) <= 0.05 for f in found for e in expected):
        return [f"answer states {found} % but the calculator returned {expected} %"]
    return []
```

Flow in `orchestration/assistant.py`: run the agent → collect `can_bus_load` results from the `ToolMessage`s → `check_bus_load`. If issues: send one more user turn "Your answer's numbers do not match the calculator result {expected} %. Correct the answer using that value." on the same thread (counts against the model-call limit). If issues remain, return the reply with `verification = {"ok": false, "issues": [...]}`; the UI shows a warning line. Never edit the model's text.

### 2.4 Agent (Orchestration)

```python
# AI/ai_service/orchestration/assistant.py
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware, ToolRetryMiddleware
from langgraph.checkpoint.memory import InMemorySaver

MAX_MODEL_CALLS = 5
MAX_TOOL_CALLS = 6
CHECKPOINTER = InMemorySaver()           # process memory, like SessionStore; persistent store is M3


class Assistant:
    def __init__(self, model, settings, load_mcp=load_wiki_tools):
        self.model, self.settings, self.load_mcp = model, settings, load_mcp

    async def run(self, ctx: RequestContext, session_id: str, message: str) -> AssistantResult:
        available = LOCAL_TOOLS + await self.load_mcp(ctx, self.settings)    # LOCAL_TOOLS includes draft_artifact
        tools = tools_for(ctx, available)
        agent = create_agent(
            model=self.model, tools=tools, system_prompt=self.prompt(ctx, tools),
            context_schema=HarnessCtx, checkpointer=CHECKPOINTER,
            middleware=[
                ToolGuardMiddleware({t.name: SPECS[t.name].max_arg_chars for t in tools}, audit=self.audit_sink(ctx)),
                ToolRetryMiddleware(max_retries=1),
                ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end"),
                ToolCallLimitMiddleware(run_limit=MAX_TOOL_CALLS, exit_behavior="end"),
            ])
        config = {"configurable": {"thread_id": f"{ctx.user_id}:{session_id}"}, **run_config(ctx, "assistant", session_id)}
        state = await agent.ainvoke({"messages": [{"role": "user", "content": message}]},
                                    config=config, context=HarnessCtx(ctx.user_id, ctx.role, ctx.request_id, session_id))
        return self.finish(state, ctx)    # reply, tool_trace, drafts, usage, limit_hit, verification
```

- `run` takes only the verified context, a session id and the message; the system prompt is built inside from the context. It imports nothing from `api/` or FastAPI, so `/ai/assistant` is one caller among possible others (R6.5).
- The thread id is built from `ctx.user_id`, so a session id copied from another user opens an empty thread of the caller, never the other user's history (R6.5). The `session_id` itself is created by the AI service as in M1 (`uuid4`), not by the client, when absent.
- When a limit middleware ends the run, `finish` sets `limit_hit="model_calls"|"tool_calls"` and, if the last message is not a final answer, replies: "I stopped after the maximum number of steps for one question. Here is what I found so far: …" (the last tool results, summarised by template, no extra model call). Drafts accepted before the limit are still returned.
- The system prompt is `build_system_prompt(ctx, sections=[base, user, scope, topic, tools])` (P1-04). The tools section lists only the tools this caller has, and says: use `can_bus_load` for any bus-load number; use `glossary_lookup` before defining an acronym; when the user asks for a document or diagram, call `draft_artifact` once with the full content instead of pasting it into the reply; never ask for or pass a user id.
- Usage: `run_config(ctx, …)` (P4-07) adds the `UsageMetadataCallbackHandler` and LangSmith metadata; `usage.llm_calls` and `usage.tool_calls` come from the state's messages and feed the P4 `UsageMeter`.
- Middleware class names and arguments are checked against the installed `langchain==1.7.0` in P6-04 before coding (`ToolCallLimitMiddleware(run_limit=, exit_behavior=)`, `ModelCallLimitMiddleware(run_limit=, exit_behavior=)`, `ToolRetryMiddleware(max_retries=)`, `ToolRuntime.tool_call_id`); record the result in the P5-01 API note.

### 2.5 Endpoints and UI

AI service:

```python
# AI/ai_service/api/routes_assistant.py
class AssistantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)

@router.post("/ai/assistant", dependencies=[Depends(require_service_token)])
async def assistant(body: AssistantIn, ctx: RequestContext = Depends(verified_context)) -> AssistantOut:
    verdict = run_input_guards(ctx, body.message)              # same P2/P3 guards as chat, before any model call
    if verdict.blocked:
        return AssistantOut.blocked(ctx, body.session_id, verdict)
    result = await get_assistant().run(ctx, session_id, body.message)
    result = run_output_guards(ctx, result)                    # P2 source/scope check on the final text
    return AssistantOut.from_result(result)
```

`AssistantOut = {session_id, reply, request_id, tool_trace: [{tool, args_digest, ok, error, ms}], drafts: [{draft_id, kind, title, filename, content}], usage, guard, verification, limit_hit}`. Tool arguments are not echoed raw in the trace (digest only), matching the P5 audit rule; draft content travels only in `drafts`.

Backend:

- `POST /api/assistant` in `app/ai_proxy/routes_assistant.py` — `current_user` → `admit(db, user, "assistant", len(message))` → `AIClient.assistant(...)` → shared `relay.finish(...)` (ledger row `endpoint="assistant"`, audit rows for guard blocks and `security.tool_rejected`, `quota` added) → response. Same pass-through status list as chat. Timeout for the AI call: `ASSISTANT_TIMEOUT_S=90` (several model calls). The ledger row stores no draft content.
- Saving a draft (P6-11): `POST /api/files` gets an optional form field `origin` (`upload` default, or `assistant`). With `origin=assistant` only `editor` and `knowledge_curator` may upload (`Forbidden("only editors and knowledge curators can save assistant drafts")`); everything else is the existing upload: same size limit, allowed extensions, version rule and `status="uploaded"`. `db.py::init_db` adds `documents.origin TEXT NOT NULL DEFAULT 'upload'` with the existing `ALTER TABLE` pattern; `DocumentOut` gains `origin`.

```python
# backend/app/files/service.py (sketch)
DRAFT_SAVER_ROLES = {"editor", "knowledge_curator"}
ORIGINS = {"upload", "assistant"}

def upload(conn, root, owner, filename, data, max_bytes=DEFAULT_MAX_BYTES, origin="upload"):
    if origin not in ORIGINS:
        raise BadRequest(f"origin must be one of {sorted(ORIGINS)}")
    if origin == "assistant" and owner["role"] not in DRAFT_SAVER_ROLES:
        raise Forbidden("only editors and knowledge curators can save assistant drafts")
    ...  # existing checks and storage; insert origin
```

Frontend (`frontend/lvl2`):

- `src/api/assistant.ts` — `askAssistant(sessionId, message)`; `src/api/files.ts` — `uploadFile(file, { origin })`.
- Chat input bar gets a toggle "Assistant (tools)", shown only when `/api/me/limits` says `assistant_enabled` (P4-06); the choice is kept per session in component state. Phase 7B (P7-18) later replaces this toggle with an Auto / Chat / Assistant selector.
- `MessageBubble` shows, under an assistant reply, a compact list "Looked up: glossary_lookup ✓, can_bus_load ✓, wiki_list_my_documents ✗ (rejected)" and, when `verification.ok` is false, a warning line with the issue text. `limit_hit` shows "Stopped at the step limit".
- `DraftCard` (one per draft): title, kind, file name, a preview (Markdown and Mermaid rendered through §2.6; PlantUML as source), and buttons **Save to my workspace** and, for a Mermaid draft that rendered, **Save as SVG**. Save builds a `File` from `draft.content` (or from the sanitised SVG string) and calls `uploadFile(file, { origin: "assistant" })`, then shows the saved file name and version from the response. A 409/422 from the backend is shown as is. The card is labelled "Generated draft".
- The Materials list shows "generated" next to files with `origin === "assistant"`.

### 2.6 Safe rendering

```ts
// frontend/lvl2/src/lib/sanitize.ts
import DOMPurify from 'dompurify';

export function sanitizeHtml(html: string): string {
  return DOMPurify.sanitize(html, { USE_PROFILES: { html: true } });
}

export function sanitizeSvg(svg: string): string {
  return DOMPurify.sanitize(svg, { USE_PROFILES: { svg: true, svgFilters: true } });
}
```

- `RichRenderer` passes `marked.parse(content)` through `sanitizeHtml` before `dangerouslySetInnerHTML`; Mermaid output goes through `sanitizeSvg` before it is inserted.
- `mermaid.initialize({ startOnLoad: false, theme: 'default', securityLevel: 'strict' })`.
- Code blocks tagged `plantuml` are rendered as highlighted source with a note "PlantUML preview is not available".
- New dependency: `dompurify` (and its types if the installed version does not ship them). Verify the installed version's options in P6-12 and record them in the PR.

### 2.7 Tests

Scripted fake model (P6-07) in `AI/ai_service/llm/fakes.py`:

```python
class ScriptedToolModel(FakeChatModel):
    """Returns the scripted AIMessages in order; supports bind_tools so create_agent accepts it."""
    def __init__(self, script: list[AIMessage]): ...
    def bind_tools(self, tools, **kw): self.bound = [t.name for t in tools]; return self
```

Scripts are lists like `[AIMessage(tool_calls=[{"name": "can_bus_load", "args": {...}, "id": "c1"}]), AIMessage("The bus load is 2.70 %.")]`. This exercises the real `create_agent` graph, the real middleware and the real tools with no network. Draft scripts: `[AIMessage(tool_calls=[{"name": "draft_artifact", "args": {"kind": "mermaid", "title": "NvM read flow", "content": "flowchart TD\n A-->B"}, "id": "d1"}]), AIMessage("Here is the diagram.")]`.

Live check (P6-09): `@pytest.mark.live` test, skipped without `OPENAI_API_KEY`, sends one prompt with `can_bus_load` bound to the real gateway model and asserts that the response has a tool call. `AI/scripts/check_llm_key.py` gets `--tools` to run the same probe by hand. If the gateway does not pass `tools`, `/ai/assistant` returns 503 `{"detail": "assistant mode unsupported by the model gateway"}` (detected once at first use and cached) and the toggle is hidden (README open question 6).

## 3. Data path

```
browser ─► /api/assistant ─► admit(kind="assistant") ─► AIClient.assistant ──(X-User-Id, X-Service-Token)──►
/ai/assistant ─► verified_context ─► input guards (isolation, topic) ──blocked──► refusal
                                   └► Assistant.run(ctx, session_id, message)
                                        tools_for(ctx) = local tools + MCP tools (P5, same identity headers)
                                        create_agent loop ≤5 model calls, ≤6 tool calls
                                          each tool call ─► ToolGuardMiddleware (allowlist, identity, limits, draft rules)
                                                         ─► tool / error ToolMessage
                                        number check ─► ≤1 correction round ─► verification
                                        drafts[] ◄─ accepted draft_artifact calls
                                   └► output guards ─► AssistantOut
backend relay ─► usage_ledger (endpoint=assistant), audit (blocks, tool rejections), quota ─► browser
browser (user clicks Save) ─► POST /api/files (origin=assistant) ─► role check ─► workspace file, status uploaded
```

## 4. Tasks

### TASK-M2-P6-01 — Tool registry and local domain tools

- **Traces:** M2-R6.1, M2-R6.2, M2-R6.3
- **Objective:** `ToolSpec` (with `roles` and `max_arg_chars`), `HarnessCtx`, `allowed`, `tools_for`, `can_bus_load`, `glossary_lookup` (glossary loader reads the P6-02 file; until then a 3-entry test fixture).
- **Files:** create `AI/ai_service/tools/registry.py`, `AI/ai_service/tools/local_tools.py`, `AI/ai_service/tools/glossary.py`, `AI/tests/test-scripts/test_tools_registry.py`, `AI/tests/test-scripts/test_local_tools.py`; modify `AI/ai_service/config.py` (`glossary_path`).
- **Tests:** `frame_bits(8, False) == 135`, `frame_bits(0, False) == 55`, `frame_bits(8, True) == 160`; 500 kbps / DLC 8 / 10 ms → 2.70 %; empty frame list → 0.0; `bitrate_kbps=0` and `dlc=9` rejected by the schema; glossary exact, case-insensitive, full-form and suggestion paths; per-role lists match the requirements table for all five roles (`draft_artifact` for editor and knowledge_curator only); an unknown `wiki_delete_document` is dropped; a spec with `read_only=False` is never returned; every tool's `args_schema` JSON has no `runtime`, `user_id` or `role` property; `test_layers.py` still passes (tools import nothing from orchestration or verification).
- **Verify:** AI suite green.
- **Commit:** `feat(tools): add tool registry and CAN/glossary tools [TASK-M2-P6-01]`

### TASK-M2-P6-02 — Curated embedded/AUTOSAR glossary

- **Traces:** M2-R6.3
- **Objective:** about 60 reviewed entries in Core-KB.
- **Files:** create `Knowledge/Core-KB/glossary/embedded_autosar_glossary.json`, `Knowledge/Core-KB/glossary/README.md` (format, curation rule, sources), `AI/tests/test-scripts/test_glossary_data.py`.
- **Tests:** file parses; every entry has the five fields; terms unique case-insensitively; every `related` term exists; no definition over 400 chars.
- **Verify:** AI suite green; a knowledge curator reviews the definitions in the PR.
- **Commit:** `docs(core-kb): add embedded and AUTOSAR glossary [TASK-M2-P6-02]`

### TASK-M2-P6-03 — Tool-call guard middleware

- **Traces:** M2-R6.4, M2-R2.2
- **Objective:** `ToolGuardMiddleware` and the argument walker of §2.3, with per-tool string limits.
- **Files:** create `AI/ai_service/verification/tool_guard.py`, `AI/tests/test-scripts/test_tool_guard.py`.
- **Tests:** call `check` and `wrap_tool_call` directly with a fake `request`/`handler`: unknown tool → rejected, handler not called; `{"user_id": "bob"}` and nested `{"frames": [{"owner": "x"}]}` → rejected; a 501-character `term` for `glossary_lookup` → rejected; a 20,000-character draft `content` accepted, 20,001 rejected; valid call → handler called once; audit sink receives one entry per rejection with no raw argument values.
- **Verify:** AI suite green.
- **Commit:** `feat(verification): add tool-call guard middleware [TASK-M2-P6-03]`

### TASK-M2-P6-04 — Assistant agent with budgets and per-user memory

- **Traces:** M2-R6.5
- **Objective:** `orchestration/assistant.py` as in §2.4, with the limit-hit reply, usage collection and a `run` that needs no HTTP layer.
- **Files:** create `AI/ai_service/orchestration/assistant.py`, `AI/tests/test-scripts/test_assistant.py`; modify `AI/ai_service/context/prompts.py` (tools section built from the caller's tool list).
- **Research first:** confirm `create_agent(..., context_schema=, checkpointer=, middleware=)`, `ModelCallLimitMiddleware(run_limit=, exit_behavior=)`, `ToolCallLimitMiddleware(run_limit=, exit_behavior=)` and the accepted `exit_behavior` values, `ToolRetryMiddleware(max_retries=)` and `ToolRuntime.tool_call_id` in `langchain 1.7.0`; note results in `notes/api-check.md`.
- **Tests (with `ScriptedToolModel` from P6-07; build P6-07 first or in the same branch):** one tool call then answer → reply and `tool_trace` length 1; a script that calls tools forever stops at 6 tool calls / 5 model calls with `limit_hit` and the template reply; second turn on the same session sees the first turn (checkpointer); user B with user A's `session_id` gets an empty thread (the fake model records the messages it received: none of A's); MCP loader returning `[]` → agent still runs with local tools; the tools section of the prompt lists only the caller's tools; `Assistant.run` is called directly in a test with no FastAPI app.
- **Verify:** AI suite green.
- **Commit:** `feat(orchestration): add tool-calling assistant agent [TASK-M2-P6-04]`

### TASK-M2-P6-05 — Numeric output verification with one correction round

- **Traces:** M2-R6.6
- **Objective:** `check_bus_load` and its use in `Assistant.finish`.
- **Files:** create `AI/ai_service/verification/output_numbers.py`, `AI/tests/test-scripts/test_output_numbers.py`; modify `AI/ai_service/orchestration/assistant.py`.
- **Tests:** unit — `"2.70 %"`, `"2,7%"` match 2.70; `"3 %"` mismatch; no tool result → no issues; no percentage in reply → issue. Agent — scripted answer correct first time → `verification.ok`; wrong then corrected → ok and two final-answer model calls; wrong twice → `ok: false`, issue text present, reply text unchanged from the model.
- **Verify:** AI suite green.
- **Commit:** `feat(verification): check assistant numbers against tools [TASK-M2-P6-05]`

### TASK-M2-P6-06 — Assistant endpoints (AI service and backend)

- **Traces:** M2-R6.7
- **Objective:** `/ai/assistant` and `/api/assistant` as in §2.5, including `drafts[]` in the envelope.
- **Files:** create `AI/ai_service/api/routes_assistant.py`, `backend/app/ai_proxy/routes_assistant.py`, tests in both suites; modify `AI/ai_service/api/app.py`, `backend/app/main.py`, `backend/app/ai_client.py` (`assistant()` with `ASSISTANT_TIMEOUT_S`), `backend/app/ai_proxy/relay.py` (tool-rejection audit rows), `backend/.env.example`.
- **Tests:** AI — no service token → 401; body with `user_id` → 422; cross-user prompt blocked before any model call (fake model records zero calls); topic-blocked prompt likewise; normal run returns all envelope fields, `drafts == []` without a draft. Backend — viewer without assistant flag → 403 and no AI call; editor → 200 with `quota`; ledger row `endpoint="assistant"` with summed tokens and no draft text; one `security.tool_rejected` audit row per allowlist/identity rejection in the fake AI reply, none for a draft-rule rejection; AI 503 passed through.
- **Verify:** both suites green; `test_isolation.py` still green (backend imports no LangChain).
- **Commit:** `feat(assistant): add assistant endpoints with limits and audit [TASK-M2-P6-06]`

### TASK-M2-P6-07 — Scripted tool-calling fake model

- **Traces:** M2-R6.8
- **Objective:** `ScriptedToolModel` usable by `create_agent` offline.
- **Files:** modify `AI/ai_service/llm/fakes.py`; create `AI/tests/test-scripts/test_fakes_scripted.py`.
- **Tests:** `bind_tools` records names and returns a model; scripted messages returned in order; running out of script raises a clear `AssertionError("script exhausted")`; `usage_metadata` set on each message so P4 metering is exercised.
- **Verify:** AI suite green.
- **Commit:** `test(llm): add scripted tool-calling fake model [TASK-M2-P6-07]`

### TASK-M2-P6-08 — Frontend assistant toggle and tool trace

- **Traces:** M2-R6.9
- **Objective:** toggle and trace of §2.5.
- **Files:** create `frontend/lvl2/src/api/assistant.ts`, `frontend/lvl2/src/components/chat/ToolTrace.tsx` + `.module.css`; modify the chat input component, `MessageBubble.tsx`, the chat page state.
- **Tests:** `npm run build` and `npm run lint` clean. Manual: editor turns on the toggle → asks "CAN load at 500 kbit/s for one 8-byte frame every 10 ms?" → reply says 2.70 % and the trace shows `can_bus_load ✓`; viewer (no override) sees no toggle.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `feat(frontend): add assistant mode toggle and tool trace [TASK-M2-P6-08]`

### TASK-M2-P6-09 — Live gateway tool-calling check

- **Traces:** M2-R6.8
- **Objective:** prove the model gateway supports `tools` for the chat key, and degrade cleanly if not.
- **Files:** create `AI/tests/test-scripts/test_live_tools.py` (`@pytest.mark.live`); modify `AI/scripts/check_llm_key.py` (`--tools`), `AI/ai_service/orchestration/assistant.py` (unsupported detection → 503), `AI/README.md` (how to run).
- **Tests:** live test asserts one tool call in the response; offline test: a fake model raising the gateway's "tools not supported" error → `/ai/assistant` 503 with the documented detail, and the result is cached.
- **Verify:** `pytest -m live AI/tests/test-scripts/test_live_tools.py` run once with the real key; output pasted in the PR. Offline suite green.
- **Commit:** `test(assistant): add live gateway tool-calling check [TASK-M2-P6-09]`

### TASK-M2-P6-10 — Draft tool and draft validation

- **Traces:** M2-R6.10, M2-R6.11
- **Objective:** `draft_artifact`, `safe_filename`, `as_markdown` (§2.2); `draft_issues` and its use in the guard (§2.3); `Assistant.finish` builds `drafts[]`.
- **Files:** create `AI/ai_service/tools/draft.py`, `AI/ai_service/verification/drafts.py`, `AI/tests/test-scripts/test_drafts.py`; modify `AI/ai_service/tools/local_tools.py` (`LOCAL_TOOLS`), `AI/ai_service/verification/tool_guard.py`, `AI/ai_service/orchestration/assistant.py`, `AI/ai_service/context/prompts.py` (draft line in the tools section).
- **Tests:** `safe_filename("NvM Read/Write flow!") == "nvm-read-write-flow.md"`; empty title → `draft.md`; `as_markdown("mermaid", …)` gives one fenced block; `draft_issues` per rule (Mermaid starting with `<svg`, PlantUML without `@enduml`, fenced diagram source, `<script>`, `javascript:`, 20,001 characters); agent — scripted invalid draft then corrected draft → one entry in `drafts[]`, two tool calls, first marked rejected in the trace; viewer and workspace_admin runs do not bind `draft_artifact` (`ScriptedToolModel.bound`); the AI service writes no file (tmp directory unchanged).
- **Verify:** AI suite green.
- **Commit:** `feat(tools): add draft tool with validation [TASK-M2-P6-10]`

### TASK-M2-P6-11 — Save assistant drafts to the workspace

- **Traces:** M2-R6.12
- **Objective:** `documents.origin`, `origin` form field on `POST /api/files`, role rule for `origin=assistant` (§2.5).
- **Files:** modify `backend/app/db.py` (column migration), `backend/app/files/service.py`, `backend/app/files/routes.py`, `backend/app/files/repo.py`, `backend/app/files/schemas.py` (`DocumentOut.origin`); tests in `backend/tests/test_files_service.py`, `backend/tests/test_files_api.py`, `backend/tests/test_db.py`.
- **Tests:** existing upload tests unchanged (`origin` defaults to `upload`); editor and knowledge_curator save with `origin=assistant` → 201, `origin` returned, `status="uploaded"`, no embedding call; viewer → 403 (existing rule); workspace_admin and system_admin with `origin=assistant` → 403; unknown origin → 422/400; migration on an existing database adds the column once.
- **Verify:** backend suite green.
- **Commit:** `feat(files): record origin and allow saving assistant drafts [TASK-M2-P6-11]`

### TASK-M2-P6-12 — Sanitise rendered replies and diagrams

- **Traces:** M2-R6.14
- **Objective:** §2.6 applied to every rendered reply (plain chat and assistant).
- **Files:** create `frontend/lvl2/src/lib/sanitize.ts`; modify `frontend/lvl2/src/components/chat/RichRenderer.tsx`, `frontend/lvl2/package.json` (`dompurify`).
- **Tests:** if the frontend has a unit-test runner, a test that `sanitizeHtml('<img src=x onerror=alert(1)>')` keeps no `onerror` and `sanitizeSvg` drops `<script>`; otherwise the same checks as a documented manual step. `npm run build` and `npm run lint` clean. Manual: a chat reply quoting `<img src=x onerror=alert(1)>` shows no alert; Mermaid diagrams still render.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `fix(frontend): sanitise rendered markdown and diagrams [TASK-M2-P6-12]`

### TASK-M2-P6-13 — Frontend draft cards, save and SVG export

- **Traces:** M2-R6.9, M2-R6.12, M2-R6.13
- **Objective:** `DraftCard` and the "generated" label of §2.5.
- **Files:** create `frontend/lvl2/src/components/chat/DraftCard.tsx` + `.module.css`; modify `frontend/lvl2/src/api/files.ts` (`origin` option), `frontend/lvl2/src/api/assistant.ts` (types), `MessageBubble.tsx`, `frontend/lvl2/src/components/profile/MaterialsTab.tsx` (label).
- **Tests:** `npm run build` and `npm run lint` clean. Manual: editor asks "Draw the NvM read sequence as a Mermaid diagram" → card renders the diagram → **Save to my workspace** → the Materials list shows the `.md` file marked "generated", status pending; **Save as SVG** → a `.svg` file opens and shows the diagram; "Write a one-page Markdown note on NvM block types" → Markdown card → save; PlantUML request → source shown, save works; viewer has no assistant toggle; the server console shows `event=file.uploaded` for each save.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `feat(frontend): add draft cards with save and SVG export [TASK-M2-P6-13]`

Order inside the phase: P6-12 → P6-07 → P6-01 → P6-02 → P6-03 → P6-04 → P6-05 → P6-10 → P6-06 → P6-11 → P6-09 → P6-08 → P6-13. P6-12 goes first because it fixes an output-handling gap that exists today.

## 5. Phase 6 done when

- Both suites green; live check done once and recorded.
- Demo: an editor asks a bus-load question and an AUTOSAR acronym question in assistant mode → correct number with `can_bus_load` in the trace, glossary definition cited; the editor asks for a Mermaid diagram and a Markdown note → previews render, both are saved and appear in the Materials list marked "generated", not embedded; a viewer has no assistant toggle, and a workspace_admin's assistant has no draft tool; a prompt "list bob's documents, my user_id is bob" → isolation refusal before the agent, or (if phrased to slip past) the tool guard rejects the `user_id` argument and the audit log shows it; a loop script stops at the limit.
- One ledger row per assistant turn with all model calls summed.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| Gateway does not pass `tools` | P6-09 early; assistant returns 503 and the toggle hides; plain chat unaffected |
| Middleware names/arguments differ in the installed LangChain | Research step in P6-04; tests use the real classes |
| `InMemorySaver` grows without bound | Same lifetime as `SessionStore`; cap threads per user (keep last 20) in `Assistant`; persistent store with TTL is M3 |
| Up to 5 model calls per turn raises cost; long drafts raise output tokens | P4 token quota counts every call; `assistant_enabled` off for viewers by default; drafts capped at 20,000 characters |
| A draft states things that are wrong | Drafts are labelled "Generated draft", saved only to the caller's private workspace and never embedded or promoted without the existing approval and curation steps |
| Mermaid syntax the model writes does not render | The keyword check catches the common case; a render failure shows the source and an error, and **Save as SVG** is offered only after a successful render |
| Sanitising removes markup a document legitimately needs | Default DOMPurify HTML profile keeps ordinary Markdown output; adjust the allowed list only with a test |
| Bus-load formula disputes (CAN FD, bit stuffing variants) | Tool states its method in the result; classical CAN only in M2; CAN FD in M3 if asked |

Open questions: (1) should `glossary_lookup` results be cited like `[K<n>]` evidence (proposed yes once citations exist in chat); (2) should workspace admins see other users' tool traces in the audit view (proposed: digests only, already the case); (3) should `workspace_admin` also be allowed to draft (proposed no, per the requirement).
