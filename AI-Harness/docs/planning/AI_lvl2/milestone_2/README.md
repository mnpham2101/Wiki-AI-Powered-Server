# Milestone 2 — Harness Improvements (AI Harness Level 2)

Requirements: [`requirements/5. requirements_M2_harness_improvements.md`](../../../requirements/5.%20requirements_M2_harness_improvements.md) (IDs `M2-R<goal>.<n>`)
Base: the code in `AI-Harness/AI/` and `AI-Harness/backend/` built from the [Milestone 1 plans](../milestone_1/README.md) (P0, P1A, P1B and the P1B fix are implemented; P2–P6 are planned).
Knowledge sources: the Level-2 course notes (`lvl2_course_materials/*.pdf`), the [Week 1 workshop](lvl2_course_materials/workshop_week1.html), the [program design principle](lvl2_course_materials/Flezi-E3_Program_design_principle.pdf) and [schedule](lvl2_course_materials/Flezi_E3_Level2_Schedule_V1.0.pdf).
Planning style: the [Milestone 1](../milestone_1/README.md) plans (introduction, decisions, contracts, risks) and their task format (objective, files, steps, code, tests, verify, commit).

Summary page (artifact): [`M2 harness improvement plan.html`](M2%20harness%20improvement%20plan.html)

## Why this milestone

The project aims to be one controlled, curated knowledge platform with an AI harness that can be shipped on its own. [Project Goals and Comparison](../../../requirements/0.%20project_goals_and_comparison.md) sets out those goals and how they differ from existing products; the [project README](../../../../../README.md#objective) summarises them. Milestone 2 moves the harness toward them: a separable five-layer AI service, private workspaces, admin-controlled topics, limits and accountability, and role-aware tools.

## The plan in one paragraph

Milestone 2 makes six small improvements, in this order: (1) reorganise the AI service into the course's **5 harness layers** with no behaviour change; (2) a guardrail so **no user can query another user's workspace**; (3) a guardrail so the server **answers only the topics an admin switches on** (for example embedded engineering or AUTOSAR); (4) **per-user limits** with a usage ledger and tracing; (5) a **FastMCP server** on the backend with the **LangChain MCP adapter** in the AI service; (6) a **role-aware tool-calling assistant** with domain tools. Each goal needs no new infrastructure (SQLite, three processes and `X-User-Id` stay), each one plugs into a layer created in Goal 1, and each one is demoable on its own. 49 tasks in total.

## The six goals

| # | Goal | Plan | Main layer | Course topic | Tasks | Effort | Why it is easy to apply |
|---|---|---|---|---|---|---|---|
| 1 | 5-layer refactor | [phase-1-five-layer-refactor.md](phase-1-five-layer-refactor.md) | all | W1 Harness Architecture | 8 | S | Moves existing code into packages; tests already cover the behaviour |
| 2 | Workspace isolation guardrail | [phase-2-workspace-isolation-guardrail.md](phase-2-workspace-isolation-guardrail.md) | Verification, Context | W1 Harness (case B), W3 Governance | 8 | S | Regex guard + one header + one table; the backend already knows every user |
| 3 | Topic guardrail, admin-switchable | [phase-3-topic-guardrail.md](phase-3-topic-guardrail.md) | Verification, Context | W3 Guardrails, W1 structured output | 9 | M | Keyword stage needs no model; the admin switch is one SQLite table and one cached GET |
| 4 | User limits, usage and tracing | [phase-4-user-limits-and-usage.md](phase-4-user-limits-and-usage.md) | Operations, Verification | W1 Cost & ROI, W1 LangSmith, W3 Cost monitoring | 7 | S | In-memory limiter and SQLite ledger; usage numbers already come back in every OpenAI response |
| 5 | MCP server + LangChain adapter | [phase-5-mcp-server-and-adapter.md](phase-5-mcp-server-and-adapter.md) | Tools | W2 MCP integration | 8 | M | Tools are thin wrappers over existing backend services; the course lab gives the exact pattern |
| 6 | Advanced tools agent | [phase-6-advanced-tools-agent.md](phase-6-advanced-tools-agent.md) | Tools, Orchestration, Verification | W1 LangChain agent + middleware, W3 Governance | 9 | M | `create_agent` and its built-in limit middleware are installed (LangChain 1.7); tools reuse Goal 5 |

Effort: S ≈ 1–2 days, M ≈ 2–4 days for one developer.

## The 5-layer harness in this project

![M2 five layers](../../../assets/m2-five-layers.svg)

| Layer | AI service package (after P1) | Backend part | Goals that thicken it |
|---|---|---|---|
| **Context** — what the model sees, who asks | `ai_service/context/` — `identity.py` (`RequestContext`), `sessions.py`, `history.py`, `prompts.py`, `topic_policy.py`, `directory.py`, `scope.py` [gated] | `users` table (source of identity), `topic_profiles` | 1, 2, 3 |
| **Tools** — what the model may do | `ai_service/tools/` — `registry.py`, `local_tools.py`, `mcp_client.py` | `app/mcp_server/` (FastMCP) | 5, 6 |
| **Orchestration** — order and stopping | `ai_service/orchestration/` — `chat_pipeline.py`, `assistant.py` | proxy routes call one AI endpoint each | 1, 6 |
| **Verification** — allowed? right? | `ai_service/verification/` — `guards.py`, `isolation.py`, `topic.py`, `tool_guard.py`, `output_numbers.py` | `app/limits/` (admission: rate, quota, length), role checks in `deps.py` | 2, 3, 4, 6 |
| **Operations** — what happened, what it cost | `ai_service/operations/` — `request_id.py`, `events.py`, `usage.py`, `tracing.py` | `audit_log`, `usage_ledger`, `tool_invocations` tables and their APIs | 1, 2, 4, 5 |

`ai_service/llm/` is the model adapter (not a layer). `ai_service/api/` holds HTTP routes only.

## Execution order

```
P1 ──► P2 ──► P3 ─┐
          └─► P4 ─┴─► P5 ──► P6
```

- P1 first: every later task imports from its packages.
- P2-01 creates `audit_log`, which P3, P4, P5 and P6 write to.
- P3 and P4 can run in parallel after P2.
- P5 needs P4-02 (`admit`) so MCP calls are limited like REST calls.
- P6 needs P5-06 (MCP tools in the AI service) and P2/P3 guards.
- Gated tasks (`P2-08`, `P3-09`, `P5-05`) wait for M1 P5/P6 and do not block the rest.

## Shared decisions (apply to every phase)

| # | Decision | Reason |
|---|---|---|
| D1 | The three processes stay: frontend → backend (only public API) → AI service (internal). | Keeps M1's separation; guardrails can then be enforced at the backend boundary and again inside the AI service. |
| D2 | SQLite stays. New tables: `audit_log`, `topic_profiles`, `usage_limits`, `user_limit_overrides`, `usage_ledger`, `tool_invocations`. Additive migrations in `backend/app/db.py::init_db`, same pattern as the existing `ALTER TABLE` checks. | Scope rule S1. |
| D3 | `X-User-Id` stays as the user identity. M2 adds a shared `X-Service-Token` between backend and AI service (P2-02); external MCP clients use `MCP_TOKEN`. JWT is M3. | Closes the "anyone on port 8002 can be anyone" gap with one header. |
| D4 | Every guard returns a `GuardVerdict`. A blocked chat returns **200** with a refusal reply and `guard.blocked=true` (the chat stays conversational). Limits return **429**, bad input **422**, missing service token **401**, wrong role **403**. | One envelope the UI can render; HTTP errors only for transport-level failures. |
| D5 | Deterministic stage first, optional LLM stage second, switched by env. | Course W3 placement rule; W1 cost leverage. |
| D6 | Libraries are the course's: `langchain>=1.0` (`create_agent`, middleware, `ToolRuntime`), `mcp>=1.0` (`mcp.server.fastmcp`), `langchain-mcp-adapters>=0.3`, `langsmith`. Installed today: langchain 1.7.0, langgraph 1.3.3, langsmith 0.17.0; `mcp` and `langchain-mcp-adapters` are added in P5-01. | Course "research-first" rule: record the versions used. |
| D7 | Offline tests with fakes; real-provider tests marked `@pytest.mark.live`. Frontend tasks are verified with `npm run build` plus manual steps (M1 X12). | Same as M1. |
| D8 | The backend still imports no AI package (`backend/tests/test_isolation.py` keeps banning `ai_service`, `openai`, `langchain*`, `chromadb`). `mcp` is a protocol library and is allowed. | Keeps M1 isolation. |

## Cross-phase contracts

| # | Contract | Owner → users | Shape |
|---|---|---|---|
| C1 | `RequestContext` | P1 → all | `@dataclass(frozen=True) RequestContext(user_id: str, role: str, display_name: str, request_id: str)`. Built only by `context/identity.py::verified_context` from the backend profile. |
| C2 | `GuardVerdict` | P1 → P2, P3, P6 | `GuardVerdict(guard: str, allowed: bool, reason: str \| None, message: str \| None, rules: tuple[str, ...] = ())`. Reasons: `cross_user`, `off_topic`, `topic_unverified`, `no_evidence`, `tool_denied`. |
| C3 | AI reply envelope | P1/P2/P4 → backend, frontend | `{session_id, reply, turns, request_id, guard: {blocked, reason}, usage: {llm_calls, prompt_tokens, completion_tokens, model, tool_calls}}`; assistant adds `tool_trace`, `verification`. The backend adds `quota` before returning to the browser. |
| C4 | Service token | P2 → P3, P4, P5 | Header `X-Service-Token`. AI service checks it on every `/ai/*` route except `/ai/health`. Backend `/api/internal/*` routes accept only this token. |
| C5 | Internal backend endpoints | P2, P3 → AI service | `GET /api/internal/directory` → `[{user_id, display_name}]`; `GET /api/internal/topic-policy` → active profile. |
| C6 | Admission | P4 → P5, P6 | `backend/app/limits/service.py::admit(db, user, kind, message_chars)` raises `TooManyRequests` (429) or `BadRequest` (422); called by `/api/chat`, `/api/assistant`, MCP `ask_wiki`. |
| C7 | Ledger write | P4 → P5, P6 | `usage_repo.record(db, user, request_id, endpoint, envelope)` after every AI reply, including blocked ones. |
| C8 | Audit write | P2 → P3–P6 | `audit_repo.append(db, user_id, role, action, target_type, target_id, details: dict, request_id)`. |
| C9 | `ToolSpec` | P6 → P5 | `ToolSpec(name, min_role, read_only, expose_to_llm)`; role order `viewer < editor < workspace_admin < knowledge_curator < system_admin` for tool gating only. |
| C10 | `RetrievalScope` [gated] | P2 → M1 P5/P6 | `RetrievalScope(user_id, collections=("user_<id>", "core_kb"))`, created only by `RetrievalScope.for_context(ctx)`. |

## Amendments to the Milestone 1 plans

M2 changes three M1 contracts. When M1 P5/P6 are implemented after M2 P2, they follow these amendments.

| M1 item | M1 contract | Amended by | New contract |
|---|---|---|---|
| [P0 §3.4](../milestone_1/phase-0-architecture-environment.md#34-ai-service-http-api-ai-port-8002) `POST /ai/retrieve` | body `{user_id, query, strategy, k}` | P2-08 | body `{query, strategy, k}`; identity from `X-User-Id` + `X-Service-Token`; `user_id` in body → 422 |
| P0 §3.4 `POST /ai/rag/query` | body `{user_id, question, strategy, k}` | P2-08 | body `{question, strategy, k, session_id?}`; same identity rule; reply gets the C3 envelope |
| [P5](../milestone_1/phase-5-retrieval-dense-sparse.md) `retrieve(user_id, query, …)` | takes a raw `user_id` | P2-08 | `retrieve(scope: RetrievalScope, query, …)`; `scope_collections` is called only from `RetrievalScope` |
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
| M2-R1.7 `ChatPipeline` + model-call budget | P1 §2.3 | P1-06 |
| M2-R1.8 Guard contract | P1 §2.3 | P1-07 |
| M2-R1.9 Layer map doc | P1 §2.5 | P1-08 |
| M2-R2.1 Service token | P2 §2.1 | P2-02 |
| M2-R2.2 No identity in bodies/args | P2 §2.1 | P2-02, P2-08, P5-03, P6-03 |
| M2-R2.3 User directory for the guard | P2 §2.2 | P2-03 |
| M2-R2.4 Cross-user guard | P2 §2.2 | P2-04 |
| M2-R2.5 Refusal without model call | P2 §2.2 | P2-05 |
| M2-R2.6 Append-only audit log | P2 §2.3 | P2-01, P2-05 |
| M2-R2.7 Scope statement in prompt | P2 §2.2 | P2-06 |
| M2-R2.8 Retrieval scope + output scope check [gated] | P2 §2.4 | P2-08 |
| M2-R2.9 Adversarial regression set | P2 §2.5 | P2-07 |
| M2-R3.1 Topic profiles table | P3 §2.1 | P3-01 |
| M2-R3.2 Admin API (system_admin, audited) | P3 §2.1 | P3-02 |
| M2-R3.3 Switch within TTL, no restart | P3 §2.2 | P3-03 |
| M2-R3.4 Keyword stage | P3 §2.3 | P3-04 |
| M2-R3.5 LLM-judge stage | P3 §2.3 | P3-05 |
| M2-R3.6 Refusal + topic line in prompt | P3 §2.3 | P3-06 |
| M2-R3.7 Admin UI selector | P3 §2.4 | P3-07 |
| M2-R3.8 Topic eval set | P3 §2.5 | P3-08 |
| M2-R3.9 No-evidence refusal [gated] | P3 §4 | P3-09 |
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
| M2-R6.1 Role-filtered tool registry | P6 §2.1 | P6-01 |
| M2-R6.2 Identity via `ToolRuntime` | P6 §2.1 | P6-01 |
| M2-R6.3 Domain tools | P6 §2.1 | P6-01, P6-02 |
| M2-R6.4 Tool-call guard middleware | P6 §2.2 | P6-03 |
| M2-R6.5 Agent with budgets and memory | P6 §2.3 | P6-04 |
| M2-R6.6 Numeric output verification | P6 §2.2 | P6-05 |
| M2-R6.7 Assistant endpoints | P6 §2.4 | P6-06 |
| M2-R6.8 Offline + live tests | P6 §2.5 | P6-07, P6-09 |
| M2-R6.9 Assistant UI toggle | P6 §2.4 | P6-08 |

Every task in the phase plans lists its `Traces:` requirement IDs, so the matrix can be checked in both directions.

## Task ID and commit convention

`TASK-M2-P<phase>-<nn>` (e.g. `TASK-M2-P2-04`). Commit subject: `<type>(<scope>): <description> [TASK-M2-P2-04]` (CLAUDE.md rules: atomic, ≤ 72 characters, imperative).

## Test data locations

| Folder | Holds | Phase |
|---|---|---|
| `AI/tests/test-assets/m2-guardrails/` | `cross_user_cases.json`, `topic_cases_<profile>.json` | P2, P3 |
| `AI/tests/test-assets/m2-tools/` | scripted tool-call transcripts, CAN frame sets | P6 |
| `AI/tests/test-scripts/` | `test_layers.py`, `test_isolation_guard.py`, `test_topic_guard.py`, `test_assistant.py`, … | all |
| `backend/tests/` | `test_audit.py`, `test_topics_api.py`, `test_limits.py`, `test_mcp_server.py`, … | P2–P6 |
| `Knowledge/Core-KB/glossary/` | `embedded_autosar_glossary.json` (curated seed data) | P6 |

## Course coverage

| Course item (schedule) | Where M2 applies it |
|---|---|
| W1 Harness Architecture: layers and components | P1 (packages, layer rules, request flow), every goal's layer table |
| W1 LangChain chains, agents, tool calling, middleware | P3-05 (structured output), P6 (`create_agent`, `ToolRuntime`, limit and custom middleware) |
| W1 Harness Operations with LangSmith | P1-05 (request id, runs), P4-07 (tracing) |
| W1 Agent cost and ROI | P4 (ledger, cost per request, quotas), P3 keyword-before-LLM |
| W1 workshop cases A/B/C (fat prompt, over-privileged tool, unbounded loop) | P1-04 (sectioned prompt), P2/P6-03 (identity from session, tool guard), P1-06/P6-04 (budgets) |
| W2 MCP integration with LangChain adapter | P5 |
| W2 LangGraph / memory (checkpointers) | P6-04 (checkpointer keyed by user and session); full LangGraph rewrite is M3 |
| W3 Governance, guardrails, HITL | P2, P3, P6-03, P6-05; HITL for write tools is M3 |
| W3 Cost monitoring and optimization | P4 (budgets, warnings, stop at 100%) |

## Open questions

| # | Question | Proposed default | Plan |
|---|---|---|---|
| 1 | Should a cross-user attempt return 200 with a refusal (conversational) or 403? | 200 + refusal + audit row (D4) | P2 |
| 2 | Topic judge failure: refuse (`closed`) or allow (`open`)? | `closed` | P3 |
| 3 | Default active topic profile on a fresh install? | `embedded_engineering` | P3 |
| 4 | Default per-role limits (see P4 §2.1) acceptable for the course gateway budget? | Viewer 10 req/min, 100/day; editor 20/min, 300/day | P4 |
| 5 | Should `ask_wiki` be offered to the assistant agent? | No (it would nest a model call); MCP clients only | P5, P6 |
| 6 | Is the course gateway able to pass `tools` for the chat key? | Verify in P6-09 before the demo; assistant mode reports "unsupported" otherwise | P6 |
