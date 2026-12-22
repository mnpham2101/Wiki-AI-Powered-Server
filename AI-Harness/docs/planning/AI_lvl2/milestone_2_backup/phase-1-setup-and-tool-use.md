# Phase 1 — Setup, configuration & tool use (Milestone 2)

> Gap-analysis sections: §1.1 Basic Setup & Authentication, §1.3 Tool Use (Function Calling), plus §2.1 recommendation #4 and the §3 rows "Gemini multi-provider support", "Ports-and-adapters architecture" and "MCP protocol server" · M1 source plans: [Phase 0](../milestone_1/phase-0-architecture-environment.md) (§2 D3/D5/D7/D9, §3.2 env, §3.4 AI API, §3.8 fakes), [Phase 1B](../milestone_1/phase-1b-ai-connection-chat.md) (client factories, `AIClient`), [Phase 4](../milestone_1/phase-4-chroma-vector-store.md) (`BackendClient`, `ai/api/deps.py`) · Capstone reference: `backend-backup/app/config.py`, `app/api/{deps,defaults,ports,app,routes_mcp,routes_health}.py`, `app/vectorstore/{providers,settings,embedding_tool}.py`, `backend-backup/tests/api/{fakes,conftest,test_streaming_and_mcp}.py`

## 1. Introduction

### What this phase changes and why

Phase 1 lays the base that the other five M2 phases plug into. It covers three areas.

**Configuration and providers**

- Each service keeps one typed settings object, as in M1. M2 adds the capstone's `from_env(env=None)` constructor, so tests can pass a dict instead of patching `os.environ`.
- New env vars cover provider selection, Qdrant, MCP and the tool loop.
- A single `resolve_providers()` replaces two things:
  - M1's single hard-wired course gateway.
  - The capstone's three contradictory key heuristics: `config._valid_api_key`, `defaults._has_valid_openai_key` and `vectorstore.providers._has_valid_openai_key`. They disagree on what counts as a valid key, and they also disagree on whether Gemini or OpenAI wins.

**Ports and dependency injection (scaffold only)**

- `AI/ai/ports.py` declares the Protocols `LLM`, `Embedder`, `VectorIndex`, `Retriever`, `Reranker` and `ToolCallingLLM`.
- An `AIDeps` bundle is built by `build_default_deps()` from lazy adapters and passed to `create_app(deps=None)`. This follows the capstone's `Deps` / `build_default_deps` / `LazyRetriever` pattern.
- The concrete adapters are not built here:
  - P2 builds the LLM adapters.
  - P3 builds the Embedder and VectorIndex adapters.
  - P5 builds the Retriever and Reranker adapters.
- M1's factories, such as `get_openai_client(override, settings)`, are not deleted. They become constructors used inside those adapters (D3).

**Tool use**

- Both service-to-service clients (`AIClient`, `BackendClient`) move from `requests` to `httpx`.
- One tool registry in the backend serves two consumers:
  - **MCP JSON-RPC server** at `POST /api/mcp`. It is on the backend because the backend is the only public surface (D1). It carries the capstone's 6 tools.
  - **OpenAI function-calling loop** in the AI service. It uses `tools=[...]`, `tool_choice` and `message.tool_calls`.
- The capstone had MCP but no function calling (gap §1.3 GAP, recommendation #4). M2 has both, and both share one schema source and one execution path.

Correction to the gap analysis: §1.3 says the capstone "uses httpx instead of requests". The code does not support this. The capstone is one process with no outbound HTTP calls, and `httpx==0.27.2` appears only in `requirements.txt`, where the FastAPI `TestClient` needs it. M2's httpx clients are therefore a new design, not a port.

### Inputs

| Input | From |
|---|---|
| `AISettings` / `BackendSettings` + `get_settings()`; single `AI-Harness/.env`; model-scoped keys `LLM_API_KEY` (chat) and `EMBEDDING_API_KEY` (embeddings), `LLM_BASE_URL` | M1 P0-02, P0-07 |
| SDK factories `get_openai_client`, `get_embedding_client`, `get_chat_model`, `get_embeddings`, `get_chroma_embedding_function`; `check_connection`; SDK fakes in `AI/ai/llm/fakes.py` | M1 P1B-01…04 |
| `AIClient(base_url, http=requests, timeout)` and `AIServiceError`; `BackendClient(base_url, http=requests, timeout)`; `X-User-Id` identity (M1 D5, X11) | M1 P1B-09, P4-14 |
| SQLite `users` table with roles; files service (upload/list/view) | M1 P0-04, P1A |
| Capstone patterns: `Settings.from_env`, `Deps`, `build_default_deps`, `Lazy*` wrappers, `providers.get_store` + `reset_providers`, `routes_mcp.mcp_endpoint`, `tests/api/fakes.py`, `make_client(**ports)` fixture | `backend-backup/` |

### Outputs

| Output | Used by |
|---|---|
| `AISettings.from_env(env)`, `BackendSettings.from_env(env)`; env vars `LLM_PROVIDER`, `EMBEDDING_PROVIDER`, `VECTOR_BACKEND`, `QDRANT_PATH`, `QDRANT_COLLECTION`, `EMBEDDING_DIM`, `GEMINI_API_KEY`, `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `LOCAL_EMBEDDING_MODEL`, `LLM_TIMEOUT_S`, `HTTP_TIMEOUT_S`, `TOOL_LOOP_MAX_ROUNDS`, `MCP_ENABLED` | all phases |
| `AI/ai/providers.py::resolve_providers(settings) -> ProviderChoice` (chat provider, embedding provider, embedding model and dimension, vector backend) | P2, P3, `/ai/health` |
| `AI/ai/ports.py` Protocols; `AI/ai/deps.py::AIDeps`, `build_default_deps`, `get_deps`, `reset_providers`; `backend/app/deps.py::BackendDeps` | P2, P3, P5, P6 |
| `httpx`-based `AIClient` and `BackendClient` (sync + async variants, shared per process) | P2 (SSE proxy), P4, P6 |
| `backend/app/tools/registry.py` (`ToolSpec`, `ToolRegistry`); `POST /api/mcp`; `POST /api/assistant` → `POST /ai/assistant`; `AI/ai/tools/loop.py::run_tool_loop`; SQLite table `tool_invocations` | external MCP clients, frontend, P6 |
| Port fakes `FakeLLM`, `FakeToolCallingLLM`, `FakeEmbedder`, `FakeVectorIndex`, `FakeRetriever`, `FakeReranker`; `FakeOpenAIClient` with scripted `tool_calls`; backend `FakeAIClient` and `httpx.MockTransport` helpers; `make_client(**ports)` fixture | every phase's tests |

MCP tool map. The capstone tool names are kept for parity. Their meaning is narrowed to the M2 user model, where a user's "workspace" is their own documents plus `core`.

| Tool | Min role (BE-05 §5.4) | Forwards to | Offered to function calling |
|---|---|---|---|
| `workspace_search` | viewer | `AIClient.retrieve` → `POST /ai/retrieve` (P5). Returns ranked evidence only. | yes (default) |
| `query_workspace` | viewer | `AIClient.ask` → `POST /ai/rag/query` (P6). Returns an answer, sources and citation flags. | no (it would nest an LLM call; open question 1) |
| `upload_document` | editor | backend files service (save + SQLite row) → P4 human chunk-review gate. Never embeds directly. | no (MCP only) |
| `list_workspaces` | viewer | SQLite: the caller's own workspace + `core`, with document counts | yes |
| `get_workspace_data` | viewer | SQLite `documents` rows for the caller or `core`. Any other id → "not found". | yes |
| `health_check` | viewer | `/api/health` aggregate, which includes `/ai/health` | yes |

### What stays unchanged from M1

- Three processes and the call direction (D1). The frontend calls only `/api/*`. The AI service stays internal.
- One `AI-Harness/.env`.
- Separate, model-scoped chat and embedding keys, with no fallback between them. The capstone used one `OPENAI_API_KEY` for both, which fails on the course gateway with a 403.
- The rule that no key value is ever printed or logged.
- SQLite via `sqlite3` (D2). The new `tool_invocations` table is an addition.
- `X-User-Id` identity, and the 404 rule for another user's data.
- Log format `event=<area.action> key=value` and logger naming.
- Backend isolation: `backend/app` imports no AI package. The guard test is extended, not removed.
- M1's course factories and SDK fakes. They are kept and wrapped, not deleted (D3).
- Offline tests by default, with real-provider tests behind `@pytest.mark.live` (D7).

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | Settings object | Frozen `AISettings` / `BackendSettings` built by `get_settings()` from `os.getenv`, 9 AI fields | Same two dataclasses gain `from_env(env=None)`; `get_settings()` kept as a thin wrapper; key fields use `repr=False` | Tests build settings from a plain dict with no env patching. Keys cannot leak through `repr` in tracebacks. Kept from M1: one object per service. The capstone has three overlapping ones (`app/config.py` globals that create directories at import, `api/deps.Settings`, `vectorstore/settings.VectorStoreSettings`). | §1.1 "loaded via Settings.from_env()" (MATCH); `app/api/deps.py::Settings.from_env`, `app/vectorstore/settings.py::VectorStoreSettings.from_env(env)` | BE-17 |
| 2 | Env var set | §3.2 list: gateway URL, two model-scoped keys, `CHROMA_PATH`, models, ports | Adds provider selectors, Gemini and local-model names, `VECTOR_BACKEND` (`qdrant` default, `chroma` kept), `QDRANT_PATH` (`AI/data/qdrant`), `QDRANT_COLLECTION` (`harness_chunks`), `EMBEDDING_DIM`, timeouts, `TOOL_LOOP_MAX_ROUNDS`, `MCP_ENABLED`; P4's `PDF_PARSER`, `CHUNK_STRATEGY`, `CHUNK_TARGET_TOKENS`, `CHUNK_MAX_TOKENS`; P5's `RERANKER_MODEL` | Every adapter can be selected by env without code edits. Kept from M1: separate chat and embedding keys. The capstone's single `OPENAI_API_KEY` cannot work with model-scoped gateway keys. | §1.1 `OPENAI_API_KEY`, python-dotenv; `app/config.py` | AI-19, AI-21, BE-17 |
| 3 | Provider auto-detection | None. Gateway only; a missing key raises `LLMNotConfiguredError` on first use. | `resolve_providers(settings)`. An explicit `LLM_PROVIDER` / `EMBEDDING_PROVIDER` wins. Otherwise chat tries gateway → Gemini → offline, and embeddings try gateway → Gemini → local (only if `sentence_transformers` is importable) → none. Detection is by key presence, not prefix guessing. Result logged as `event=providers.resolved` with booleans only. | One deterministic answer shared by wiring, `/ai/health` and the MCP `health_check`. The capstone has three heuristics that contradict each other (one requires `sk-`/`AIza` and ≥ 20 chars, one accepts any non-empty string, one requires `sk-`/`openai_`), and its provider order is Gemini first in `build_default_deps` but OpenAI first in `Settings.from_env`. A fake is never auto-selected (M1 rule). | §3 "auto-detection of available keys"; `app/api/defaults.py::build_default_deps`, `app/vectorstore/providers.py::get_embedder`, `app/config.py::_valid_api_key` | AI-19, AI-21, BE-17 |
| 4 | Embedding dimension | Chroma infers the dimension; the model is fixed (`text-embedding-3-small`, 1536) | `ProviderChoice.embedding_dim` is derived from the resolved provider and model (1536 / 3072 / 384). `EMBEDDING_DIM` is only a validated override. P3 checks it against `harness_chunks` at startup. | Prevents a silent vector-size mismatch. The capstone's `VectorStoreSettings` defaults to 3072 for every provider, while `text-embedding-3-small` returns 1536. | §1.5 model row; `app/vectorstore/settings.py` (`DEFAULT_EMBEDDING_DIM = 3072`) | AI-21 |
| 5 | Ports (Protocols) | None. Callers import concrete factories from `ai.llm.client`. | `AI/ai/ports.py`: `LLM`, `ToolCallingLLM`, `Embedder`, `VectorIndex`, `Retriever`, `Reranker`, with method shapes only. Owned by the consumer; adapters satisfy them structurally. M1 factories become adapter internals (D3). | Gateway, Gemini, local, Qdrant and Chroma can be swapped without touching callers. Each phase is testable against a fake of the port it consumes. Both course and capstone stacks stay demonstrable. | §3 "Ports-and-adapters architecture"; `app/api/ports.py` (`LLMClient`, `Retriever`, …), `app/vectorstore/embedder.py::Embedder` | AI-19, CORE-01 (prep) |
| 6 | DI bundle and app factory | Per-route `Depends(get_chroma_client / get_backend_client / get_embedding_service)` overridden through `dependency_overrides`; `create_app()` takes no arguments | `AIDeps` dataclass (settings + ports; `None` means not wired, and routes answer a clear 503) on `app.state.deps`; `create_app(deps=None)`; `get_deps(request)`. The backend gets `BackendDeps` (settings, db, `ai_client`, `tool_registry`). | Wiring lives in one place, so tests and production differ only in the deps passed. Partial wiring makes route tests small. A misconfigured port gives an explicit error instead of a crash. | §3 ports row; `app/api/deps.py::Deps`, `app/api/app.py::create_app(deps)` | BE-17, CORE-09 |
| 7 | Lazy wiring and singletons | Clients are built when a factory is called; the Chroma client is per dependency call | `build_default_deps()` returns lazy adapters that are resolved on first use. The Qdrant local client is one cached instance per process (the folder is locked); `reset_providers()` clears it for tests. Importing either app opens no database, reads no key and makes no network call. | The service boots and `/health` answers with no keys at all. Tests import freely. The Qdrant file lock is respected. | `app/api/defaults.py::LazyRetriever`, `LazyRenderer`, `LazyWorkspaceStore`; `app/vectorstore/providers.py::get_store` (`lru_cache`), `reset_providers` | BE-17 |
| 8 | Health reporting | `/ai/health` → `{status, service, chat_model}`; `/api/health` is static | `/ai/health` adds the resolved `llm_provider`, `embedding_provider`, `vector_backend`, a real `vector_index_ok` probe and `*_key_set` booleans. `/api/health` adds AI reachability through `AIClient`. The MCP `health_check` returns the same data. | One truthful status for the UI, MCP clients and operators. The capstone's health check accepts any non-empty key as valid, reports a `"fake"` embedder, and its MCP `health_check` hard-codes `vector_store_ok: True`. | `app/api/routes_health.py`, `app/api/routes_mcp.py` (`health_check`) | BE-14, BE-17 |
| 9 | Service-to-service HTTP | `AIClient` and `BackendClient` take `http=requests` (`http.request(...)`, a single timeout, `requests.RequestException` → `AIServiceError(503)`) | Both use `httpx.Client`, plus `httpx.AsyncClient` for async and streaming. Each is created once per process in deps, with `httpx.Timeout(connect, read)` and keep-alive pooling. `http=` injection is kept, so a FastAPI `TestClient` (itself an `httpx.Client`) or `httpx.MockTransport` can be passed. `httpx.HTTPError` → `AIServiceError(503)`. | Pooled connections, separate connect and read timeouts, response streaming that P2's SSE proxy needs, async support for P2, and offline transport mocks. One HTTP library instead of two, since httpx was already a test dependency. The capstone made no such calls, so this is new. | §1.3 "requests → httpx" (BEYOND); capstone: `httpx` only in `requirements.txt` | AI-22 (timeouts), BE-17 |
| 10 | Tool registry | None | `backend/app/tools/registry.py`: `ToolSpec(name, description, args_model, min_role, expose_to_llm, handler)`. The JSON Schema is generated once from the pydantic `args_model` and rendered both as the MCP `inputSchema` and as the OpenAI `function.parameters`. Handlers call the same service functions as the REST routes. | Each schema is defined once, which fixes the CORE-06 complaint that "tool definitions are duplicated". Arguments are validated by pydantic. It also removes the capstone's hack of calling `routes_query.query` with a fabricated `_FakeApp` request. | §1.3 `json.loads` (MATCH); `app/api/routes_mcp.py::_tool_schema`, `_FakeApp` | CORE-06, AI-10 |
| 11 | MCP JSON-RPC server | None | Backend `POST /api/mcp`, JSON-RPC 2.0, protocol `2024-11-05`: `initialize`, `tools/list`, `tools/call`, `ping`. `notifications/*` are acknowledged with no body. Tool failures return `result.isError = true`. Protocol errors use -32601, -32602 and -32002 (not wired). Disabled by `MCP_ENABLED=false`. | External MCP clients and agents can search, ask, upload and inspect through the one public API. This gives parity with the capstone's 6 tools. The capstone answered notifications with an error object. | §1.3 "MCP protocol: 6 JSON-RPC tools" (BEYOND); `app/api/routes_mcp.py::mcp_endpoint`; `tests/api/test_streaming_and_mcp.py::test_mcp_tools_list_and_call` | AI-10 (hand-rolled; FastMCP → M3), CORE-06 |
| 12 | MCP tool semantics and isolation | n/a | The caller comes from `X-User-Id`. `workspace_id` must be the caller's id or `core`; anything else → "not found". `min_role` is checked per tool. `workspace_search` returns evidence only. `upload_document` enters the review gate. See the tool map in §1. | Closes a cross-user leak: the capstone's `list_workspaces` returns every workspace and its files to any caller, and it has no caller identity at all. Its `workspace_search` also runs the full answer path, the same as `query_workspace`. With these rules, tools obey the same rules as REST. | `app/api/routes_mcp.py` (`list_workspaces`, `workspace_search`) | AI-23.1, BE-05 §5.3–5.4, CORE-08 |
| 13 | OpenAI function calling | None (chat only) | `AI/ai/tools/loop.py::run_tool_loop`: `chat.completions.create(model, messages, tools=[...], tool_choice="auto" or a forced function)` → read `response.choices[0].message.tool_calls` → `json.loads(tc.function.arguments)` → execute → append `{"role": "tool", "tool_call_id", "content"}` → repeat up to `TOOL_LOOP_MAX_ROUNDS` (default 4). Entry: `POST /api/assistant` → `POST /ai/assistant`. The SDK call sits behind `ToolCallingLLM`, implemented by P2's OpenAI-compatible adapter. | Closes the §1.3 GAP (recommendation #4) with the taught API. The LLM picks from the same registry the MCP server serves. A forced `tool_choice` gives a "search mode" demo. | §1.3 `tools=[...]`, `tool_choice`, `message.tool_calls` (GAP); §2.1 #4 | AI-10 |
| 14 | Tool execution path and guardrails | n/a | The loop executes each call by sending `tools/call` to the backend's own `/api/mcp` through `BackendClient`, with the end user's `X-User-Id`. The backend offers only tools that the role allows and have `expose_to_llm`, then re-checks role and arguments. The loop rejects names it did not offer. Bad JSON arguments become an error tool message, not a crash. Each call has a timeout. | One execution and audit path for both consumers. A hallucinated or injected tool call cannot escalate privileges because the backend denies it, even if the AI layer is bypassed. Write tools are not offered to the LLM by default. | §1.3; `app/api/routes_mcp.py` (no role checks) | AI-23.1, AI-23.4 |
| 15 | Tool audit trail | Log lines only (`event=…`) | New SQLite table `tool_invocations(id, user_id, tool, via 'mcp' or 'function_calling', args_digest, ok, error, duration_ms, created_at)` + log `event=tool.called`. Arguments are stored as a digest and size, never raw (base64 uploads). | A queryable record of who ran which tool. SQLite is kept from M1 (D2); the capstone has no audit for tools. | §3 "MCP protocol server"; none in capstone | AI-23.5, BE-03 |
| 16 | Test fakes | SDK-level fakes in `AI/ai/llm/fakes.py` (`FakeOpenAIClient`, `FakeEmbeddings`, `FakeEmbeddingFunction`, `FakeChatModel`) | Kept. M2 adds:<br>• Port fakes (`FakeLLM`, `FakeToolCallingLLM`, `FakeEmbedder`, `FakeVectorIndex`, `FakeRetriever`, `FakeReranker`). They record calls, raise scripted errors and set `loop_flags` via `on_event_loop()`, which proves that blocking work runs off the event loop.<br>• `FakeOpenAIClient` scripts `tool_calls` replies and records `tools` / `tool_choice`.<br>• `make_client(**ports)` fixture; backend `FakeAIClient`; `httpx.MockTransport` helpers. | Offline, deterministic tests with no mocking framework. A port left out is "not wired", so tests prove the 503 path. | §3 "tests use fakes"; `tests/api/fakes.py` (`FakeLLM`, `FakeRetriever`, `on_event_loop`), `tests/api/conftest.py::make_client` | BE-13 (offline CI) |
| 17 | Dependency profile | `AI/requirements.txt` holds course libraries only; `httpx` is test-only; backend uses `requests` | `httpx` becomes a runtime dependency in both services. `qdrant-client` becomes core (used by P3). An optional `requirements-optional.txt` holds `google-generativeai`, `langchain-google-genai` and `sentence-transformers`; auto-detection checks importability. The backend isolation guard also bans `qdrant_client`, `google` and `sentence_transformers`. | The default install stays light, and a missing optional package downgrades the provider choice instead of breaking boot. The backend stays AI-free. | §1.1 library rows; `backend-backup/requirements.txt` | BE-17 |
| 18 | Key smoke test | `AI/scripts/check_llm_key.py` checks chat + embedding on the gateway and never prints keys | Also prints the resolved providers and runs one forced `tool_choice` call. This proves the gateway passes `tools` through for the chat key. Same no-secret output rule. | Verifies function-calling support on the real gateway before the live tests depend on it. Kept from M1. | §1.1 `OpenAI()` client (MATCH) | AI-19 |

## 3. Data paths — M1 vs M2

![Phase 1 — tool use: M1 vs M2](../../../assets/phase-1-tool-use.svg)

- In M1 the harness has no tool surface. The only LLM path is text in and text out through `/api/chat` → `/ai/chat`, and external agents cannot call the system.
- M2 adds two tool consumers over one backend registry:
  - An external MCP client calls `POST /api/mcp`.
  - The frontend's assistant mode calls `POST /api/assistant`, which runs the OpenAI function-calling loop in the AI service.
- Every tool call is executed and role-checked in the backend and recorded in SQLite `tool_invocations`. The AI loop reaches the backend over `httpx` with the end user's `X-User-Id`, so the LLM never holds more rights than the user.
- Read tools forward to the AI service's retrieval (P5) and RAG (P6) endpoints. `upload_document` stops at the P4 review gate.

![Phase 1 — configuration and adapter wiring: M1 vs M2](../../../assets/phase-1-config-wiring.svg)

- In M1, routes call concrete factories (`get_openai_client(override, settings)`) that always target the course gateway and Chroma. Tests swap pieces through `override=` or `dependency_overrides`.
- In M2, `from_env` → `resolve_providers` → `build_default_deps` produces one `AIDeps` bundle of lazy ports on `app.state.deps`. Adapters are chosen by env or auto-detection: gateway/Gemini, gateway/Gemini/local, Qdrant/Chroma.
- Tests replace the whole bundle with `create_app(AIDeps(settings, llm=FakeLLM(), …))`. Ports left out answer 503 "not wired".
- The backend gets the same shape (`BackendDeps`), with shared `httpx` clients instead of a `requests` module.

## 4. Dependencies, risks and open questions

### Depends on

- **M1 implemented first:** P0 (config, SQLite, health), P1B (factories, SDK fakes, `AIClient`), P4 (`BackendClient`), P1A (users, roles, files service). This phase rewrites those clients and wiring; it does not replace their behaviour.
- **Interfaces this plan assumes from other M2 phases:**
  - **P2** implements `ToolCallingLLM.complete_with_tools(messages, tools, tool_choice, timeout) -> AssistantTurn(content, tool_calls)` on its OpenAI-compatible adapter. Inside that method it calls `chat.completions.create(..., tools=, tool_choice=)`. The Gemini adapter declares `supports_tools = False`, and `/api/assistant` then answers 501. P2's SSE proxy uses this phase's `httpx.AsyncClient`.
  - **P3** provides the `Embedder` (`embed(texts)`, `dim`) and `VectorIndex` adapters. The method set is P3's (README contract C3): `upsert(records)`, `delete(filters)`, `search(vector, k, scope, filters=None)`, `iter_chunks(scope, filters=None)`, `count(filters)`, `stats()`, `ping()`. P3 also validates `ProviderChoice.embedding_dim` against `harness_chunks`.
  - **P4** accepts an upload from `upload_document` into the human chunk-review gate.
  - **P5** exposes `POST /ai/retrieve` with a user-scoped filter (user + core). The backend gets `AIClient.retrieve` for `workspace_search`. This reverses M1 decision X14, which did not add it.
  - **P6** keeps `POST /ai/rag/query` (answer, sources, citation flags) for `query_workspace`.

### Risks

| Risk | Mitigation |
|---|---|
| The course gateway (LiteLLM) may not pass `tools` / `tool_choice` through for the model-scoped chat key | Extended `check_llm_key` (row 18) and a `@pytest.mark.live` test. If it fails, the assistant endpoint reports "unsupported" and MCP still works. |
| Prompt injection in retrieved text triggers tool calls | Only read-only tools are offered to the LLM by default. The backend re-checks role and arguments. Rounds and per-call timeouts are capped. Every call is audited. |
| Qdrant local mode locks its folder: uvicorn `--reload`, a second worker or parallel tests will fail | One cached client per process. Tests use `tmp_path` or `:memory:` with `reset_providers()`. Run a single worker in M2. |
| Lazy wiring hides a misconfiguration until the first request | `resolve_providers()` runs at startup without network access and `/ai/health` reports the result. `check_llm_key` gives an explicit probe. |
| M1 tests are written against `requests` fakes | The `http=` injection seam is kept. Only the fake transport changes (`httpx.MockTransport` or `TestClient`), and the client API shape stays the same. |
| A capstone heuristic is copied by accident (key-prefix checks, Gemini-first order) | One resolver with a decision table tested from a dict env. The capstone helpers are not ported. |

### Open questions for the user

1. **Toolset for function calling.** Should the LLM also be offered `query_workspace` (which nests an LLM call) or `upload_document`? The default proposed here is read-only: `workspace_search`, `list_workspaces`, `get_workspace_data`, `health_check`.
2. **MCP transport.** The capstone used plain HTTP POST JSON-RPC, and M2 keeps it. Desktop MCP clients usually speak stdio or Streamable HTTP. Is a small stdio bridge script wanted in M2, or is it left for FastMCP in M3?
3. **MCP caller authentication.** `X-User-Id` is localhost trust (M1 X11). Should M2 add an optional shared `MCP_TOKEN` for external clients until JWT arrives in M3?
4. **Provider order.** This plan uses gateway → Gemini → offline for chat and gateway → Gemini → local for embeddings (D5). Confirm. Also confirm that "offline" for chat means a 503 "LLM not configured", not a local LLM.
5. **Entry point for assistant mode.** Should it be a separate `POST /api/assistant`, as proposed, or a `mode: "tools"` flag on the existing `/api/chat`?

### Milestone 3 next steps

- Replace the hand-rolled `/api/mcp` with FastMCP plus the LangChain MCP adapter, generating tools from the same registry (AI-10, CORE-06). Add `generate_tip`, `evaluate_answer` and `update_knowledge`.
- Run the tool loop as a LangGraph `ToolNode`, with role checks held in graph state (AI-23.1).
- Replace `X-User-Id` with JWT/OAuth, and add service-to-service tokens for AI → backend calls.
- Route LLM calls through a Redis/Celery queue with a concurrency limiter, and fall back to another provider on a 429 (AI-19, AI-22).
- Add a Docker compose single-command start (BE-17).
- Move to PostgreSQL with RLS in place of SQLite.
