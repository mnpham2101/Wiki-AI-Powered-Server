# Milestone 2 — Harness Improvements (AI Harness Level 2)

Requirements: [`requirements/5. requirements_M2_harness_improvements.md`](../../../requirements/5.%20requirements_M2_harness_improvements.md) (IDs `M2-R<goal>.<n>`)
Base: the code in `AI-Harness/AI/` and `AI-Harness/backend/` built from the [Milestone 1 plans](../milestone_1/README.md) (all phases P0–P6 are complete; see the [Milestone 1 report](../../../reports/Milestone1-report.md)).
Planning style: the [Milestone 1](../milestone_1/README.md) plans (introduction, decisions, contracts, risks) and their task format (objective, files, steps, code, tests, verify, commit).

Summary page (artifact): [`M2 harness improvement plan.html`](M2%20harness%20improvement%20plan.html). It predates the agent-profile and `/api/ask` consolidation; where it differs, this README and the phase plans are current.

## Why this milestone

The project aims to be one controlled, curated knowledge platform with an AI harness that can be shipped on its own. [Project Goals and Comparison](../../../requirements/0.%20project_goals_and_comparison.md) sets out those goals and how they differ from existing products; the [project README](../../../../../README.md#objective) summarises them. Milestone 2 moves the harness toward them: a separable five-layer AI service, private workspaces, admin-controlled topics, limits and accountability, agents defined by role and responsibility, and agent-assisted review of documents before they reach the core knowledge base.

## The plan in one paragraph

Milestone 2 makes six small improvements and one larger one, in this order: (1) reorganise the AI service into **5 harness layers** with no behaviour change, and retire the unused plain chat path so the Milestone 1 **`/api/ask` → `/ai/rag/query`** path is the one question path that every later guard, limit, ledger row and route applies to; (2) a guardrail so **no user can query another user's workspace**; (3) a guardrail so the server **answers only the topics an admin switches on** (for example embedded engineering or AUTOSAR); (4) **per-user limits** with a usage ledger and tracing; (5) a **FastMCP server** on the backend with the **LangChain MCP adapter** in the AI service; (6) **agent profiles and an authoring agent**: every agent is an `AgentProfile` (roles, responsibility, tools, subagents, workflow, budgets) built by one `AgentFactory`, and editors and curators get an `author` agent with domain tools and a draft tool for diagrams and Markdown documents they can save to their workspace; (7) an **agent review of documents against ASPICE** (an SWE.1 checklist in M2): editors run a single-agent `reviewer`, curators run a multi-agent `review_orchestrator` (classifier, evidence, content and verifier subagents in a LangGraph fan-out) that verifies every finding against quotes; everything specific to the standard sits in a `ReviewType` record, so later standards are added as data; plus a **rules-only orchestrator** on `/api/ask` that sends each typed message to the ask, author or review route. Spawning subagents, and running two tasks from one message, are curator privileges. Each goal needs no new infrastructure (SQLite, three processes and `X-User-Id` stay), each one plugs into a layer created in Goal 1, and each one is demoable on its own. 75 tasks in total.

## The seven goals

| # | Goal | Plan | Main layer | Technique | Tasks | Effort | Why it is easy to apply |
|---|---|---|---|---|---|---|---|
| 1 | 5-layer refactor | [phase-1-five-layer-refactor.md](phase-1-five-layer-refactor.md) | all | Harness layers and import rules; one question path | 9 | S | Moves existing code into packages and deletes an unused path; tests already cover the behaviour |
| 2 | Workspace isolation guardrail | [phase-2-workspace-isolation-guardrail.md](phase-2-workspace-isolation-guardrail.md) | Verification, Context | Identity from the session, input guard, audit | 8 | S | Regex guard + one header + one table; the backend already knows every user |
| 3 | Topic guardrail, admin-switchable | [phase-3-topic-guardrail.md](phase-3-topic-guardrail.md) | Verification, Context | Deterministic guard, structured-output judge | 9 | M | Keyword stage needs no model; the admin switch is one SQLite table and one cached GET |
| 4 | User limits, usage and tracing | [phase-4-user-limits-and-usage.md](phase-4-user-limits-and-usage.md) | Operations, Verification | Budgets, cost attribution, tracing | 7 | S | In-memory limiter and SQLite ledger; usage numbers already come back in every OpenAI response |
| 5 | MCP server + LangChain adapter | [phase-5-mcp-server-and-adapter.md](phase-5-mcp-server-and-adapter.md) | Tools | MCP server and adapter | 8 | M | Tools are thin wrappers over existing backend services; the official SDK and adapter give the pattern |
| 6 | Agent profiles and the authoring agent | [phase-6-advanced-tools-agent.md](phase-6-advanced-tools-agent.md) | Tools, Orchestration, Verification | `AgentProfile` registry + `AgentFactory`, `create_agent` with limit middleware, tool-call guards, safe rendering | 13 | L | `create_agent` and its built-in limit middleware are installed (LangChain 1.7); tools reuse Goal 5; saving drafts reuses the existing upload |
| 7 | Agent review of documents (ASPICE) and the orchestrator | [phase-7-document-review-orchestration.md](phase-7-document-review-orchestration.md) | Orchestration, Verification, Context | 7A: review profiles from the factory; LangGraph `StateGraph`, `Send` fan-out, `operator.add` merge, verifier subagent, bounded retry; `ReviewType` registry; 7B: rules-only routing, curator-only spawning, ordered dispatch on `/api/ask` | 21 | L + M | `StateGraph` and `Send` are installed (LangGraph 1.3); document fetching and parsing already exist; the curator decision stays the existing action |

Effort: S ≈ 1–2 days, M ≈ 2–4 days, L ≈ 5–8 days for one developer.

## The 5-layer harness in this project

![M2 five layers](../../../assets/m2-five-layers.svg)

| Layer | AI service package (after P1) | Backend part | Goals that thicken it |
|---|---|---|---|
| **Context** — what the model sees, who asks | `ai_service/context/` — `identity.py` (`RequestContext`), `sessions.py` and `history.py` (ask sessions), `prompts.py`, `topic_policy.py`, `directory.py`, `scope.py`, `review_documents.py` (numbered paragraphs), `review_prompts.py`, `checklists/aspice_swe1.json` | `users` table (source of identity), `topic_profiles`, `review_sets` | 1, 2, 3, 7 |
| **Tools** — what the model may do | `ai_service/tools/` — `registry.py`, `local_tools.py`, `glossary.py`, `mcp_client.py`, `draft.py`, `review_rules.py` | `app/mcp_server/` (FastMCP) | 5, 6, 7 |
| **Orchestration** — who does what, in which order, when to stop | `ai_service/orchestration/` — `profiles.py` (`AgentProfile`, `PROFILES`, `SPAWN_ROLES`), `factory.py` (`AgentFactory`), `ask_pipeline.py` (`knowledge_qa`), `agents/` (`base.py`, `author.py`), `review/` (`review_type.py`, state, planner, graph, subagents, single reviewer, verdicts, report), `router/` (routes, rules, decision) | proxy routes call one AI endpoint each; `/api/ask` dispatches routed tasks in order; reviews run as a backend background task | 1, 6, 7 |
| **Verification** — allowed? right? | `ai_service/verification/` — `guards.py`, `isolation.py`, `source_scope.py`, `topic.py`, `evidence.py`, `tool_guard.py`, `output_numbers.py`, `drafts.py`, `untrusted.py`, `review_checks.py` | `app/limits/` (admission: rate, quota, length, `authoring_enabled`), role checks in `deps.py`, the draft-save origin rule | 2, 3, 4, 6, 7 |
| **Operations** — what happened, what it cost | `ai_service/operations/` — `request_id.py`, `events.py`, `usage.py`, `tracing.py` | `audit_log`, `usage_ledger`, `tool_invocations`, `agent_reviews` tables and their APIs | 1, 2, 4, 5, 7 |

`ai_service/llm/` is the model adapter (not a layer). The Milestone 1 document pipeline (`parsers/`, `chunking/`, `vectorstore/`, `retrieval/`, `rag/`, `backend_client.py`) stays where it is as knowledge packages, not layers; P1 §2.1 sets which layers may import them. `ai_service/api/` holds HTTP routes only.

## Execution order

```
P1 ──► P2 ──► P3 ─┐
          └─► P4 ─┴─► P5 ──► P6
                  └─────────► P7A (also needs P6-01) ──► P7B (also needs P6-06)
```

- P1 first: every later task imports from its packages. P1-09 (retire the plain chat path) runs right after P1-01, so no later task refactors code that is about to be deleted.
- P2-01 creates `audit_log`, which P3–P7 write to.
- P3 and P4 can run in parallel after P2.
- P5 needs P4-02 (`admit`) so MCP calls are limited like REST calls.
- P6 needs P5-06 (MCP tools in the AI service) and P2/P3 guards.
- P7 needs P3 (topic profile cache and the pure keyword stage) and P4 (admission kind `review`, ledger). Subphase 7A needs P6-01 (profiles and factory) but not P5 or the rest of P6. Subphase 7B (orchestrator) needs P6-06 (`/api/ask` modes) and P7-02. Recommended order for one developer: P5 → P6 → P7A → P7B.
- `P2-08`, `P3-09` and `P5-05` change Milestone 1 retrieval and RAG code (see [Changes to Milestone 1 code](#changes-to-milestone-1-code)); P3-09 runs after P2-08, and P5-05 after P2-08 and P5-03.

## Shared decisions (apply to every phase)

| # | Decision | Reason |
|---|---|---|
| D1 | The three processes stay: frontend → backend (only public API) → AI service (internal). | Keeps M1's separation; guardrails can then be enforced at the backend boundary and again inside the AI service. |
| D2 | SQLite stays. New tables: `audit_log`, `topic_profiles`, `usage_limits`, `user_limit_overrides`, `usage_ledger`, `tool_invocations`, `review_sets`, `agent_reviews`. New columns: `curation_requests.set_id`, `documents.origin`. Additive migrations in `backend/app/db.py::init_db`, same pattern as the existing `ALTER TABLE` checks. | Scope rule S1. |
| D3 | `X-User-Id` stays as the user identity. M2 adds a shared `X-Service-Token` between backend and AI service (P2-02); external MCP clients use `MCP_TOKEN`. JWT is M3. | Closes the "anyone on port 8002 can be anyone" gap with one header. |
| D4 | Every guard returns a `GuardVerdict`. A blocked question returns **200** with the refusal as `answer` and `guard.blocked=true` (the conversation stays conversational). Limits return **429**, bad input **422**, missing service token **401**, wrong role **403**. | One envelope the UI can render; HTTP errors only for transport-level failures. |
| D5 | Deterministic stage first, optional LLM stage second, switched by env. | A blocked request costs no model call; the cheap path runs first. |
| D6 | Libraries: `langchain>=1.0` (`create_agent`, middleware, `ToolRuntime`), `mcp>=1.0` (`mcp.server.fastmcp`), `langchain-mcp-adapters>=0.3`, `langsmith`. Installed today: langchain 1.7.0, langgraph 1.3.3, langsmith 0.17.0; `mcp` and `langchain-mcp-adapters` are added in P5-01. P6 and P7 add no Python package; the frontend adds `dompurify` in P6-12. P7 uses only the LangGraph primitives of the multi-agent orchestration lesson (`StateGraph`, `Send`, `operator.add` reducers, merge nodes, `max_concurrency`, `asyncio.wait_for`); no `Command`, streaming or model router. | Record the versions used and check APIs against them; keep the code at the lesson's level. |
| D7 | Offline tests with fakes; real-provider tests marked `@pytest.mark.live`. Frontend tasks are verified with `npm run build` plus manual steps (M1 X12). | Same as M1. |
| D8 | The backend still imports no AI package (`backend/tests/test_isolation.py` keeps banning `ai_service`, `openai`, `langchain*`, `chromadb`). `mcp` is a protocol library and is allowed. | Keeps M1 isolation. |

## Cross-phase contracts

| # | Contract | Owner → users | Shape |
|---|---|---|---|
| C1 | `RequestContext` | P1 → all | `@dataclass(frozen=True) RequestContext(user_id: str, role: str, display_name: str, request_id: str)`. Built only by `context/identity.py::verified_context` from the backend profile. |
| C2 | `GuardVerdict` | P1 → P2, P3, P6 | `GuardVerdict(guard: str, allowed: bool, reason: str \| None, message: str \| None, rules: tuple[str, ...] = ())`. Reasons: `cross_user`, `off_topic`, `topic_unverified`, `no_evidence`, `tool_denied`. |
| C3 | AI reply envelope | P1/P2/P4 → backend, frontend | `/ai/rag/query` (`AskResult`): `{session_id, answer, sources, request_id, guard: {blocked, reason}, usage: {llm_calls, prompt_tokens, completion_tokens, model, tool_calls}}`. `/ai/author` (`AuthorOut`, P6) has `reply` instead of `answer`/`sources` and adds `tool_trace`, `drafts[]` (`{draft_id, kind, title, filename, content}`), `verification`, `limit_hit`. The backend adds `quota` before returning to the browser. |
| C4 | Service token | P2 → P3, P4, P5 | Header `X-Service-Token`. AI service checks it on every `/ai/*` route except `/ai/health`. Backend `/api/internal/*` routes accept only this token. |
| C5 | Internal backend endpoints | P2, P3 → AI service | `GET /api/internal/directory` → `[{user_id, display_name}]`; `GET /api/internal/topic-policy` → active profile. |
| C6 | Admission | P4 → P5, P6, P7 | `backend/app/limits/service.py::admit(db, user, kind, message_chars)` raises `TooManyRequests` (429) or `BadRequest` (422); kinds `ask` and `review`. `ask`: once per `/api/ask` turn, whatever the mode or routes, and once per MCP `ask_wiki` / `search_knowledge` call; author parts then call `require_authoring(limits)` (403 when `authoring_enabled` is off). `review`: the self-check and gate-review starts (editor, knowledge_curator; no length check). |
| C7 | Ledger write | P4 → P5, P6, P7 | `usage_repo.record(db, user, request_id, endpoint, outcome, usage)` after every AI reply, including blocked ones; endpoints `ask`, `author`, `mcp.ask_wiki`, `review` (one row per review, all model calls summed); the parts of one `/api/ask` turn share its `request_id`, and the request quota counts `COUNT(DISTINCT request_id)` over non-rejected rows; outcomes include `partial`. |
| C8 | Audit write | P2 → P3–P7 | `audit_repo.append(db, user_id, role, action, target_type, target_id, details: dict, request_id)`. |
| C9 | `AgentProfile` and `AgentFactory` | P6-01 → P6, P7, P7B | `AgentProfile(name, roles, responsibility, tools, subagents, workflow, max_model_calls, max_tool_calls)` in `orchestration/profiles.py::PROFILES` per [P6 §2.1](phase-6-advanced-tools-agent.md#21-agent-profiles-tools-and-the-factory). Profiles: `knowledge_qa` (all roles), `author` (editor, knowledge_curator), `reviewer` (editor), `review_orchestrator` (knowledge_curator) and its subagents (`roles` empty). `SPAWN_ROLES = {"knowledge_curator"}`: only these profiles may list `subagents`, checked when the registry loads, by `AgentFactory.create_subagent` (raises `ProfileDenied`) and by the router (two tasks per message). Tools are described once in `tools/registry.py::SPECS` (`ToolSpec`, no role field); a tool is available to an agent only if its profile lists it; identity reaches tools only through `ToolRuntime` context. |
| C10 | `RetrievalScope` | P2 → retrieval, RAG, P5-05 | `RetrievalScope(user_id, collections=("user_<id>", "core_kb"))`, created only by `RetrievalScope.for_context(ctx)`. |
| C11 | Review report | P7 → backend, frontend | JSON per [P7 §2.10](phase-7-document-review-orchestration.md#210-verdicts-and-report): `{review_id, review_type, review_type_label, checklist_version, standard, mode, profile, label, partial, documents[{doc_id, filename, title, topic, categories, verdict, verdict_label, reasons, checks, flags}], not_run[], usage}`, the same for both review agents and every review type; no capability level or rating field. Review progress is the backend status (`queued` → `running` → `done`/`failed`), not a streamed event. |
| C12 | Review type | P7-04 → P7, P7B | `ReviewType(id, checklist, plan, decide)` in `orchestration/review/review_type.py::REVIEW_TYPES` per [P7 §2.3](phase-7-document-review-orchestration.md#23-review-types-and-the-conservative-aspice-checklist); M2 registers only `aspice_swe1`. The checklist JSON holds the categories, verdict labels, conventions, checks and `route_signals`; review code outside the checklist names no standard. The review endpoints take `review_type` (default `aspice_swe1`; unknown → 422). |
| C13 | Route decision | P7B → backend | `POST /ai/route {message, previous_route?}` → `{tasks: [{route, profile, text, review_type?}] (1 task, or 2 for a curator), skipped: [route], decided_by: mode\|rules, reason}` per [P7 §8.5](phase-7-document-review-orchestration.md#85-decision-contract-and-the-cross-user-guard); no model call; no identity, document ids or tool arguments. |
| C14 | Ask reply | P6-06, P7B → frontend | `POST /api/ask {question, strategy, k, session_id?, mode: auto\|ask\|author, previous_route?}` → `{session_id, request_id, answer, sources, route: {decided_by, routes}, parts: [{route, status, …handler fields}], partial, quota}` per [P7 §8.6](phase-7-document-review-orchestration.md#86-backend-dispatch-and-ordered-merge-apiask); parts in decision order; top-level `answer` and `sources` keep the Milestone 1 contract. |

## Changes to Milestone 1 code

Milestone 1 is complete ([report](../../../reports/Milestone1-report.md)). The chat UI already sends every question through `POST /api/ask` → `POST /ai/rag/query` (M1 P6-14); `/api/chat` → `/ai/chat` is wired but unused by the UI. M2 keeps the first as its one question path and removes the second, and changes these contracts in the existing code.

| M1 item (code) | M1 contract | Changed by | New contract |
|---|---|---|---|
| [P0 §3.4](../milestone_1/phase-0-architecture-environment.md#34-ai-service-http-api-ai-port-8002) `POST /ai/chat` (`api/routes_chat.py`, `llm/chat.py`, `llm/sessions.py`); backend `POST /api/chat` (`ai_proxy/routes_chat.py`, `AIClient.chat`); frontend `src/api/chat.ts` (unused) | plain chat turn with sessions, no retrieval | P1-09 | removed; sessions move to the question path (P1-03) |
| [P0 §3.4](../milestone_1/phase-0-architecture-environment.md#34-ai-service-http-api-ai-port-8002) `POST /ai/retrieve` (`AI/ai_service/api/routes_retrieve.py`) | body `{user_id, query, strategy, k, where?}` | P2-08 | body `{query, strategy, k, where?}`; identity from `X-User-Id` + `X-Service-Token`; `user_id` in body → 422 |
| P0 §3.4 `POST /ai/rag/query` (`api/routes_rag.py`, `rag/chain.py::answer_question`; caller `backend/app/ai_client.py::rag_query`) | body `{user_id, question (≤ 2,000), strategy, k}` → `{answer, sources}` | P1-02, P1-03, P1-06, P2-08, P4-02 | runs `AskPipeline` (`knowledge_qa`); body `{question (≤ 8,000; per-role limit in P4), strategy, k, session_id?}`; identity from headers, body `user_id` → 422 (P2-08); reply is the C3 envelope (additive) |
| `rag/prompt.py::SYSTEM` | RAG rules as one system string | P1-04 | the same text, word for word, becomes the `base` prompt section; scope, topic and user sections are added |
| Backend `POST /api/ask` (`ai_proxy/routes_ask.py::AskIn`) | `{question (≤ 2,000), strategy, k}` → `{answer, sources}` | P1-03, P4-02, P6-06, P7-18 | adds `session_id?`, `mode: auto\|ask\|author`, `previous_route?`; question ≤ 8,000 with the per-role limit; one admission per turn; reply is C14 (top-level `answer`, `sources` kept) |
| [P5](../milestone_1/phase-5-retrieval-dense-sparse.md) `retrieval/service.py::retrieve(user_id, query, …)` | takes a raw `user_id` | P2-08 | `retrieve(scope: RetrievalScope, query, …)`; `retrieval/scope.py::scope_collections` takes the scope |
| P0 §3.9 X11 | AI → backend uses the owner's `X-User-Id` only | P2-02 | also sends `X-Service-Token` |
| P0 §3.9 X14 | no backend `ai_client.retrieve` | P5-05 | added for the MCP `search_knowledge` tool |

## Traceability matrix — requirement → plan → tasks

| Requirement | Plan section | Tasks |
|---|---|---|
| M2-R1.1 Layer packages | P1 §2.1 | P1-01 |
| M2-R1.2 Layer import rules | P1 §2.1 | P1-01 |
| M2-R1.3 `RequestContext` from verified identity | P1 §2.2 | P1-02 |
| M2-R1.4 Sessions in Context | P1 §2.2 | P1-03 |
| M2-R1.5 Sectioned system prompt | P1 §2.2 | P1-04 |
| M2-R1.6 Request id + step events | P1 §2.4 | P1-05 |
| M2-R1.7 `AskPipeline` + model-call budget | P1 §2.3 | P1-06 |
| M2-R1.8 Guard contract | P1 §2.3 | P1-07 |
| M2-R1.9 Layer map doc | P1 §2.5 | P1-08 |
| M2-R1.10 Retire the plain chat path | P1 §1, §3 | P1-09 |
| M2-R2.1 Service token | P2 §2.1 | P2-02 |
| M2-R2.2 No identity in bodies/args | P2 §2.1 | P2-02, P2-08, P5-03, P6-03 |
| M2-R2.3 User directory for the guard | P2 §2.2 | P2-03 |
| M2-R2.4 Cross-user guard | P2 §2.2 | P2-04 |
| M2-R2.5 Refusal without model call | P2 §2.2 | P2-05 |
| M2-R2.6 Append-only audit log | P2 §2.3 | P2-01, P2-05 |
| M2-R2.7 Scope statement in prompt | P2 §2.2 | P2-06 |
| M2-R2.8 Retrieval scope + output scope check | P2 §2.4 | P2-08 |
| M2-R2.9 Adversarial regression set | P2 §2.5 | P2-07 |
| M2-R3.1 Topic profiles table | P3 §2.1 | P3-01 |
| M2-R3.2 Admin API (system_admin, audited) | P3 §2.1 | P3-02 |
| M2-R3.3 Switch within TTL, no restart | P3 §2.2 | P3-03 |
| M2-R3.4 Keyword stage | P3 §2.3 | P3-04 |
| M2-R3.5 LLM-judge stage | P3 §2.3 | P3-05 |
| M2-R3.6 Refusal + topic line in prompt | P3 §2.3 | P3-06 |
| M2-R3.7 Admin UI selector | P3 §2.4 | P3-07 |
| M2-R3.8 Topic eval set | P3 §2.5 | P3-08 |
| M2-R3.9 No-evidence refusal | P3 §4 | P3-09 |
| M2-R4.1 Role limits + overrides | P4 §2.1 | P4-01 |
| M2-R4.2 Rate limiter | P4 §2.2 | P4-02 |
| M2-R4.3 Daily quotas + message length | P4 §2.2 | P4-03 |
| M2-R4.4 Usage envelope + ledger + cost | P4 §2.3 | P4-04 |
| M2-R4.5 80% warning | P4 §2.3 | P4-05 |
| M2-R4.6 Usage and limits APIs | P4 §2.4 | P4-06 |
| M2-R4.7 LangSmith opt-in | P4 §2.5 | P4-07 |
| M2-R5.1 FastMCP at `/mcp` | P5 §2.1 | P5-01, P5-02 |
| M2-R5.2 Identity from MCP headers, deny by default | P5 §2.1 | P5-02, P5-03 |
| M2-R5.3 Narrow read-only tools + resources | P5 §2.2 | P5-03, P5-05 |
| M2-R5.4 MCP obeys limits and guards | P5 §2.2 | P5-03 |
| M2-R5.5 Tool invocation audit | P5 §2.3 | P5-04 |
| M2-R5.6 LangChain MCP adapter | P5 §2.4 | P5-06 |
| M2-R5.7 `MCP_UNAVAILABLE` degrade | P5 §2.4 | P5-06 |
| M2-R5.8 Integration test + Inspector + docs | P5 §2.5 | P5-07, P5-08 |
| M2-R6.1 Agent profiles and the factory; tools per profile | P6 §2.1 | P6-01 |
| M2-R6.2 Identity via `ToolRuntime` | P6 §2.1 | P6-01 |
| M2-R6.3 Domain tools | P6 §2.1 | P6-01, P6-02 |
| M2-R6.4 Tool-call guard middleware | P6 §2.3 | P6-03 |
| M2-R6.5 `author` agent with budgets and memory | P6 §2.4 | P6-04 |
| M2-R6.6 Numeric output verification | P6 §2.3 | P6-05 |
| M2-R6.7 `/api/ask` modes and `/ai/author` | P6 §2.5 | P6-06 |
| M2-R6.8 Offline + live tests | P6 §2.7 | P6-07, P6-09 |
| M2-R6.9 Mode selector, tool trace and draft cards | P6 §2.5 | P6-08, P6-13 |
| M2-R6.10 Draft tool (editor, curator) | P6 §2.2 | P6-10 |
| M2-R6.11 Draft validation | P6 §2.2, §2.3 | P6-10 |
| M2-R6.12 Save draft to workspace (`origin=generated`) | P6 §2.5 | P6-11, P6-13 |
| M2-R6.13 SVG export | P6 §2.5 | P6-13 |
| M2-R6.14 Safe rendering | P6 §2.6 | P6-12 |
| M2-R3.10 Pure keyword verdict, reused by the review | P3 §2.3 | P3-01, P3-04, P7-07 |
| M2-R4.8 One `ask` admission per turn, `require_authoring`, kind `review`; ledger endpoints | P4 §2.2, §2.3 | P4-02, P4-03, P4-04, P7-02, P7-18 |
| M2-R7.1 Review roles | P7 §2.1 | P7-01, P7-02, P7-13 |
| M2-R7.2 Review sets | P7 §2.1 | P7-01 |
| M2-R7.3 Self-check and gate-review start, background run | P7 §2.1 | P7-02 |
| M2-R7.4 Review profiles (`reviewer`, `review_orchestrator`) | P7 §2.2 | P7-04, P7-09, P7-12 |
| M2-R7.5 Conservative ASPICE checklist | P7 §2.3 | P7-04, P7-06 |
| M2-R7.6 Rule checks in code | P7 §2.4 | P7-06 |
| M2-R7.7 Topic fit | P7 §2.7 | P7-07 |
| M2-R7.8 Classifier | P7 §2.7 | P7-07 |
| M2-R7.9 Planner in code | P7 §2.5 | P7-05 |
| M2-R7.10 Gate-review graph | P7 §2.6 | P7-09, P7-15 |
| M2-R7.11 Single-agent self-check | P7 §2.9 | P7-10 |
| M2-R7.12 Untrusted document text | P7 §2.7 | P7-03, P7-07 |
| M2-R7.13 Deterministic merge | P7 §2.5, §2.6 | P7-05, P7-09 |
| M2-R7.14 Every finding verified | P7 §2.8 | P7-08 |
| M2-R7.15 Budgets and bounded retry | P7 §2.5, §2.6 | P7-05, P7-09 |
| M2-R7.16 Verdict rules | P7 §2.10 | P7-11 |
| M2-R7.17 Report (C11) without capability level | P7 §2.10 | P7-11 |
| M2-R7.18 No decision by the review | P7 §2.6 | P7-09 |
| M2-R7.19 Status and operations | P7 §2.11 | P7-02, P7-12 |
| M2-R7.20 Review evaluation set | P7 §2.12 | P7-14 |
| M2-R7.21 Review types (`REVIEW_TYPES`), extension point | P7 §2.3 | P7-04, P7-09 |
| M2-R7.22 Review UI | P7 §2.1, §5 | P7-13, P7-15 |
| M2-R7.23 Route registry | P7 §8.3 | P7-16 |
| M2-R7.24 Rules only, no model call | P7 §8.3, §8.5 | P7-16, P7-17 |
| M2-R7.25 Two tasks per message: curator privilege | P7 §8.4 | P7-16 |
| M2-R7.26 Router without side effects or authority; guard first | P7 §8.5, §8.6 | P7-17, P7-18 |
| M2-R7.27 `/api/ask` auto mode, ordered dispatch and merge | P7 §8.6 | P7-18 |
| M2-R7.28 Review proposals | P7 §8.7 | P7-19 |
| M2-R7.29 Router operations | P7 §8.5, §8.6 | P7-17, P7-18 |
| M2-R7.30 Router UI | P7 §8.8 | P7-20 |
| M2-R7.31 Router evaluation set | P7 §8.9 | P7-21 |

Every task in the phase plans lists its `Traces:` requirement IDs, so the matrix can be checked in both directions.

## Task ID and commit convention

`TASK-M2-P<phase>-<nn>` (e.g. `TASK-M2-P2-04`). Commit subject: `<type>(<scope>): <description> [TASK-M2-P2-04]` (CLAUDE.md rules: atomic, ≤ 72 characters, imperative).

## Test data locations

| Folder | Holds | Phase |
|---|---|---|
| `AI/tests/test-assets/m2-guardrails/` | `cross_user_cases.json`, `topic_cases_<profile>.json` | P2, P3 |
| `AI/tests/test-assets/m2-tools/` | scripted tool-call transcripts, CAN frame sets, draft cases | P6 |
| `AI/tests/test-assets/m2-review/` | review fixtures (requirements, meeting minutes, off-topic, injection), labelled evaluation set, `dummy_type.json` (a two-check review type that proves the extension point) | P7 |
| `AI/tests/test-assets/m2-router/` | `router_cases.json` (labelled routing messages, EN + VI) | P7B |
| `AI/tests/test-scripts/` | `test_layers.py`, `test_isolation_guard.py`, `test_topic_guard.py`, `test_profiles.py`, `test_author_agent.py`, `test_review_type.py`, `test_review_graph.py`, `test_router_rules.py`, … | all |
| `backend/tests/` | `test_audit.py`, `test_topics_api.py`, `test_limits.py`, `test_mcp_tools.py`, `test_reviews_api.py`, `test_ask_dispatch.py`, … | P2–P7 |
| `Knowledge/Core-KB/glossary/` | `embedded_autosar_glossary.json` (curated seed data) | P6 |

## Open questions

| # | Question | Proposed default | Plan |
|---|---|---|---|
| 1 | Should a cross-user attempt return 200 with a refusal (conversational) or 403? | 200 + refusal + audit row (D4) | P2 |
| 2 | Topic judge failure: refuse (`closed`) or allow (`open`)? | `closed` | P3 |
| 3 | Default active topic profile on a fresh install? | `embedded_engineering` | P3 |
| 4 | Default per-role limits (see P4 §2.1) acceptable for the model gateway budget? | Viewer 10 req/min, 100/day; editor 20/min, 300/day | P4 |
| 5 | Should `ask_wiki` be offered to the `author` agent? | No (it would nest a full knowledge turn); MCP clients only | P5, P6 |
| 6 | Is the model gateway able to pass `tools` for the chat model key? | Verify in P6-09 before the demo; `/ai/author` returns 503 "authoring unsupported" and the Author mode is hidden otherwise | P6 |
| 7 | Are the review verdict rules right (content issues above 10% of requirement paragraphs; BP3–BP6 not blocking)? | Keep them; tune after the P7-14 evaluation run | P7 |
| 8 | Who labels the review evaluation documents, and should anonymised real project documents be added? | Synthetic documents labelled by a curator; real documents later | P7 |
| 9 | May a `system_admin` start a gate review when only one curator exists (the curator's own set needs another reviewer)? | Not in M2: admins upload, ask and request a curator review only; their extra power is managing users | P7 |
| 10 | May the checklist reuse text from the ASPICE standard? | No: the team's own wording with base practice ids only; confirm the licence terms before sharing outside the team | P7 |
| 11 | Default mode for roles with more than one route: Auto or Ask? | Auto | P7B |
| 12 | Should editors also be allowed two tasks per message? | No in M2: spawning stays a curator privilege; widening it is one constant (`SPAWN_ROLES`) | P7B |
| 13 | Which review type comes after `aspice_swe1` (another ASPICE process, a naming-only check, another standard)? | Decide after the M2 evaluation run; adding one is a checklist file plus one `register()` call (P7 §2.3) | P7 |
