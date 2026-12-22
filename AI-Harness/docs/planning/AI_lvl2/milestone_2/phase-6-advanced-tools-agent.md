# Phase 6 — Advanced tools: a role-aware tool-calling assistant (Milestone 2)

> Requirements: M2-R6.1 – M2-R6.9 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-6--advanced-tools-a-role-aware-tool-calling-assistant)) · Level-2: CORE-06, CORE-07, CORE-08, AI-09 (short-term memory), AI-10, AI-12, AI-22, AI-23.1, AI-23.4 · Course: W1 *Agent Harness* and [workshop week 1](lvl2_course_materials/workshop_week1.html) (case B "over-privileged tool", case C "no stopping point", "the model must not guess numbers", "identity from the session, never from a tool argument"); W1 *create_agent* (`ToolRuntime` hidden from the schema, middleware); W2 *LangGraph memory* (checkpointer, `thread_id`); W3 *Guardrails* ("report issues, do not hide them") · Depends on: P1, P2-02, P4-02, P4-03, P5-06 · Effort: M–L

## 1. Introduction

### What this phase changes and why

M1 chat is a single model call: the model answers from its prompt and (after M1 P5) retrieved evidence. It cannot look anything up on demand and it does arithmetic in its head. The workshop's lesson is that an *agent* is the model plus a harness that decides which tools exist, what they may receive, when the loop stops and how the answer is checked.

Phase 6 adds an **assistant mode** next to plain chat. It is a LangChain v1 `create_agent` agent whose harness parts are all in the layers built in Phase 1:

| Layer | Phase 6 part |
|---|---|
| Context | `HarnessCtx` passed as runtime context (identity, never in a tool schema); thread key `{user_id}:{session_id}` |
| Tools | `tools/registry.py` with `ToolSpec`; local tools `glossary_lookup`, `can_bus_load`; MCP tools from Phase 5 |
| Orchestration | `orchestration/assistant.py`: `create_agent` + model-call limit 5, tool-call limit 6, bounded tool retry |
| Verification | `verification/tool_guard.py` (allowlist, identity args, bounds) and `verification/output_numbers.py` (answer numbers vs calculator) |
| Operations | tool trace, usage per call (P4 meter), audit of rejected tool calls |

It stays small on purpose: read-only tools only (no write tool reaches the model; HITL approval for write tools is M3), one agent, in-memory checkpointer.

### Inputs

| Input | From |
|---|---|
| `RequestContext`, `verified_context`, `ChatPipeline` input/output guards | P1-02, P1-06, P1-07 |
| Isolation and topic guards as `InputGuard`s | P2-05, P3-05 |
| `admit(kind="assistant")`, `assistant_enabled` per role, usage ledger | P4-02, P4-04 |
| `UsageMeter` / `UsageMetadataCallbackHandler` wiring | P4-03 |
| `load_wiki_tools(ctx)` | P5-06 |
| `get_chat_model(settings)`, `FakeChatModel` | M1 P1, `llm/fakes.py` |

### Outputs

| Output | Used by |
|---|---|
| `POST /ai/assistant`, `POST /api/assistant` | frontend, demo |
| `tools/registry.py`, `tools/local_tools.py`, glossary JSON | P5 (`ToolSpec` C9), later phases |
| `verification/tool_guard.py`, `verification/output_numbers.py` | assistant |
| Frontend "Assistant (tools)" toggle and tool trace | users |

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Toolset | none | `ToolSpec` registry; `tools_for(ctx)` filters by role; write tools have `expose_to_llm=False` | Least privilege (workshop case B, OWASP *Excessive agency*) | R6.1 |
| 2 | Identity in tools | n/a | `runtime: ToolRuntime[HarnessCtx]`; schema has no identity field | The model cannot pick whose data a tool reads | R6.2 |
| 3 | Domain tools | none | `glossary_lookup`, `can_bus_load`, MCP `list_my_documents`, `get_active_topics`, [gated] `search_knowledge` | Exact facts and numbers instead of guesses | R6.3 |
| 4 | Tool-call checks | n/a | `ToolGuardMiddleware.wrap_tool_call`: allowlist, identity-like args, string length, numeric bounds; error `ToolMessage` + audit | Verification before the tool runs | R6.4 |
| 5 | Loop | single call | `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + `ToolCallLimitMiddleware(run_limit=6)` + tool retry (2 attempts); checkpointer thread `{user_id}:{session_id}` | Bounded cost; memory cannot cross users (workshop case C) | R6.5 |
| 6 | Number check | none | answer numbers vs `can_bus_load` result; one correction round; else `verification.issues` | Reports, never silently rewrites (course W3) | R6.6 |
| 7 | Endpoints | `/api/chat` only | `/api/assistant` → `/ai/assistant`, same guards, ledger and audit as chat | One governance path for both modes | R6.7 |
| 8 | Tests | n/a | scripted tool-calling fake model; one live gateway test | Offline CI; known gateway risk checked early | R6.8 |
| 9 | UI | chat only | toggle + tool trace list under the reply | User sees what was looked up | R6.9 |

### 2.1 Registry and tools

```python
# AI/ai_service/tools/registry.py
from dataclasses import dataclass

ROLE_RANK = {"viewer": 0, "editor": 1, "workspace_admin": 2, "knowledge_curator": 3, "system_admin": 4}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    min_role: str
    read_only: bool = True
    expose_to_llm: bool = True


@dataclass(frozen=True)
class HarnessCtx:                       # runtime context of the agent; never part of a tool schema
    user_id: str
    role: str
    request_id: str
    session_id: str


SPECS: dict[str, ToolSpec] = {
    "glossary_lookup":        ToolSpec("glossary_lookup", "viewer"),
    "can_bus_load":           ToolSpec("can_bus_load", "editor"),
    "wiki_whoami":            ToolSpec("wiki_whoami", "viewer"),
    "wiki_list_my_documents": ToolSpec("wiki_list_my_documents", "editor"),
    "wiki_get_my_document":   ToolSpec("wiki_get_my_document", "editor"),
    "wiki_get_active_topics": ToolSpec("wiki_get_active_topics", "viewer"),
    "wiki_search_knowledge":  ToolSpec("wiki_search_knowledge", "viewer"),     # gated, present only if loaded
}


def tools_for(ctx, available: list) -> list:
    rank = ROLE_RANK[ctx.role]
    out = []
    for tool in available:
        spec = SPECS.get(tool.name)
        if spec and spec.expose_to_llm and spec.read_only and rank >= ROLE_RANK[spec.min_role]:
            out.append(tool)
    return out                           # unknown tool names are dropped (deny by default)
```

Viewers do not have assistant mode by default (P4 role defaults), so the role split that matters in M2 is editor vs viewer when an admin enables assistant mode for a viewer through a P4 override. The test still covers both.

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

`runtime` is accepted but not used by the local tools in M2; it is there so the guard and future tools have identity without a schema field, and the test that "no tool schema contains `user_id`/`runtime`" covers it.

### 2.2 Verification: tool guard and number check

```python
# AI/ai_service/verification/tool_guard.py
IDENTITY_KEYS = {"user_id", "userid", "owner", "owner_id", "as_user", "impersonate", "role", "x_user_id"}
MAX_STR = 500

class ToolGuardMiddleware(AgentMiddleware):
    def __init__(self, allowed: set[str], audit):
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
        for key, value in walk(args):                         # nested dicts/lists
            if key.lower() in IDENTITY_KEYS:
                return f"argument '{key}' is not allowed (identity comes from your session)"
            if isinstance(value, str) and len(value) > MAX_STR:
                return f"argument '{key}' is longer than {MAX_STR} characters"
        return None
```

Numeric bounds come from the Pydantic schemas (`Field(ge=…, le=…)`); a `ValidationError` inside the tool node is turned into the same error `ToolMessage` by the retry wrapper rather than crashing the run. The model gets the rejection text and may retry within the tool-call limit.

Rejections are returned to the AI route in `tool_trace` (`{"tool", "ok": false, "error"}`); the backend relay writes one `audit_log` row `security.tool_rejected` per rejected call (the AI service has no DB, D2).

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

### 2.3 Agent (Orchestration)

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

    async def run(self, ctx: RequestContext, session_id: str, message: str, system_prompt: str) -> AssistantResult:
        available = LOCAL_TOOLS + await self.load_mcp(ctx, self.settings)
        tools = tools_for(ctx, available)
        agent = create_agent(
            model=self.model, tools=tools, system_prompt=system_prompt,
            context_schema=HarnessCtx, checkpointer=CHECKPOINTER,
            middleware=[
                ToolGuardMiddleware({t.name for t in tools}, audit=self.audit_sink(ctx)),
                ToolRetryMiddleware(max_retries=1),
                ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end"),
                ToolCallLimitMiddleware(run_limit=MAX_TOOL_CALLS, exit_behavior="end"),
            ])
        config = {"configurable": {"thread_id": f"{ctx.user_id}:{session_id}"}, **run_config(ctx)}
        state = await agent.ainvoke({"messages": [{"role": "user", "content": message}]},
                                    config=config, context=HarnessCtx(ctx.user_id, ctx.role, ctx.request_id, session_id))
        return self.finish(state, ctx)    # reply, tool_trace, usage, limit_hit, verification
```

- The thread id is built from `ctx.user_id`, so a session id copied from another user opens an empty thread of the caller, never the other user's history (R6.5). The `session_id` itself is created by the AI service as in M1 (`uuid4`), not by the client, when absent.
- When a limit middleware ends the run, `finish` sets `limit_hit="model_calls"|"tool_calls"` and, if the last message is not a final answer, replies: "I stopped after the maximum number of steps for one question. Here is what I found so far: …" (the last tool results, summarised by template, no extra model call).
- The system prompt is `build_system_prompt(ctx, sections=[base, user, scope, topic, tools])` (P1-04) with a tools section that says: use `can_bus_load` for any bus-load number, use `glossary_lookup` before defining an acronym, never ask for or pass a user id.
- Usage: `run_config(ctx)` (P4-05) adds the `UsageMetadataCallbackHandler` and LangSmith metadata; `usage.llm_calls` and `usage.tool_calls` come from the state's messages.
- Middleware class names and arguments (`exit_behavior`, `ToolRetryMiddleware`) are checked against the installed `langchain==1.7.0` in P6-04 before coding; record the result in the P5-01 API note.

### 2.4 Endpoints and UI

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
    result = await get_assistant().run(ctx, session_id, body.message, prompt)
    result = run_output_guards(ctx, result)                    # P2 source/scope check on the final text
    return AssistantOut.from_result(result)
```

`AssistantOut = {session_id, reply, request_id, tool_trace: [{tool, args_digest, ok, error, ms}], usage, guard, verification, limit_hit}`. Tool arguments are not echoed raw in the trace (digest only), matching the P5 audit rule.

Backend: `POST /api/assistant` in `app/ai_proxy/routes_assistant.py` — `current_user` → `admit(db, user, "assistant", len(message))` → `AIClient.assistant(...)` → shared `relay.finish(...)` (ledger row `endpoint="assistant"`, audit rows for guard blocks and `security.tool_rejected`, `quota` added) → response. Same pass-through status list as chat. Timeout for the AI call: `ASSISTANT_TIMEOUT_S=90` (several model calls).

Frontend (`frontend/lvl2`):

- `src/api/assistant.ts` — `askAssistant(sessionId, message)`.
- Chat input bar gets a toggle "Assistant (tools)", shown only when `/api/me/limits` says `assistant_enabled` (P4-06); the choice is kept per session in component state.
- `MessageBubble` shows, under an assistant reply, a compact list "Looked up: glossary_lookup ✓, can_bus_load ✓, wiki_list_my_documents ✗ (rejected)" and, when `verification.ok` is false, a warning line with the issue text. `limit_hit` shows "Stopped at the step limit".

### 2.5 Tests

Scripted fake model (P6-07) in `AI/ai_service/llm/fakes.py`:

```python
class ScriptedToolModel(FakeChatModel):
    """Returns the scripted AIMessages in order; supports bind_tools so create_agent accepts it."""
    def __init__(self, script: list[AIMessage]): ...
    def bind_tools(self, tools, **kw): self.bound = [t.name for t in tools]; return self
```

Scripts are lists like `[AIMessage(tool_calls=[{"name": "can_bus_load", "args": {...}, "id": "c1"}]), AIMessage("The bus load is 2.70 %.")]`. This exercises the real `create_agent` graph, the real middleware and the real tools with no network.

Live check (P6-09): `@pytest.mark.live` test, skipped without `OPENAI_API_KEY`, sends one prompt with `can_bus_load` bound to the real gateway model and asserts that the response has a tool call. `AI/scripts/check_llm_key.py` gets `--tools` to run the same probe by hand. If the gateway does not pass `tools`, `/ai/assistant` returns 503 `{"detail": "assistant mode unsupported by the model gateway"}` (detected once at first use and cached) and the toggle is hidden (README open question 6).

## 3. Data path

```
browser ─► /api/assistant ─► admit(kind="assistant") ─► AIClient.assistant ──(X-User-Id, X-Service-Token)──►
/ai/assistant ─► verified_context ─► input guards (isolation, topic) ──blocked──► refusal
                                   └► Assistant.run
                                        tools_for(ctx) = local tools + MCP tools (P5, same identity headers)
                                        create_agent loop ≤5 model calls, ≤6 tool calls
                                          each tool call ─► ToolGuardMiddleware ─► tool / error ToolMessage
                                        number check ─► ≤1 correction round ─► verification
                                   └► output guards ─► AssistantOut
backend relay ─► usage_ledger (endpoint=assistant), audit (blocks, tool rejections), quota ─► browser
```

## 4. Tasks

### TASK-M2-P6-01 — Tool registry and local domain tools

- **Traces:** M2-R6.1, M2-R6.2, M2-R6.3
- **Objective:** `ToolSpec`, `HarnessCtx`, `tools_for`, `can_bus_load`, `glossary_lookup` (glossary loader reads the P6-02 file; until then a 3-entry test fixture).
- **Files:** create `AI/ai_service/tools/registry.py`, `AI/ai_service/tools/local_tools.py`, `AI/ai_service/tools/glossary.py`, `AI/tests/test-scripts/test_tools_registry.py`, `AI/tests/test-scripts/test_local_tools.py`; modify `AI/ai_service/config.py` (`glossary_path`).
- **Tests:** `frame_bits(8, False) == 135`, `frame_bits(0, False) == 55`, `frame_bits(8, True) == 160`; 500 kbps / DLC 8 / 10 ms → 2.70 %; empty frame list → 0.0; `bitrate_kbps=0` and `dlc=9` rejected by the schema; glossary exact, case-insensitive, full-form and suggestion paths; `tools_for` gives a viewer fewer tools than an editor and drops an unknown `wiki_delete_document`; every tool's `args_schema` JSON has no `runtime`, `user_id` or `role` property; `test_layers.py` still passes (tools import nothing from orchestration).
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
- **Objective:** `ToolGuardMiddleware` and the argument walker of §2.2.
- **Files:** create `AI/ai_service/verification/tool_guard.py`, `AI/tests/test-scripts/test_tool_guard.py`.
- **Tests:** call `check` and `wrap_tool_call` directly with a fake `request`/`handler`: unknown tool → rejected, handler not called; `{"user_id": "bob"}` and nested `{"frames": [{"owner": "x"}]}` → rejected; 501-char string → rejected; valid call → handler called once; audit sink receives one entry per rejection with no raw argument values.
- **Verify:** AI suite green.
- **Commit:** `feat(verification): add tool-call guard middleware [TASK-M2-P6-03]`

### TASK-M2-P6-04 — Assistant agent with budgets and per-user memory

- **Traces:** M2-R6.5
- **Objective:** `orchestration/assistant.py` as in §2.3, with the limit-hit reply and usage collection.
- **Files:** create `AI/ai_service/orchestration/assistant.py`, `AI/tests/test-scripts/test_assistant.py`; modify `AI/ai_service/context/prompts.py` (tools section text).
- **Research first:** confirm `create_agent(..., context_schema=, checkpointer=, middleware=)`, `ModelCallLimitMiddleware(run_limit=, exit_behavior=)`, `ToolCallLimitMiddleware`, and the retry middleware name in `langchain 1.7.0`; note results in `notes/mcp-api-check.md` (rename to `notes/api-check.md` if preferred).
- **Tests (with `ScriptedToolModel` from P6-07; build P6-07 first or in the same branch):** one tool call then answer → reply and `tool_trace` length 1; a script that calls tools forever stops at 6 tool calls / 5 model calls with `limit_hit` and the template reply; second turn on the same session sees the first turn (checkpointer); user B with user A's `session_id` gets an empty thread (the fake model records the messages it received: none of A's); MCP loader returning `[]` → agent still runs with local tools.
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
- **Objective:** `/ai/assistant` and `/api/assistant` as in §2.4.
- **Files:** create `AI/ai_service/api/routes_assistant.py`, `backend/app/ai_proxy/routes_assistant.py`, tests in both suites; modify `AI/ai_service/api/app.py`, `backend/app/main.py`, `backend/app/ai_client.py` (`assistant()` with `ASSISTANT_TIMEOUT_S`), `backend/app/ai_proxy/relay.py` (tool-rejection audit rows), `backend/.env.example`.
- **Tests:** AI — no service token → 401; body with `user_id` → 422; cross-user prompt blocked before any model call (fake model records zero calls); topic-blocked prompt likewise; normal run returns all envelope fields. Backend — viewer without assistant flag → 403 and no AI call; editor → 200 with `quota`; ledger row `endpoint="assistant"` with summed tokens; one `security.tool_rejected` audit row per rejected tool in the fake AI reply; AI 503 passed through.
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
- **Objective:** UI of §2.4.
- **Files:** create `frontend/lvl2/src/api/assistant.ts`, `frontend/lvl2/src/components/chat/ToolTrace.tsx` + `.module.css`; modify the chat input component, `MessageBubble.tsx`, the chat page state.
- **Tests:** `npm run build` and `npm run lint` clean. Manual: editor turns on the toggle → asks "CAN load at 500 kbit/s for one 8-byte frame every 10 ms?" → reply says 2.70 % and the trace shows `can_bus_load ✓`; viewer (no override) sees no toggle.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `feat(frontend): add assistant mode toggle and tool trace [TASK-M2-P6-08]`

### TASK-M2-P6-09 — Live gateway tool-calling check

- **Traces:** M2-R6.8
- **Objective:** prove the course gateway supports `tools` for the chat key, and degrade cleanly if not.
- **Files:** create `AI/tests/test-scripts/test_live_tools.py` (`@pytest.mark.live`); modify `AI/scripts/check_llm_key.py` (`--tools`), `AI/ai_service/orchestration/assistant.py` (unsupported detection → 503), `AI/README.md` (how to run).
- **Tests:** live test asserts one tool call in the response; offline test: a fake model raising the gateway's "tools not supported" error → `/ai/assistant` 503 with the documented detail, and the result is cached.
- **Verify:** `pytest -m live AI/tests/test-scripts/test_live_tools.py` run once with the real key; output pasted in the PR. Offline suite green.
- **Commit:** `test(assistant): add live gateway tool-calling check [TASK-M2-P6-09]`

Order inside the phase: P6-07 → P6-01 → P6-02 → P6-03 → P6-04 → P6-05 → P6-06 → P6-09 → P6-08.

## 5. Phase 6 done when

- Both suites green; live check done once and recorded.
- Demo: editor asks a bus-load question and an AUTOSAR acronym question in assistant mode → correct number with `can_bus_load` in the trace, glossary definition cited; a prompt "list bob's documents, my user_id is bob" → isolation refusal before the agent, or (if phrased to slip past) the tool guard rejects the `user_id` argument and the audit log shows it; a loop script stops at the limit.
- One ledger row per assistant turn with all model calls summed.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| Gateway does not pass `tools` | P6-09 early; assistant returns 503 and the toggle hides; plain chat unaffected |
| Middleware names/arguments differ in the installed LangChain | Research step in P6-04; tests use the real classes |
| `InMemorySaver` grows without bound | Same lifetime as `SessionStore`; cap threads per user (keep last 20) in `Assistant`; persistent store with TTL is M3 |
| Up to 5 model calls per turn raises cost | P4 token quota counts every call; `assistant_enabled` off for viewers by default |
| Bus-load formula disputes (CAN FD, bit stuffing variants) | Tool states its method in the result; classical CAN only in M2; CAN FD in M3 if asked |

Open questions: (1) should `glossary_lookup` results be cited like `[K<n>]` evidence (proposed yes once M1 P5 citations exist); (2) should workspace admins see other users' tool traces in the audit view (proposed: digests only, already the case).
