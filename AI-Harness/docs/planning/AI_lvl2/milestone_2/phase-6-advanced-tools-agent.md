# Phase 6 — Advanced tools: agent profiles and the authoring agent (Milestone 2)

> Requirements: M2-R6.1 – M2-R6.14 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-6--advanced-tools-agent-profiles-and-the-authoring-agent)) · Level-2: CORE-06, CORE-07, CORE-08, CORE-10, AI-09 (short-term memory), AI-10, AI-12, AI-22, AI-23.1, AI-23.4, AI-23.6 · Depends on: P1, P2-02, P4-02, P4-04, P4-07, P5-06 · Effort: L

## 1. Introduction

### What this phase changes and why

The Milestone 1 question path (`/api/ask`) is a single model call: the model answers from retrieved evidence. It cannot look anything up on demand, it does arithmetic in its head, and it cannot hand the user a file. An *agent* is the model plus a harness that decides which tools exist, what they may receive, when the loop stops and how the answer is checked.

Users have different responsibilities, so they need different agents:

| Role | Responsibility in the wiki | Agent profiles |
|---|---|---|
| viewer | reads core knowledge | `knowledge_qa` |
| workspace_admin, system_admin | upload and read own documents, query core and own knowledge, request reviews; manage users (create, delete) | `knowledge_qa` (user management is a backend function, not an agent) |
| editor | writes documents and diagrams, checks them, requests reviews | `knowledge_qa`, `author`, `reviewer` (P7) |
| knowledge_curator | everything an editor does, plus gate reviews before content enters the core knowledge base | `knowledge_qa`, `author`, `review_orchestrator` (P7; the only profile that spawns subagents) |

Phase 6 makes that explicit. Every agent is described by an **`AgentProfile`** record (roles, responsibility, tools, subagents, workflow, budget), and one **`AgentFactory`** builds an agent from a profile after checking the caller's role. Phase 6 registers two profiles:

- `knowledge_qa` wraps the Phase 1 `AskPipeline` (the RAG path): every role, no tools, one model call.
- `author` is one tool-calling agent, created with LangChain v1 `create_agent`, for editors and knowledge curators. It looks up terms, computes CAN bus load, reads the caller's documents and drafts Markdown documents and diagrams.

Phase 7 adds the review profiles and the orchestrator that picks a profile for each typed message.

The `author` agent's harness parts all live in the layers built in Phase 1:

| Layer | Phase 6 part |
|---|---|
| Context | `HarnessCtx` passed as runtime context (identity, never in a tool schema); thread key `{user_id}:{session_id}` |
| Tools | `tools/registry.py` with `ToolSpec` (side effects, string limit); local tools `glossary_lookup`, `can_bus_load`, `draft_artifact`; MCP tools from Phase 5 |
| Orchestration | `orchestration/profiles.py` (`AgentProfile`, `PROFILES`, `SPAWN_ROLES`), `orchestration/factory.py` (`AgentFactory`), `orchestration/agents/` (`BaseAgent`, `KnowledgeQAAgent`, `AuthorAgent`): `create_agent` + model-call limit 5, tool-call limit 6; draft generator-verifier with at most 2 attempts |
| Verification | `verification/tool_guard.py` (profile allowlist, identity arguments, per-tool string limits, draft rules and attempt limit), `verification/drafts.py` (draft validation), `verification/output_numbers.py` (answer numbers vs calculator) |
| Operations | tool trace, usage per call (P4 meter), audit of rejected tool calls |

Two parts make the `author` agent useful for writing, not only for answering:

- **Drafts.** Editors and knowledge curators can ask for a Markdown document or a diagram (Mermaid or PlantUML). The `draft_artifact` tool only validates and returns a draft; it writes nothing.
- **Saving is a user action.** The reply shows each draft as a preview card. **Save to my workspace** uploads it through the existing `POST /api/files` path, so the file lands in the caller's workspace, follows the version rules and is not embedded until the user approves. An SVG is exported in the browser from a rendered Mermaid draft; the model never writes SVG markup.

The phase stays small on purpose: no tool has side effects, the `author` profile is one agent with no subagents, and the checkpointer is in memory. Because `AuthorAgent.run` has no HTTP dependency, the Phase 7 orchestrator calls it through the same path.

Phase 6 also closes an output-handling gap that exists today: replies are rendered without HTML sanitising. Drafts make that gap larger, so sanitising comes first (P6-12).

### Inputs

| Input | From |
|---|---|
| `RequestContext`, `verified_context`, `AskPipeline` and its input/output guards, `build_system_prompt` | P1-02, P1-04, P1-06, P1-07 |
| Isolation and topic guards as `InputGuard`s | P2-05, P3-05 |
| `admit(kind="ask")`, `authoring_enabled` per role, usage ledger | P4-02, P4-04 |
| `UsageMeter`, `run_config(ctx, name)` (usage callback, tracing metadata) | P4-04, P4-07 |
| `load_wiki_tools(ctx)` | P5-06 |
| `get_chat_model(settings)`, `FakeChatModel` | M1, `llm/fakes.py` |
| `/api/ask` route and `AIClient.rag_query`; upload service (`backend/app/files/service.py::upload`), Materials list, `RichRenderer` | M1 |

### Outputs

| Output | Used by |
|---|---|
| `orchestration/profiles.py` (`AgentProfile`, `PROFILES`, `SPAWN_ROLES`), `orchestration/factory.py` (`AgentFactory`, `ProfileDenied`), `orchestration/agents/base.py` (`BaseAgent`) | P7 (review profiles, orchestrator) |
| `POST /ai/author`; `POST /api/ask` with `mode` (`ask` default, `author`); `backend/app/ai_proxy/turns.py` (`ask_turn`, `author_turn`) | frontend, P7-18 dispatcher |
| `orchestration/agents/author.py::AuthorAgent.run(ctx, session_id, message)` | `/ai/author` |
| `tools/registry.py` (`ToolSpec`), `tools/local_tools.py`, `tools/draft.py`, glossary JSON | P5, P7 (rule tools are registered here) |
| `verification/tool_guard.py`, `verification/drafts.py`, `verification/output_numbers.py` | `author` agent |
| `documents.origin` column; `POST /api/files` accepts `origin=generated` | Materials list, audit views |
| Sanitising helper `frontend/lvl2/src/lib/sanitize.ts`, Mermaid strict mode | all rendered replies and drafts; Phase 7 report view |
| Frontend mode selector **Ask / Author**, tool trace, draft cards with save and SVG export | users |

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Who gets which agent and tools | none | `AgentProfile` registry: each profile lists its roles, responsibility, tools, subagents, workflow and budget; `AgentFactory.create(profile, ctx)` checks the role; the toolset is the profile's tools that are loaded and side-effect free | Least privilege by responsibility; one record says what an agent may do; adding a profile is adding a record | R6.1 |
| 2 | Identity in tools | n/a | `runtime: ToolRuntime[HarnessCtx]`; schema has no identity field | The model cannot pick whose data a tool reads | R6.2 |
| 3 | Domain tools | none | `glossary_lookup`, `can_bus_load`, MCP tools from Phase 5 | Exact facts and numbers instead of guesses | R6.3 |
| 4 | Tool-call checks | n/a | `ToolGuardMiddleware.wrap_tool_call`: profile allowlist, identity-like arguments, per-tool string limit, draft rules, draft attempt limit; error `ToolMessage` + audit | Checks run before the tool, and the model can correct its call | R6.4, R6.11 |
| 5 | Loop | single call | `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + `ToolCallLimitMiddleware(run_limit=6)`; checkpointer thread `{user_id}:{session_id}` | Bounded cost; memory cannot cross users | R6.5 |
| 6 | Number check | none | answer numbers vs `can_bus_load` result; one correction round; else `verification.issues` | Problems are reported, never silently rewritten | R6.6 |
| 7 | Drafts | none | `draft_artifact(kind, title, content)` in the `author` profile (editor, curator); validated; at most 2 attempts per run (generator-verifier with a hard stop); returned in `drafts[]` | The user gets a file-ready draft without the model gaining write access | R6.10, R6.11 |
| 8 | Saving | upload only | **Save to my workspace** → `POST /api/files` with `origin=generated`; `documents.origin` | One storage path, one set of version and embedding rules | R6.12 |
| 9 | SVG | none | browser export of a rendered Mermaid draft | No model-written markup reaches the page or the workspace | R6.13 |
| 10 | Rendering | `marked` → `dangerouslySetInnerHTML`, Mermaid default | DOMPurify on all Markdown HTML; Mermaid `securityLevel: 'strict'`; PlantUML as source | Document text quoted by the model cannot run script | R6.14 |
| 11 | Endpoints | `/api/ask` → `/ai/rag/query` only | `/api/ask` gains `mode`: `ask` (default, M1 behaviour) or `author` → `/ai/author`; same admission, ledger and audit for both | One entry point and one governance path for every agent | R6.7 |
| 12 | Tests | n/a | scripted tool-calling fake model; one live gateway test | Offline CI; the known gateway risk is checked early | R6.8 |
| 13 | UI | question box only | mode selector **Ask / Author**, tool trace, draft cards | The user sees what was looked up and decides what to keep | R6.9 |

### 2.1 Agent profiles, tools and the factory

An agent profile says **who** may use an agent, **what** it is responsible for, **which tools** it has, **which subagents** it may spawn, **which workflow** runs it and its **budget**. The role decides the profile; the profile decides the tools.

```python
# AI/ai_service/orchestration/profiles.py
from dataclasses import dataclass

ALL_ROLES = frozenset({"viewer", "editor", "workspace_admin", "knowledge_curator", "system_admin"})
SPAWN_ROLES = frozenset({"knowledge_curator"})      # only curators may start agents that spawn subagents


@dataclass(frozen=True)
class AgentProfile:
    name: str
    roles: frozenset[str]              # who may use it; empty = a subagent, spawned only by a parent profile
    responsibility: str                # one sentence; shown in the docs and used by the router (P7)
    tools: tuple[str, ...] = ()        # names from tools/registry.py
    subagents: tuple[str, ...] = ()    # profiles it may spawn; non-empty only for SPAWN_ROLES
    workflow: str = ""                 # factory builder key: ask_pipeline | tool_agent | single_review | review_graph | structured_call
    max_model_calls: int = 1
    max_tool_calls: int = 0


KNOWLEDGE_QA = AgentProfile(
    name="knowledge_qa", roles=ALL_ROLES,
    responsibility="Answer from the caller's own documents and the core knowledge base, with citations.",
    workflow="ask_pipeline", max_model_calls=1)

AUTHOR = AgentProfile(
    name="author", roles=frozenset({"editor", "knowledge_curator"}),
    responsibility="Draft Markdown documents and diagrams; look up terms; compute CAN bus load.",
    tools=("glossary_lookup", "can_bus_load", "draft_artifact", "wiki_whoami", "wiki_get_active_topics",
           "wiki_search_knowledge", "wiki_list_my_documents", "wiki_get_my_document"),
    workflow="tool_agent", max_model_calls=5, max_tool_calls=6)

PROFILES: dict[str, AgentProfile] = {p.name: p for p in (KNOWLEDGE_QA, AUTHOR)}     # P7-04 adds the review profiles


def validate(profiles: dict[str, AgentProfile]) -> None:
    """Fails at import time, so a wrong record never reaches a request."""
    for p in profiles.values():
        if p.subagents and not p.roles <= SPAWN_ROLES:
            raise ValueError(f"{p.name}: only {sorted(SPAWN_ROLES)} may use a profile that spawns subagents")
        for s in p.subagents:
            if profiles[s].roles:
                raise ValueError(f"{s}: a subagent profile has no user roles")
        if not p.roles <= ALL_ROLES:
            raise ValueError(f"{p.name}: unknown role")


def profiles_for(role: str) -> list[AgentProfile]:
    return [p for p in PROFILES.values() if role in p.roles]
```

```python
# AI/ai_service/tools/registry.py
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    read_only: bool = True          # False = has side effects; never given to a model
    expose_to_llm: bool = True      # False = called by code only (P7 rule checks)
    max_arg_chars: int = 500        # longest string argument the guard accepts


@dataclass(frozen=True)
class HarnessCtx:                   # runtime context of the agent; never part of a tool schema
    user_id: str
    role: str
    request_id: str
    session_id: str


SPECS: dict[str, ToolSpec] = {
    "glossary_lookup":        ToolSpec("glossary_lookup"),
    "can_bus_load":           ToolSpec("can_bus_load"),
    "draft_artifact":         ToolSpec("draft_artifact", max_arg_chars=20_000),
    "wiki_whoami":            ToolSpec("wiki_whoami"),
    "wiki_list_my_documents": ToolSpec("wiki_list_my_documents"),
    "wiki_get_my_document":   ToolSpec("wiki_get_my_document"),
    "wiki_get_active_topics": ToolSpec("wiki_get_active_topics"),
    "wiki_search_knowledge":  ToolSpec("wiki_search_knowledge"),     # from MCP (P5-05), present only if loaded
}


def tools_for(profile, available: list) -> list:
    """The profile's tools that are loaded, known and safe to give to a model. Unknown names are dropped."""
    return [t for t in available
            if t.name in profile.tools and (s := SPECS.get(t.name)) and s.read_only and s.expose_to_llm]
```

```python
# AI/ai_service/orchestration/agents/base.py
from abc import ABC, abstractmethod


class BaseAgent(ABC):
    """Template Method: every agent checks access, runs its workflow and reports usage the same way."""

    def __init__(self, profile: AgentProfile, ctx: RequestContext, deps):
        self.profile, self.ctx, self.deps = profile, ctx, deps
        self.meter = UsageMeter()

    async def run(self, ctx: RequestContext, request):
        if ctx.role not in self.profile.roles and self.profile.roles:
            raise ProfileDenied(f"role {ctx.role} may not use {self.profile.name}")
        with step("orchestration", self.profile.name, ctx.request_id):
            return await self.execute(request)

    @abstractmethod
    async def execute(self, request): ...

    def usage(self) -> dict:
        return self.meter.as_dict()
```

```python
# AI/ai_service/orchestration/factory.py
class ProfileDenied(PermissionError):
    pass


class AgentFactory:
    """Factory: builds an agent from a profile name after checking the caller's role."""

    def __init__(self, deps):
        self.deps = deps
        self._builders: dict[str, Callable] = {"ask_pipeline": KnowledgeQAAgent, "tool_agent": AuthorAgent}

    def register(self, workflow: str, builder: Callable) -> None:      # P7-04, P7-09, P7-10 add builders
        self._builders[workflow] = builder

    def create(self, profile_name: str, ctx: RequestContext) -> BaseAgent:
        profile = PROFILES[profile_name]
        if ctx.role not in profile.roles:
            raise ProfileDenied(f"role {ctx.role} may not use {profile_name}")
        if profile.subagents and ctx.role not in SPAWN_ROLES:
            raise ProfileDenied("only knowledge curators may start agents that spawn subagents")
        return self._builders[profile.workflow](profile, ctx, self.deps, self)

    def create_subagent(self, parent: BaseAgent, name: str) -> BaseAgent:
        if name not in parent.profile.subagents:
            raise ProfileDenied(f"{parent.profile.name} may not spawn {name}")
        child = PROFILES[name]
        return self._builders[child.workflow](child, parent.ctx, self.deps, self)
```

`KnowledgeQAAgent` adapts the Phase 1 `AskPipeline` to `BaseAgent` (no logic of its own). The API routes ask the factory for an agent and map `ProfileDenied` to 403. Admins and viewers get `knowledge_qa` only: they have no tools. That matches their responsibility (reading and querying); managing users stays a backend function behind `require_roles(*ADMIN_ROLES)`.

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
- **Generator-verifier with a hard stop** (course lesson *Advanced Multi-Agent Orchestration*, step 8): the model generates, `draft_issues` evaluates, and a rejected draft goes back to the model with the reasons. At most `MAX_DRAFT_ATTEMPTS = 2` `draft_artifact` calls are accepted per run; a third call is rejected with "draft attempt limit reached", and the reply returns without a draft and with the last reasons in `verification.issues`.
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
    def __init__(self, allowed: dict[str, int], audit):         # the profile's tools: name -> max_arg_chars
        self.allowed, self.audit = allowed, audit
        self.draft_attempts = 0                                  # one middleware instance per run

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
            self.draft_attempts += 1
            if self.draft_attempts > MAX_DRAFT_ATTEMPTS:
                return "draft attempt limit reached"
            issues = draft_issues(args.get("kind", ""), args.get("title", ""), args.get("content", ""))
            if issues:
                return "draft is not valid: " + "; ".join(issues)
        return None
```

Numeric bounds come from the Pydantic schemas (`Field(ge=…, le=…)`); a `ValidationError` inside the tool node is caught by the guard's `wrap_tool_call` (around `handler(request)`) and turned into the same error `ToolMessage` rather than crashing the run. The model gets the rejection text and may retry within the tool-call limit.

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

Flow in `orchestration/agents/author.py`: run the agent → collect `can_bus_load` results from the `ToolMessage`s → `check_bus_load`. If issues: send one more user turn "Your answer's numbers do not match the calculator result {expected} %. Correct the answer using that value." on the same thread (counts against the model-call limit). If issues remain, return the reply with `verification = {"ok": false, "issues": [...]}`; the UI shows a warning line. Never edit the model's text.

### 2.4 The `author` agent (Orchestration)

```python
# AI/ai_service/orchestration/agents/author.py
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langgraph.checkpoint.memory import InMemorySaver

CHECKPOINTER = InMemorySaver()           # process memory, like SessionStore; persistent store is M3


class AuthorAgent(BaseAgent):
    """author profile: one tool-calling agent, no subagents, budgets from the profile."""

    def __init__(self, profile, ctx, deps, factory=None):
        super().__init__(profile, ctx, deps)
        self.load_mcp = deps.load_mcp                                         # load_wiki_tools (P5-06)

    async def execute(self, request: AuthorRequest) -> AuthorResult:
        available = LOCAL_TOOLS + await self.load_mcp(self.ctx, self.deps.settings)   # LOCAL_TOOLS includes draft_artifact
        tools = tools_for(self.profile, available)
        agent = create_agent(
            model=self.deps.model, tools=tools, system_prompt=self.prompt(tools),
            context_schema=HarnessCtx, checkpointer=CHECKPOINTER,
            middleware=[
                ToolGuardMiddleware({t.name: SPECS[t.name].max_arg_chars for t in tools}, audit=self.audit_sink()),
                ModelCallLimitMiddleware(run_limit=self.profile.max_model_calls, exit_behavior="end"),
                ToolCallLimitMiddleware(run_limit=self.profile.max_tool_calls, exit_behavior="end"),
            ])
        ctx, sid = self.ctx, request.session_id
        config = {"configurable": {"thread_id": f"{ctx.user_id}:{sid}"}, **run_config(ctx, "author", sid)}
        state = await agent.ainvoke({"messages": [{"role": "user", "content": request.message}]},
                                    config=config, context=HarnessCtx(ctx.user_id, ctx.role, ctx.request_id, sid))
        return self.finish(state)        # reply, tool_trace, drafts, usage, limit_hit, verification
```

- The agent is built by `AgentFactory.create("author", ctx)`, so a viewer or an admin never reaches it (403). `run` takes only the verified context and the request; the system prompt is built inside from the context and the profile's tools. It imports nothing from `api/` or FastAPI, so `/ai/author` is one caller among possible others (R6.5).
- The thread id is built from `ctx.user_id`, so a session id copied from another user opens an empty thread of the caller, never the other user's history (R6.5). The `session_id` itself is created by the AI service as in M1 (`uuid4`), not by the client, when absent.
- When a limit middleware ends the run, `finish` sets `limit_hit="model_calls"|"tool_calls"` and, if the last message is not a final answer, replies: "I stopped after the maximum number of steps for one question. Here is what I found so far: …" (the last tool results, summarised by template, no extra model call). Drafts accepted before the limit are still returned.
- The system prompt is `build_system_prompt(ctx, sections=[base, user, scope, topic, tools])` (P1-04). The tools section lists only the tools this caller has, and says: use `can_bus_load` for any bus-load number; use `glossary_lookup` before defining an acronym; when the user asks for a document or diagram, call `draft_artifact` once with the full content instead of pasting it into the reply; never ask for or pass a user id.
- Usage: `run_config(ctx, …)` (P4-07) adds the `UsageMetadataCallbackHandler` and LangSmith metadata; `usage.llm_calls` and `usage.tool_calls` come from the state's messages and feed the P4 `UsageMeter`.
- Middleware class names and arguments are checked against the installed `langchain==1.7.0` in P6-04 before coding (`ToolCallLimitMiddleware(run_limit=, exit_behavior=)`, `ModelCallLimitMiddleware(run_limit=, exit_behavior=)`, `ToolRuntime.tool_call_id`); record the result in the P5-01 API note.

### 2.5 Endpoints and UI

AI service:

```python
# AI/ai_service/api/routes_author.py
class AuthorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)

@router.post("/ai/author", dependencies=[Depends(require_service_token)])
async def author(body: AuthorIn, ctx: RequestContext = Depends(verified_context),
                 factory: AgentFactory = Depends(get_factory)) -> AuthorOut:
    try:
        agent = factory.create("author", ctx)                  # viewer and admins → 403
    except ProfileDenied as exc:
        raise HTTPException(403, str(exc)) from exc
    verdict = run_input_guards(ctx, body.message)              # same P2/P3 guards as the knowledge path, before any model call
    if verdict:
        return AuthorOut.blocked(ctx, body.session_id, verdict)
    result = await agent.run(ctx, AuthorRequest(body.session_id or new_session_id(), body.message))
    result = run_output_guards(ctx, result)                    # P2 source/scope check on the final text
    return AuthorOut.from_result(result)
```

`AuthorOut = {session_id, reply, request_id, tool_trace: [{tool, args_digest, ok, error, ms}], drafts: [{draft_id, kind, title, filename, content}], usage, guard, verification, limit_hit}`. Tool arguments are not echoed raw in the trace (digest only), matching the P5 audit rule; draft content travels only in `drafts`.

Backend:

- `POST /api/ask` (M1 route, `app/ai_proxy/routes_ask.py`) gains an optional `mode`: `ask` (default; the M1 behaviour) or `author`. The bodies of both paths move into `app/ai_proxy/turns.py`: `ask_turn` (P1) and `author_turn`. `author_turn`: `require_authoring(limits)` (P4) → `AIClient.author(...)` → shared `relay.finish(...)` (ledger row `endpoint="author"`, audit rows for guard blocks and `security.tool_rejected`). The route admits once (`admit(db, user, "ask", len(question))`) and returns the C14 shape with one part; top-level `answer` holds the reply and `sources` is empty for an author part. Timeout for the AI call: `AUTHOR_TIMEOUT_S=90` (several model calls). The ledger row stores no draft content. Phase 7B adds `mode="auto"` (the router).
- Saving a draft (P6-11): `POST /api/files` gets an optional form field `origin` (`upload` default, or `generated`). With `origin=generated` only `editor` and `knowledge_curator` may upload (`Forbidden("only editors and knowledge curators can save generated drafts")`); everything else is the existing upload: same size limit, allowed extensions, version rule and `status="uploaded"`. `db.py::init_db` adds `documents.origin TEXT NOT NULL DEFAULT 'upload'` with the existing `ALTER TABLE` pattern; `DocumentOut` gains `origin`.

```python
# backend/app/files/service.py (sketch)
DRAFT_SAVER_ROLES = {"editor", "knowledge_curator"}     # the roles of the author profile
ORIGINS = {"upload", "generated"}

def upload(conn, root, owner, filename, data, max_bytes=DEFAULT_MAX_BYTES, origin="upload"):
    if origin not in ORIGINS:
        raise BadRequest(f"origin must be one of {sorted(ORIGINS)}")
    if origin == "generated" and owner["role"] not in DRAFT_SAVER_ROLES:
        raise Forbidden("only editors and knowledge curators can save generated drafts")
    ...  # existing checks and storage; insert origin
```

Frontend (`frontend/lvl2`):

- `src/api/ask.ts` — `ask(question, { mode, sessionId })` with the C14 reply type; `src/api/files.ts` — `uploadFile(file, { origin })`.
- The prompt panel gets a mode selector **Ask | Author**; **Author** is shown only for editors and knowledge curators when `/api/me/limits` says `authoring_enabled` (P4-06). The choice is kept per session in component state. Phase 7B (P7-20) adds **Auto**.
- `MessageBubble` shows, under an author reply, a compact list "Looked up: glossary_lookup ✓, can_bus_load ✓, wiki_list_my_documents ✗ (rejected)" and, when `verification.ok` is false, a warning line with the issue text. `limit_hit` shows "Stopped at the step limit".
- `DraftCard` (one per draft): title, kind, file name, a preview (Markdown and Mermaid rendered through §2.6; PlantUML as source), and buttons **Save to my workspace** and, for a Mermaid draft that rendered, **Save as SVG**. Save builds a `File` from `draft.content` (or from the sanitised SVG string) and calls `uploadFile(file, { origin: "generated" })`, then shows the saved file name and version from the response. A 409/422 from the backend is shown as is. The card is labelled "Generated draft".
- The Materials list shows "generated" next to files with `origin === "generated"`.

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

Live check (P6-09): `@pytest.mark.live` test, skipped without `OPENAI_API_KEY`, sends one prompt with `can_bus_load` bound to the real gateway model and asserts that the response has a tool call. `AI/scripts/check_llm_key.py` gets `--tools` to run the same probe by hand. If the gateway does not pass `tools`, `/ai/author` returns 503 `{"detail": "authoring unsupported by the model gateway"}` (detected once at first use and cached) and the **Author** mode is hidden (README open question 6).

## 3. Data path

```
browser ─► /api/ask {mode: "author"} ─► admit(kind="ask") ─► require_authoring ─► AIClient.author ──(X-User-Id, X-Service-Token)──►
/ai/author ─► verified_context ─► AgentFactory.create("author", ctx) ──viewer/admin──► 403
                                 ─► input guards (isolation, topic) ──blocked──► refusal
                                 └► AuthorAgent.run(ctx, request)
                                      tools_for(author profile) = local tools + MCP tools (P5, same identity headers)
                                      create_agent loop ≤5 model calls, ≤6 tool calls
                                        each tool call ─► ToolGuardMiddleware (profile allowlist, identity, limits,
                                                          draft rules, ≤2 draft attempts) ─► tool / error ToolMessage
                                      number check ─► ≤1 correction round ─► verification
                                      drafts[] ◄─ accepted draft_artifact calls
                                 └► output guards ─► AuthorOut
backend relay ─► usage_ledger (endpoint=author), audit (blocks, tool rejections), quota ─► browser (C14, one part)
browser (user clicks Save) ─► POST /api/files (origin=generated) ─► role check ─► workspace file, status uploaded
```

## 4. Tasks

### TASK-M2-P6-01 — Agent profiles, factory, tool registry and local domain tools

- **Traces:** M2-R6.1, M2-R6.2, M2-R6.3
- **Objective:** `AgentProfile`, `PROFILES` (`knowledge_qa`, `author`), `SPAWN_ROLES`, `validate`, `profiles_for`; `BaseAgent`, `AgentFactory`, `ProfileDenied`, `KnowledgeQAAgent` (adapter over `AskPipeline`); `ToolSpec`, `HarnessCtx`, `tools_for`; `can_bus_load`, `glossary_lookup` (glossary loader reads the P6-02 file; until then a 3-entry test fixture).
- **Files:** create `AI/ai_service/orchestration/profiles.py`, `AI/ai_service/orchestration/factory.py`, `AI/ai_service/orchestration/agents/__init__.py`, `agents/base.py`, `agents/knowledge_qa.py`, `AI/ai_service/tools/registry.py`, `AI/ai_service/tools/local_tools.py`, `AI/ai_service/tools/glossary.py`, `AI/tests/test-scripts/test_profiles.py`, `AI/tests/test-scripts/test_tools_registry.py`, `AI/tests/test-scripts/test_local_tools.py`; modify `AI/ai_service/config.py` (`glossary_path`), `AI/ai_service/api/routes_rag.py` (get the agent from the factory).
- **Tests:** `frame_bits(8, False) == 135`, `frame_bits(0, False) == 55`, `frame_bits(8, True) == 160`; 500 kbps / DLC 8 / 10 ms → 2.70 %; empty frame list → 0.0; `bitrate_kbps=0` and `dlc=9` rejected by the schema; glossary exact, case-insensitive, full-form and suggestion paths; `profiles_for` per role matches the requirements table (viewer and both admins: `knowledge_qa` only; editor and curator: `knowledge_qa`, `author`); `factory.create("author", viewer_ctx)` and `(…, workspace_admin_ctx)` → `ProfileDenied`; `validate` fails for a test profile with subagents and role `editor`, and for an unknown role; `tools_for(AUTHOR, …)` drops an unknown `wiki_delete_document` and a spec with `read_only=False`; `tools_for(KNOWLEDGE_QA, …)` is empty; every tool's `args_schema` JSON has no `runtime`, `user_id` or `role` property; `/ai/rag/query` still answers through `KnowledgeQAAgent` (existing tests green); `test_layers.py` still passes (tools import nothing from orchestration or verification).
- **Verify:** AI suite green.
- **Commit:** `feat(orchestration): add agent profiles, factory and domain tools [TASK-M2-P6-01]`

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
- **Tests:** call `check` and `wrap_tool_call` directly with a fake `request`/`handler`: a tool outside the profile → rejected, handler not called; `{"user_id": "bob"}` and nested `{"frames": [{"owner": "x"}]}` → rejected; a 501-character `term` for `glossary_lookup` → rejected; a 20,000-character draft `content` accepted, 20,001 rejected; a third `draft_artifact` call in one run → "draft attempt limit reached"; a tool raising `ValidationError` → error `ToolMessage`, no exception; valid call → handler called once; audit sink receives one entry per rejection with no raw argument values.
- **Verify:** AI suite green.
- **Commit:** `feat(verification): add tool-call guard middleware [TASK-M2-P6-03]`

### TASK-M2-P6-04 — `author` agent with budgets and per-user memory

- **Traces:** M2-R6.5
- **Objective:** `orchestration/agents/author.py` as in §2.4, registered in the factory as `tool_agent`, with the limit-hit reply, usage collection and a `run` that needs no HTTP layer.
- **Files:** create `AI/ai_service/orchestration/agents/author.py`, `AI/tests/test-scripts/test_author_agent.py`; modify `AI/ai_service/orchestration/factory.py`, `AI/ai_service/context/prompts.py` (tools section built from the profile's tool list).
- **Research first:** confirm `create_agent(..., context_schema=, checkpointer=, middleware=)`, `ModelCallLimitMiddleware(run_limit=, exit_behavior=)`, `ToolCallLimitMiddleware(run_limit=, exit_behavior=)` and the accepted `exit_behavior` values, and `ToolRuntime.tool_call_id` in `langchain 1.7.0`; note results in `notes/api-check.md`.
- **Tests (with `ScriptedToolModel` from P6-07; build P6-07 first or in the same branch):** one tool call then answer → reply and `tool_trace` length 1; a script that calls tools forever stops at 6 tool calls / 5 model calls (the profile's budget) with `limit_hit` and the template reply; second turn on the same session sees the first turn (checkpointer); user B with user A's `session_id` gets an empty thread (the fake model records the messages it received: none of A's); MCP loader returning `[]` → agent still runs with local tools; the tools section of the prompt lists only the profile's tools; `AuthorAgent.run` is called directly in a test with no FastAPI app.
- **Verify:** AI suite green.
- **Commit:** `feat(orchestration): add tool-calling author agent [TASK-M2-P6-04]`

### TASK-M2-P6-05 — Numeric output verification with one correction round

- **Traces:** M2-R6.6
- **Objective:** `check_bus_load` and its use in `AuthorAgent.finish`.
- **Files:** create `AI/ai_service/verification/output_numbers.py`, `AI/tests/test-scripts/test_output_numbers.py`; modify `AI/ai_service/orchestration/agents/author.py`.
- **Tests:** unit — `"2.70 %"`, `"2,7%"` match 2.70; `"3 %"` mismatch; no tool result → no issues; no percentage in reply → issue. Agent — scripted answer correct first time → `verification.ok`; wrong then corrected → ok and two final-answer model calls; wrong twice → `ok: false`, issue text present, reply text unchanged from the model.
- **Verify:** AI suite green.
- **Commit:** `feat(verification): check author numbers against tools [TASK-M2-P6-05]`

### TASK-M2-P6-06 — Author endpoint and `/api/ask` modes

- **Traces:** M2-R6.7
- **Objective:** `/ai/author`; `/api/ask` with `mode` (`ask` default, `author`); `turns.py` (`ask_turn`, `author_turn`); C14 reply with one part (§2.5).
- **Files:** create `AI/ai_service/api/routes_author.py`, `backend/app/ai_proxy/turns.py`, tests in both suites; modify `AI/ai_service/api/app.py`, `backend/app/ai_proxy/routes_ask.py`, `backend/app/ai_client.py` (`author()` with `AUTHOR_TIMEOUT_S`), `backend/app/ai_proxy/relay.py` (tool-rejection audit rows), `backend/.env.example`.
- **Tests:** AI — no service token → 401; body with `user_id` → 422; viewer and workspace_admin → 403 (factory); cross-user prompt blocked before any model call (fake model records zero calls); topic-blocked prompt likewise; normal run returns all envelope fields, `drafts == []` without a draft. Backend — existing `/api/ask` tests pass unchanged (no `mode` → `ask`); viewer with `mode="author"` → part `denied` with 403 and no AI call; editor with authoring disabled → part `denied`; editor → 200 with `quota`, one part, top-level `answer` = reply; ledger row `endpoint="author"` with summed tokens and no draft text; one `security.tool_rejected` audit row per allowlist/identity rejection in the fake AI reply, none for a draft-rule rejection; AI 503 passed through as an `error` part.
- **Verify:** both suites green; `test_isolation.py` still green (backend imports no LangChain).
- **Commit:** `feat(author): add author endpoint and /api/ask modes [TASK-M2-P6-06]`

### TASK-M2-P6-07 — Scripted tool-calling fake model

- **Traces:** M2-R6.8
- **Objective:** `ScriptedToolModel` usable by `create_agent` offline.
- **Files:** modify `AI/ai_service/llm/fakes.py`; create `AI/tests/test-scripts/test_fakes_scripted.py`.
- **Tests:** `bind_tools` records names and returns a model; scripted messages returned in order; running out of script raises a clear `AssertionError("script exhausted")`; `usage_metadata` set on each message so P4 metering is exercised.
- **Verify:** AI suite green.
- **Commit:** `test(llm): add scripted tool-calling fake model [TASK-M2-P6-07]`

### TASK-M2-P6-08 — Frontend mode selector and tool trace

- **Traces:** M2-R6.9
- **Objective:** **Ask / Author** selector and trace of §2.5.
- **Files:** create `frontend/lvl2/src/components/chat/ToolTrace.tsx` + `.module.css`; modify `frontend/lvl2/src/api/ask.ts` (`mode`, C14 types), `frontend/lvl2/src/context/ChatContext.tsx`, the prompt panel component, `MessageBubble.tsx`.
- **Tests:** `npm run build` and `npm run lint` clean. Manual: editor selects **Author** → asks "CAN load at 500 kbit/s for one 8-byte frame every 10 ms?" → reply says 2.70 % and the trace shows `can_bus_load ✓`; in **Ask** mode the same editor gets a cited answer as in Milestone 1; viewer and workspace admin see no selector.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `feat(frontend): add ask/author mode selector and tool trace [TASK-M2-P6-08]`

### TASK-M2-P6-09 — Live gateway tool-calling check

- **Traces:** M2-R6.8
- **Objective:** prove the model gateway supports `tools` for the chat key, and degrade cleanly if not.
- **Files:** create `AI/tests/test-scripts/test_live_tools.py` (`@pytest.mark.live`); modify `AI/scripts/check_llm_key.py` (`--tools`), `AI/ai_service/orchestration/agents/author.py` (unsupported detection → 503), `AI/README.md` (how to run).
- **Tests:** live test asserts one tool call in the response; offline test: a fake model raising the gateway's "tools not supported" error → `/ai/author` 503 with the documented detail, and the result is cached.
- **Verify:** `pytest -m live AI/tests/test-scripts/test_live_tools.py` run once with the real key; output pasted in the PR. Offline suite green.
- **Commit:** `test(author): add live gateway tool-calling check [TASK-M2-P6-09]`

### TASK-M2-P6-10 — Draft tool and draft validation

- **Traces:** M2-R6.10, M2-R6.11
- **Objective:** `draft_artifact`, `safe_filename`, `as_markdown` (§2.2); `draft_issues`, the attempt limit and their use in the guard (§2.3); `AuthorAgent.finish` builds `drafts[]`.
- **Files:** create `AI/ai_service/tools/draft.py`, `AI/ai_service/verification/drafts.py`, `AI/tests/test-scripts/test_drafts.py`; modify `AI/ai_service/tools/local_tools.py` (`LOCAL_TOOLS`), `AI/ai_service/verification/tool_guard.py`, `AI/ai_service/orchestration/agents/author.py`, `AI/ai_service/context/prompts.py` (draft line in the tools section).
- **Tests:** `safe_filename("NvM Read/Write flow!") == "nvm-read-write-flow.md"`; empty title → `draft.md`; `as_markdown("mermaid", …)` gives one fenced block; `draft_issues` per rule (Mermaid starting with `<svg`, PlantUML without `@enduml`, fenced diagram source, `<script>`, `javascript:`, 20,001 characters); agent — scripted invalid draft then corrected draft → one entry in `drafts[]`, two tool calls, first marked rejected in the trace; three invalid drafts → no draft, the third call rejected by the attempt limit, `verification.issues` set (hard stop); viewer and workspace_admin cannot create the `author` agent at all (factory); the AI service writes no file (tmp directory unchanged).
- **Verify:** AI suite green.
- **Commit:** `feat(tools): add draft tool with validation [TASK-M2-P6-10]`

### TASK-M2-P6-11 — Save generated drafts to the workspace

- **Traces:** M2-R6.12
- **Objective:** `documents.origin`, `origin` form field on `POST /api/files`, role rule for `origin=generated` (§2.5).
- **Files:** modify `backend/app/db.py` (column migration), `backend/app/files/service.py`, `backend/app/files/routes.py`, `backend/app/files/repo.py`, `backend/app/files/schemas.py` (`DocumentOut.origin`); tests in `backend/tests/test_files_service.py`, `backend/tests/test_files_api.py`, `backend/tests/test_db.py`.
- **Tests:** existing upload tests unchanged (`origin` defaults to `upload`); editor and knowledge_curator save with `origin=generated` → 201, `origin` returned, `status="uploaded"`, no embedding call; viewer → 403 (existing rule); workspace_admin and system_admin with `origin=generated` → 403 (their normal uploads still work); unknown origin → 422/400; migration on an existing database adds the column once.
- **Verify:** backend suite green.
- **Commit:** `feat(files): record origin and allow saving generated drafts [TASK-M2-P6-11]`

### TASK-M2-P6-12 — Sanitise rendered replies and diagrams

- **Traces:** M2-R6.14
- **Objective:** §2.6 applied to every rendered reply (knowledge answers and author replies).
- **Files:** create `frontend/lvl2/src/lib/sanitize.ts`; modify `frontend/lvl2/src/components/chat/RichRenderer.tsx`, `frontend/lvl2/package.json` (`dompurify`).
- **Tests:** if the frontend has a unit-test runner, a test that `sanitizeHtml('<img src=x onerror=alert(1)>')` keeps no `onerror` and `sanitizeSvg` drops `<script>`; otherwise the same checks as a documented manual step. `npm run build` and `npm run lint` clean. Manual: an answer quoting `<img src=x onerror=alert(1)>` shows no alert; Mermaid diagrams still render.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `fix(frontend): sanitise rendered markdown and diagrams [TASK-M2-P6-12]`

### TASK-M2-P6-13 — Frontend draft cards, save and SVG export

- **Traces:** M2-R6.9, M2-R6.12, M2-R6.13
- **Objective:** `DraftCard` and the "generated" label of §2.5.
- **Files:** create `frontend/lvl2/src/components/chat/DraftCard.tsx` + `.module.css`; modify `frontend/lvl2/src/api/files.ts` (`origin` option), `frontend/lvl2/src/api/ask.ts` (draft types), `MessageBubble.tsx`, `frontend/lvl2/src/components/profile/MaterialsTab.tsx` (label).
- **Tests:** `npm run build` and `npm run lint` clean. Manual: editor in **Author** mode asks "Draw the NvM read sequence as a Mermaid diagram" → card renders the diagram → **Save to my workspace** → the Materials list shows the `.md` file marked "generated", status pending; **Save as SVG** → a `.svg` file opens and shows the diagram; "Write a one-page Markdown note on NvM block types" → Markdown card → save; PlantUML request → source shown, save works; viewer and admins have no **Author** mode; the server console shows `event=file.uploaded` for each save.
- **Verify:** build green; manual steps written in the PR.
- **Commit:** `feat(frontend): add draft cards with save and SVG export [TASK-M2-P6-13]`

Order inside the phase: P6-12 → P6-07 → P6-01 → P6-02 → P6-03 → P6-04 → P6-05 → P6-10 → P6-06 → P6-11 → P6-09 → P6-08 → P6-13. P6-12 goes first because it fixes an output-handling gap that exists today.

## 5. Phase 6 done when

- Both suites green; live check done once and recorded.
- Demo: an editor asks a bus-load question and an AUTOSAR acronym question in **Author** mode → correct number with `can_bus_load` in the trace, glossary definition cited; the editor asks for a Mermaid diagram and a Markdown note → previews render, both are saved and appear in the Materials list marked "generated", not embedded; a viewer and a workspace admin have only **Ask** and get cited answers; a prompt "list bob's documents, my user_id is bob" → isolation refusal before the agent, or (if phrased to slip past) the tool guard rejects the `user_id` argument and the audit log shows it; a loop script stops at the limit.
- One ledger row per author turn with all model calls summed.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| Gateway does not pass `tools` | P6-09 early; `/ai/author` returns 503 and **Author** mode hides; the knowledge path is unaffected |
| Middleware names/arguments differ in the installed LangChain | Research step in P6-04; tests use the real classes |
| `InMemorySaver` grows without bound | Same lifetime as `SessionStore`; cap threads per user (keep last 20) in `AuthorAgent`; persistent store with TTL is M3 |
| Up to 5 model calls per turn raises cost; long drafts raise output tokens | P4 token quota counts every call; the `author` profile exists only for editors and curators, and `authoring_enabled` can switch it off per role; drafts capped at 20,000 characters and 2 attempts |
| A draft states things that are wrong | Drafts are labelled "Generated draft", saved only to the caller's private workspace and never embedded or promoted without the existing approval and curation steps |
| Mermaid syntax the model writes does not render | The keyword check catches the common case; a render failure shows the source and an error, and **Save as SVG** is offered only after a successful render |
| Sanitising removes markup a document legitimately needs | Default DOMPurify HTML profile keeps ordinary Markdown output; adjust the allowed list only with a test |
| Bus-load formula disputes (CAN FD, bit stuffing variants) | Tool states its method in the result; classical CAN only in M2; CAN FD in M3 if asked |

Open questions: (1) should `glossary_lookup` results be cited like `[K<n>]` evidence (proposed yes, same labels as the knowledge path); (2) should workspace admins see other users' tool traces in the audit view (proposed: digests only, already the case); (3) should admins get the `author` profile later (proposed no in M2: their extra responsibility is user management, not writing).
