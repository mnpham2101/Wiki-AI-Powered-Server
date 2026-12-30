# Milestone 2 — Harness Improvements (AI Harness Level 2)

Requirements: [`requirements/5. requirements_M2_harness_improvements.md`](../../../requirements/5.%20requirements_M2_harness_improvements.md) (IDs `M2-R<goal>.<n>`)
Base: the code in `AI-Harness/AI/` and `AI-Harness/backend/` built from the [Milestone 1 plans](../milestone_1/README.md) (all phases P0–P6 are complete; see the [Milestone 1 report](../../../reports/Milestone1-report.md)).
Planning style: the [Milestone 1](../milestone_1/README.md) plans (introduction, decisions, contracts, risks) and their task format (objective, files, steps, code, tests, verify, commit).

Summary page (artifact): [`M2 harness improvement plan.html`](M2%20harness%20improvement%20plan.html)

## Why this milestone

The project aims to be one controlled, curated knowledge platform with an AI harness that can be shipped on its own. [Project Goals and Comparison](../../../requirements/0.%20project_goals_and_comparison.md) sets out those goals and how they differ from existing products; the [project README](../../../../../README.md#objective) summarises them. Milestone 2 moves the harness toward them: a separable five-layer AI service, private workspaces, admin-controlled topics, limits and accountability, role-aware tools, and agent-assisted review of documents before they reach the core knowledge base.

## The plan in one paragraph

Milestone 2 makes six small improvements and one larger one, in this order: (1) reorganise the AI service into **5 harness layers** with no behaviour change; (2) a guardrail so **no user can query another user's workspace**; (3) a guardrail so the server **answers only the topics an admin switches on** (for example embedded engineering or AUTOSAR); (4) **per-user limits** with a usage ledger and tracing; (5) a **FastMCP server** on the backend with the **LangChain MCP adapter** in the AI service; (6) a **role-aware tool-calling assistant**: one agent with domain tools, and for editors and curators a draft tool for diagrams and Markdown documents they can save to their workspace; (7) an **agent review for knowledge curators**: a LangGraph workflow that fans out over submitted documents and checklist criteria, verifies every finding against quotes and reports, per document, topic fit, ASPICE process, evidence and content quality (ASPICE SWE.1 only in M2), plus a **prompt router** that sends each typed message, or each of its two parts, to chat, the assistant or a review proposal the user confirms. Each goal needs no new infrastructure (SQLite, three processes and `X-User-Id` stay), each one plugs into a layer created in Goal 1, and each one is demoable on its own. 72 tasks in total.

## The seven goals

| # | Goal | Plan | Main layer | Technique | Tasks | Effort | Why it is easy to apply |
|---|---|---|---|---|---|---|---|
| 1 | 5-layer refactor | [phase-1-five-layer-refactor.md](phase-1-five-layer-refactor.md) | all | Harness layers and import rules | 8 | S | Moves existing code into packages; tests already cover the behaviour |
| 2 | Workspace isolation guardrail | [phase-2-workspace-isolation-guardrail.md](phase-2-workspace-isolation-guardrail.md) | Verification, Context | Identity from the session, input guard, audit | 8 | S | Regex guard + one header + one table; the backend already knows every user |
| 3 | Topic guardrail, admin-switchable | [phase-3-topic-guardrail.md](phase-3-topic-guardrail.md) | Verification, Context | Deterministic guard, structured-output judge | 9 | M | Keyword stage needs no model; the admin switch is one SQLite table and one cached GET |
| 4 | User limits, usage and tracing | [phase-4-user-limits-and-usage.md](phase-4-user-limits-and-usage.md) | Operations, Verification | Budgets, cost attribution, tracing | 7 | S | In-memory limiter and SQLite ledger; usage numbers already come back in every OpenAI response |
| 5 | MCP server + LangChain adapter | [phase-5-mcp-server-and-adapter.md](phase-5-mcp-server-and-adapter.md) | Tools | MCP server and adapter | 8 | M | Tools are thin wrappers over existing backend services; the official SDK and adapter give the pattern |
| 6 | Advanced tools agent | [phase-6-advanced-tools-agent.md](phase-6-advanced-tools-agent.md) | Tools, Orchestration, Verification | LangChain agent, middleware, tool-call guards, safe rendering | 13 | L | `create_agent` and its built-in limit middleware are installed (LangChain 1.7); tools reuse Goal 5; saving drafts reuses the existing upload |
| 7 | Agent review for curators (ASPICE) and prompt router | [phase-7-document-review-orchestration.md](phase-7-document-review-orchestration.md) | Orchestration, Verification, Context | 7A: LangGraph orchestration (`Send` fan-out, gather, independent verifier, bounded retry, progress streaming); 7B: rules-first routing with a structured-output fallback, ordered dispatch | 19 | L + M | `StateGraph`, `Send` and `Command` are installed (LangGraph 1.3); document fetching and parsing already exist; the curator decision stays the existing action |

Effort: S ≈ 1–2 days, M ≈ 2–4 days, L ≈ 5–8 days for one developer.

## The 5-layer harness in this project

![M2 five layers](../../../assets/m2-five-layers.svg)

| Layer | AI service package (after P1) | Backend part | Goals that thicken it |
|---|---|---|---|
| **Context** — what the model sees, who asks | `ai_service/context/` — `identity.py` (`RequestContext`), `sessions.py`, `history.py`, `prompts.py`, `topic_policy.py`, `directory.py`, `scope.py`, `review_documents.py` (numbered paragraphs), `checklists/aspice_swe1.json` | `users` table (source of identity), `topic_profiles`, `review_sets` | 1, 2, 3, 7 |
| **Tools** — what the model may do | `ai_service/tools/` — `registry.py`, `local_tools.py`, `mcp_client.py`, `draft.py` | `app/mcp_server/` (FastMCP) | 5, 6 |
| **Orchestration** — order and stopping | `ai_service/orchestration/` — `chat_pipeline.py`, `assistant.py`, `review/` (state, planner, graph, workflows), `router/` (registry, rules, model stage) | proxy routes call one AI endpoint each; `/api/converse` dispatches routed tasks in order; the review runs as a backend background task | 1, 6, 7 |
| **Verification** — allowed? right? | `ai_service/verification/` — `guards.py`, `isolation.py`, `topic.py`, `tool_guard.py`, `output_numbers.py`, `drafts.py`, `untrusted.py`, `review_checks.py` | `app/limits/` (admission: rate, quota, length), role checks in `deps.py`, the draft-save origin rule | 2, 3, 4, 6, 7 |
| **Operations** — what happened, what it cost | `ai_service/operations/` — `request_id.py`, `events.py`, `usage.py`, `tracing.py` | `audit_log`, `usage_ledger`, `tool_invocations`, `agent_reviews` tables and their APIs | 1, 2, 4, 5, 7 |

`ai_service/llm/` is the model adapter (not a layer). The Milestone 1 document pipeline (`parsers/`, `chunking/`, `vectorstore/`, `retrieval/`, `rag/`, `backend_client.py`) stays where it is as knowledge packages, not layers; P1 §2.1 sets which layers may import them. `ai_service/api/` holds HTTP routes only.

## Execution order

```
P1 ──► P2 ──► P3 ─┐
          └─► P4 ─┴─► P5 ──► P6
                  └─────────► P7A ──► P7B (also needs P6)
```

- P1 first: every later task imports from its packages.
- P2-01 creates `audit_log`, which P3–P7 write to.
- P3 and P4 can run in parallel after P2.
- P5 needs P4-02 (`admit`) so MCP calls are limited like REST calls.
- P6 needs P5-06 (MCP tools in the AI service) and P2/P3 guards.
- P7 needs P3 (topic profile cache and the pure keyword stage) and P4 (admission kind `review`, ledger). Subphase 7A does not use P5 or P6, so it can run in parallel with them. Subphase 7B (prompt router) needs P6-06 and P7-02. Recommended order for one developer: P5 → P6 → P7A → P7B.
- `P2-08`, `P3-09` and `P5-05` change Milestone 1 retrieval and RAG code (see [Changes to Milestone 1 code](#changes-to-milestone-1-code)); P3-09 runs after P2-08, and P5-05 after P2-08 and P5-03.

## Shared decisions (apply to every phase)

| # | Decision | Reason |
|---|---|---|
| D1 | The three processes stay: frontend → backend (only public API) → AI service (internal). | Keeps M1's separation; guardrails can then be enforced at the backend boundary and again inside the AI service. |
| D2 | SQLite stays. New tables: `audit_log`, `topic_profiles`, `usage_limits`, `user_limit_overrides`, `usage_ledger`, `tool_invocations`, `review_sets`, `agent_reviews`. New columns: `curation_requests.set_id`, `documents.origin`. Additive migrations in `backend/app/db.py::init_db`, same pattern as the existing `ALTER TABLE` checks. | Scope rule S1. |
| D3 | `X-User-Id` stays as the user identity. M2 adds a shared `X-Service-Token` between backend and AI service (P2-02); external MCP clients use `MCP_TOKEN`. JWT is M3. | Closes the "anyone on port 8002 can be anyone" gap with one header. |
| D4 | Every guard returns a `GuardVerdict`. A blocked chat returns **200** with a refusal reply and `guard.blocked=true` (the chat stays conversational). Limits return **429**, bad input **422**, missing service token **401**, wrong role **403**. | One envelope the UI can render; HTTP errors only for transport-level failures. |
| D5 | Deterministic stage first, optional LLM stage second, switched by env. | A blocked request costs no model call; the cheap path runs first. |
| D6 | Libraries: `langchain>=1.0` (`create_agent`, middleware, `ToolRuntime`), `mcp>=1.0` (`mcp.server.fastmcp`), `langchain-mcp-adapters>=0.3`, `langsmith`. Installed today: langchain 1.7.0, langgraph 1.3.3, langsmith 0.17.0; `mcp` and `langchain-mcp-adapters` are added in P5-01. P6 and P7 add no Python package; the frontend adds `dompurify` in P6-12. | Record the versions used and check APIs against them. |
| D7 | Offline tests with fakes; real-provider tests marked `@pytest.mark.live`. Frontend tasks are verified with `npm run build` plus manual steps (M1 X12). | Same as M1. |
| D8 | The backend still imports no AI package (`backend/tests/test_isolation.py` keeps banning `ai_service`, `openai`, `langchain*`, `chromadb`). `mcp` is a protocol library and is allowed. | Keeps M1 isolation. |

## Cross-phase contracts

| # | Contract | Owner → users | Shape |
|---|---|---|---|
| C1 | `RequestContext` | P1 → all | `@dataclass(frozen=True) RequestContext(user_id: str, role: str, display_name: str, request_id: str)`. Built only by `context/identity.py::verified_context` from the backend profile. |
| C2 | `GuardVerdict` | P1 → P2, P3, P6 | `GuardVerdict(guard: str, allowed: bool, reason: str \| None, message: str \| None, rules: tuple[str, ...] = ())`. Reasons: `cross_user`, `off_topic`, `topic_unverified`, `no_evidence`, `tool_denied`. |
| C3 | AI reply envelope | P1/P2/P4 → backend, frontend | `{session_id, reply, turns, request_id, guard: {blocked, reason}, usage: {llm_calls, prompt_tokens, completion_tokens, model, tool_calls}}`; assistant adds `tool_trace`, `drafts[]` (`{draft_id, kind, title, filename, content}`), `verification`. The backend adds `quota` before returning to the browser. |
| C4 | Service token | P2 → P3, P4, P5 | Header `X-Service-Token`. AI service checks it on every `/ai/*` route except `/ai/health`. Backend `/api/internal/*` routes accept only this token. |
| C5 | Internal backend endpoints | P2, P3 → AI service | `GET /api/internal/directory` → `[{user_id, display_name}]`; `GET /api/internal/topic-policy` → active profile. |
| C6 | Admission | P4 → P5, P6, P7 | `backend/app/limits/service.py::admit(db, user, kind, message_chars)` raises `TooManyRequests` (429) or `BadRequest` (422); kinds `chat`, `assistant`, `review`, `converse`; called by `/api/chat`, `/api/assistant`, MCP `ask_wiki`, the agent-review start (`review`: curators only, no length check) and `/api/converse` (once per turn; assistant parts then call `require_assistant`). |
| C7 | Ledger write | P4 → P5, P6, P7 | `usage_repo.record(db, user, request_id, endpoint, envelope)` after every AI reply, including blocked ones; endpoints include `review` (one row per review, all model calls summed) and `route` (the router's model call; counts tokens, not requests); outcomes include `partial`. |
| C8 | Audit write | P2 → P3–P7 | `audit_repo.append(db, user_id, role, action, target_type, target_id, details: dict, request_id)`. |
| C9 | `ToolSpec` | P6 → P5 | `ToolSpec(name, min_role, read_only, expose_to_llm, roles, max_arg_chars)`; `roles` (exact list) replaces `min_role` when set, used by `draft_artifact` (`editor`, `knowledge_curator`); role order `viewer < editor < workspace_admin < knowledge_curator < system_admin` for tool gating only. |
| C10 | `RetrievalScope` | P2 → retrieval, RAG, P5-05 | `RetrievalScope(user_id, collections=("user_<id>", "core_kb"))`, created only by `RetrievalScope.for_context(ctx)`. |
| C11 | Review report | P7 → backend, frontend | JSON per [P7 §2.6](phase-7-document-review-orchestration.md#26-verdicts-and-report): `{review_id, workflow, checklist_version, standard, label, partial, documents[{doc_id, filename, title, topic, processes, verdict, reasons, checks, flags}], not_run[], usage}`; no capability level or rating field. |
| C12 | Review progress event | P7 → backend, frontend | `{type: "progress", seq, stage, done, total, status}` per [P7 §2.7](phase-7-document-review-orchestration.md#27-progress-streaming-and-operations); allowlisted fields only, never document text, quotes, prompts or model output. |
| C13 | Route decision | P7B → backend | `POST /ai/route` → `{tasks: [{route, text}] (1–2), decided_by: mode\|role\|rules\|model\|fallback, reason, model_calls, usage}` per [P7 §8.4](phase-7-document-review-orchestration.md#84-model-stage-and-decision-contract); no identity, document ids or tool arguments. |
| C14 | Converse reply | P7B → frontend | `POST /api/converse` → `{session_id, request_id, route: {decided_by, routes}, parts: [{route, status, …handler fields}], partial, quota}` per [P7 §8.5](phase-7-document-review-orchestration.md#85-backend-dispatch-and-ordered-merge); parts in decision order. |

## Changes to Milestone 1 code

Milestone 1 is complete ([report](../../../reports/Milestone1-report.md)). M2 changes five of its contracts in the existing code.

| M1 item (code) | M1 contract | Changed by | New contract |
|---|---|---|---|
| [P0 §3.4](../milestone_1/phase-0-architecture-environment.md#34-ai-service-http-api-ai-port-8002) `POST /ai/retrieve` (`AI/ai_service/api/routes_retrieve.py`) | body `{user_id, query, strategy, k, where?}` | P2-08 | body `{query, strategy, k, where?}`; identity from `X-User-Id` + `X-Service-Token`; `user_id` in body → 422 |
| P0 §3.4 `POST /ai/rag/query` (`api/routes_rag.py`, `rag/chain.py::answer_question`; caller `backend/app/ai_client.py::rag_query`) | body `{user_id, question, strategy, k}` | P2-08 | body `{question, strategy, k, session_id?}`; same identity rule; reply gets the C3 envelope |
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
| M2-R6.1 Role-filtered tool registry | P6 §2.1 | P6-01 |
| M2-R6.2 Identity via `ToolRuntime` | P6 §2.1 | P6-01 |
| M2-R6.3 Domain tools | P6 §2.1 | P6-01, P6-02 |
| M2-R6.4 Tool-call guard middleware | P6 §2.3 | P6-03 |
| M2-R6.5 Agent with budgets and memory | P6 §2.4 | P6-04 |
| M2-R6.6 Numeric output verification | P6 §2.3 | P6-05 |
| M2-R6.7 Assistant endpoints | P6 §2.5 | P6-06 |
| M2-R6.8 Offline + live tests | P6 §2.7 | P6-07, P6-09 |
| M2-R6.9 Assistant UI toggle and draft cards | P6 §2.5 | P6-08, P6-13 |
| M2-R6.10 Draft tool (editor, curator) | P6 §2.2 | P6-10 |
| M2-R6.11 Draft validation | P6 §2.2, §2.3 | P6-10 |
| M2-R6.12 Save draft to workspace | P6 §2.5 | P6-11, P6-13 |
| M2-R6.13 SVG export | P6 §2.5 | P6-13 |
| M2-R6.14 Safe rendering | P6 §2.6 | P6-12 |
| M2-R3.10 Pure keyword verdict, ASPICE terms | P3 §2.3 | P3-01, P3-04 |
| M2-R4.8 Admission kinds `review`, `converse`; ledger endpoints `review`, `route` | P4 §2.2, §2.3 | P4-02, P4-03, P4-04 |
| M2-R7.1 Review roles | P7 §2.1 | P7-01, P7-02, P7-11 |
| M2-R7.2 Review sets | P7 §2.1 | P7-01 |
| M2-R7.3 Agent review start and background run | P7 §2.1 | P7-02 |
| M2-R7.4 Review graph | P7 §2.3 | P7-08, P7-13 |
| M2-R7.5 Topic fit | P7 §2.4 | P7-06 |
| M2-R7.6 Process classifier | P7 §2.4 | P7-06 |
| M2-R7.7 Checklist and planner | P7 §2.2 | P7-04, P7-05 |
| M2-R7.8 Untrusted document text | P7 §2.4 | P7-03, P7-06 |
| M2-R7.9 Deterministic merge | P7 §2.2, §2.3 | P7-05, P7-08 |
| M2-R7.10 Quote and support verification | P7 §2.5 | P7-07 |
| M2-R7.11 Bounded retry and budgets | P7 §2.3, §2.5 | P7-05, P7-08 |
| M2-R7.12 Verdict rules | P7 §2.6 | P7-09 |
| M2-R7.13 Report without capability level | P7 §2.6 | P7-09 |
| M2-R7.14 No decision by the review | P7 §2.3 | P7-08 |
| M2-R7.15 Review endpoint and progress | P7 §2.7 | P7-02, P7-10 |
| M2-R7.16 Review operations | P7 §2.7 | P7-02, P7-10 |
| M2-R7.17 Evaluation set | P7 §2.8 | P7-12 |
| M2-R7.18 Workflow record | P7 §2.2 | P7-04, P7-08 |
| M2-R7.19 Review UI | P7 §2.1, §5 | P7-11, P7-13 |
| M2-R7.20 Route registry, role-filtered | P7 §8.3 | P7-14 |
| M2-R7.21 Rule stage first | P7 §8.3 | P7-14 |
| M2-R7.22 Model routing stage | P7 §8.4 | P7-15 |
| M2-R7.23 Router without side effects or authority | P7 §8.4, §8.5 | P7-15, P7-16 |
| M2-R7.24 Ordered dispatch and merge | P7 §8.5 | P7-16 |
| M2-R7.25 Review proposals | P7 §8.6 | P7-17 |
| M2-R7.26 Router operations | P7 §8.4, §8.5 | P7-15, P7-16 |
| M2-R7.27 Router UI | P7 §8.7 | P7-18 |
| M2-R7.28 Router evaluation set | P7 §8.8 | P7-19 |

Every task in the phase plans lists its `Traces:` requirement IDs, so the matrix can be checked in both directions.

## Task ID and commit convention

`TASK-M2-P<phase>-<nn>` (e.g. `TASK-M2-P2-04`). Commit subject: `<type>(<scope>): <description> [TASK-M2-P2-04]` (CLAUDE.md rules: atomic, ≤ 72 characters, imperative).

## Test data locations

| Folder | Holds | Phase |
|---|---|---|
| `AI/tests/test-assets/m2-guardrails/` | `cross_user_cases.json`, `topic_cases_<profile>.json` | P2, P3 |
| `AI/tests/test-assets/m2-tools/` | scripted tool-call transcripts, CAN frame sets, draft cases | P6 |
| `AI/tests/test-assets/m2-review/` | review fixtures (requirements, meeting minutes, off-topic, injection), labelled evaluation set | P7 |
| `AI/tests/test-assets/m2-router/` | `router_cases.json` (labelled routing messages, EN + VI) | P7B |
| `AI/tests/test-scripts/` | `test_layers.py`, `test_isolation_guard.py`, `test_topic_guard.py`, `test_assistant.py`, `test_review_graph.py`, `test_router_rules.py`, … | all |
| `backend/tests/` | `test_audit.py`, `test_topics_api.py`, `test_limits.py`, `test_mcp_server.py`, `test_reviews_api.py`, `test_converse_api.py`, … | P2–P7 |
| `Knowledge/Core-KB/glossary/` | `embedded_autosar_glossary.json` (curated seed data) | P6 |

## Open questions

| # | Question | Proposed default | Plan |
|---|---|---|---|
| 1 | Should a cross-user attempt return 200 with a refusal (conversational) or 403? | 200 + refusal + audit row (D4) | P2 |
| 2 | Topic judge failure: refuse (`closed`) or allow (`open`)? | `closed` | P3 |
| 3 | Default active topic profile on a fresh install? | `embedded_engineering` | P3 |
| 4 | Default per-role limits (see P4 §2.1) acceptable for the model gateway budget? | Viewer 10 req/min, 100/day; editor 20/min, 300/day | P4 |
| 5 | Should `ask_wiki` be offered to the assistant agent? | No (it would nest a model call); MCP clients only | P5, P6 |
| 6 | Is the model gateway able to pass `tools` for the chat key? | Verify in P6-09 before the demo; assistant mode reports "unsupported" otherwise | P6 |
| 7 | Are the review verdict rules right (content issues above 10% of requirement paragraphs; BP3–BP6 not blocking)? | Keep them; tune after the P7-12 evaluation run | P7 |
| 8 | Who labels the review evaluation documents, and should anonymised real project documents be added? | Synthetic documents labelled by a curator; real documents later | P7 |
| 9 | May a `system_admin` start a review when only one curator exists? | Not in M2 | P7 |
| 10 | May the checklist reuse text from the ASPICE standard? | No: the team's own wording with base practice ids only; confirm the licence terms before sharing outside the team | P7 |
| 11 | Default chat mode for roles with more than one route: Auto or Chat? | Auto | P7B |
| 12 | Should the router use a smaller model than chat? | Same model in M2; `ROUTER_MODEL` ready, switch only if routing accuracy holds | P7B |
