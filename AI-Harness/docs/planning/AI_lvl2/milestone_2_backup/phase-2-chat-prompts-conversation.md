# Phase 2 — Chat completions, prompt templates & continuous conversation (Milestone 2)

> Gap-analysis sections: §1.2 API calls (chat completions) · §1.9 Prompt templates · §1.10 Continuous chatbot · M1 source plans: [phase-1b](../milestone_1/phase-1b-ai-connection-chat.md) (client factories, `ask_once`, `ChatSession`, `SessionStore`, `/ai/chat`, `/api/chat`), [phase-6](../milestone_1/phase-6-integration-use-cases.md) (P6-03 `RAG_PROMPT`), [phase-0 §3.3–§3.5](../milestone_1/phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6) · Capstone reference: `backend-backup/app/api/ports.py`, `api/defaults.py`, `api/deps.py`, `api/routes_stream.py`, `api/routes_sessions.py`, `app/session_context/`, `app/prompts/`, `tests/prompts/`, `tests/session_context/`

## 1. Introduction

### What this phase changes and why

M1 (Phase 1B) connects one OpenAI-compatible client to the course gateway. Chat is blocking, and an in-memory `ChatSession` resends the full history every turn and trims it with `tiktoken`. M1 Phase 6 hard-codes a single RAG prompt.

The capstone brings the parts M1 lacks:

- an LLM port with OpenAI and Gemini adapters and a `stream()` method;
- an SSE answer endpoint;
- a versioned prompt registry with four modes, a delimited context block and snapshot tests;
- a consent-gated session-context store with a 24-hour expiry.

The capstone also had gaps of its own:

- Every question was answered on its own: no multi-turn history and no `tiktoken`.
- There was no `AsyncOpenAI`.
- `stream` was not part of its `LLMClient` Protocol.
- The condensed session context was written but never read back, and nothing ever purged it.

Phase 2 combines the two in four moves:

1. **LLM port and adapters.** One `LLM` Protocol, with the course gateway as the default adapter, Gemini as an optional one, and typed errors. M1's visible retry and model-scoped keys are kept.
2. **Streaming end to end.** `stream=True` runs from the provider through the AI service (SSE) and the backend relay to the browser. `AsyncOpenAI` is used only on the streaming path.
3. **Prompt registry.** The capstone's `app/prompts` moves to `AI/ai/prompts`. M1's two prompts become `chat@1` and `rag_answer@1`. Retrieved text goes into a delimited data block. Snapshot tests guard every template. A `ChatPromptTemplate` bridge and an optional few-shot version keep the course APIs.
4. **Conversation state in the backend.** Chat state moves to backend SQLite, and the AI service becomes stateless: the backend resends the history on every call, which is the course "stateless history" pattern, and `tiktoken` trims it. A consent-gated condensed context with a real 24-hour TTL can be resumed in a later session, which closes the loop the capstone left open.

### Inputs

| Input | From | Used for |
|---|---|---|
| `AISettings` provider fields (`llm_provider`, `chat_model`, `gemini_api_key`, `gemini_chat_model`), and provider auto-detect | P1 | choosing and building the `LLM` adapter |
| `AI/ai/ports.py` module and the DI container (`Deps` / `get_deps()`) | P1 | registering the `LLM` port, injecting fakes |
| `httpx` in `backend/app/ai_client.py` (requests → httpx) | P1 | streaming relay from the backend to the AI service |
| `client.py` factories, `chat_completion` retry, `ask_once`, `ChatSession`, `count_tokens`, `trim_history`, `fakes.py`, `/ai/chat`, `/api/chat` | M1 P1B | kept, wrapped by the adapters and routes |
| SQLite `users` table, `X-User-Id` identity, logging convention (`ai.chat`, `backend.ai_client`) | M1 P0 | session ownership, log lines |
| `RAG_PROMPT` wording, `NOT_FOUND`, `[D1]`/`[K1]` tags | M1 P6-03 | becomes template `rag_answer@1` unchanged |
| `OpenAILLM`, `GeminiLLM`, `routes_stream.py`, `app/prompts/*`, `app/session_context/*`, their tests | capstone | code ported into `AI/ai` and `backend/app` |

### Outputs

| Output | Consumed by |
|---|---|
| `LLM` Protocol (`complete`, `stream`, `astream`), `ChatMessage` (roles `system`, `user`, `assistant`), the `LLMError` family; adapters `OpenAIChatLLM` and `GeminiChatLLM`; `FakeLLM` | P6 answer pipeline and reviewer agents; P1 tool-use demo (see §4) |
| `get_chat_model()`: `ChatOpenAI` by default, `ChatGoogleGenerativeAI` when the provider is Gemini | P6 LCEL chain |
| SSE transport: `AI/ai/api/sse.py` (event names, encoder, error codes) and the backend relay helper | P6 streaming RAG endpoint |
| `AI/ai/prompts`: `PromptRegistry.render`, `to_chat_prompt`, `format_context`, `ContextItem`, templates `chat`, `rag_answer`, the four modes | P6 (RAG prompt, modes, eval of `rag_answer@1` vs `@2`) |
| `count_tokens`, `trim_history` (unchanged) | P4 token sizing (optional), P6 |
| Backend SQLite tables `chat_sessions`, `chat_messages`, `session_contexts`, `session_context_chunks` | P6 feedback memory (links feedback to a `chat_messages` row), FE-02.2 session history |
| Backend routes `POST /api/chat/stream`, `POST /api/sessions`, `GET /api/sessions`, `POST /api/sessions/{id}/close`, `DELETE /api/sessions/{id}/context`, `GET /api/prompts`; AI routes `POST /ai/chat/stream`, `GET /ai/prompts` | frontend chat panel, close dialog, mode selector |

### What stays unchanged from M1

- The three processes and their call direction. The frontend never calls the AI service.
- The course gateway as the default provider. `LLM_API_KEY` is model-scoped with no fallback, and key values are never logged or echoed.
- The `chat_completion` retry policy: 429 is retried after 1 s and 2 s; 401 and connection errors fail fast. It now lives inside `OpenAIChatLLM`.
- `ask_once`, `ChatSession`, `count_tokens` and `trim_history` keep their signatures. `ChatSession` and the in-memory `SessionStore` remain as the in-process course demo and in tests, but they are no longer on the HTTP path.
- The frontend contract of `POST /api/chat`, `{session_id?, message}` → `{session_id, reply}`. Only optional fields are added (`mode`, `trimmed`).
- The P1B-07 error-to-HTTP table (404, 422, 502, 503), and the rule that another user's session answers 404.
- The M1 fakes, offline tests by default, and `@pytest.mark.live` for gateway tests.

## 2. Migration table

| # | Item | M1 (from) | M2 (to) | Why it is better | Gap § / capstone source | L2 req |
|---|---|---|---|---|---|---|
| 1 | LLM port | Factories return a raw `OpenAI` / `ChatOpenAI`; callers go through `chat_completion(client, …)` | `LLM` Protocol in `AI/ai/ports.py`: `complete(messages, *, timeout)`, `stream(…)`, `astream(…)`; `ChatMessage(role, content)` gains the `assistant` role for history | Switching provider is one setting. Routes and P6 code against one interface, and tests inject `FakeLLM` without the SDK. The capstone's `LLMClient` declared only `complete` and probed for `stream` with `getattr`; M2 makes streaming part of the contract | §1.2 · `api/ports.py` `LLMClient`, `ChatMessage` | AI-19 |
| 2 | OpenAI (gateway) adapter | `get_openai_client` + `chat_completion` (`base_url`, `max_retries=0`, own backoff) | `OpenAIChatLLM` wraps the M1 factory and retry, and adds the capstone's empty-completion guard and per-call timeout | **Kept from M1:** `base_url`, the model-scoped key and the visible retry. The capstone's `OpenAILLM` built `OpenAI(api_key)` without `base_url` or retry, so it could not reach the gateway. **New:** an empty reply raises an error instead of returning `""` | §1.2 · `api/defaults.py` `OpenAILLM.complete` | AI-19 |
| 3 | Gemini adapter | None (the Gemini key is used only by the P0-07 smoke test) | `GeminiChatLLM`, optional, selected by P1's auto-detect. The system message maps to Gemini's system instruction, and user/assistant map to user/model turns | Adds the second provider that AI-19's fallback needs. Better than the capstone's `GeminiLLM`, which flattened all messages into one `"role: content"` string and so lost the system role and the turn structure | §1.2, §3 · `api/defaults.py` `GeminiLLM` | AI-19 |
| 4 | Error model | `openai.*` exceptions mapped to HTTP in `routes_chat._to_http` | Every adapter raises an `LLMError` subclass: `LLMNotConfigured`, `LLMAuthFailed`, `LLMRateLimited`, `LLMUnavailable` or `LLMEmptyReply`. Routes map these to 503/502 in one place | Routes stay provider-neutral. Keeps M1's distinction between 429, 401 and connection errors, which the capstone collapsed into `LLMError(<type name>)` | §1.2 · `api/ports.py` `LLMError`, `api/errors.py` | AI-19, AI-22 |
| 5 | LangChain chat model | `get_chat_model()` → `ChatOpenAI` | Same factory: `ChatOpenAI` by default, `ChatGoogleGenerativeAI` when the provider is Gemini | **Kept from M1:** the course's `ChatOpenAI` stays in LCEL (gap §2.1 #5). The capstone hard-wired `ChatGoogleGenerativeAI` | §1.2 · `rag/langchain_chain.py` | AI-19 |
| 6 | Streaming in the AI service | Blocking `POST /ai/chat` returns JSON after the whole completion | New `POST /ai/chat/stream`: SSE (`text/event-stream`) over `stream=True`, with events `start`, `delta`, `final {session_id, reply, turns, trimmed, usage}` and `error {code}`. The blocking route is kept | The first tokens show in about a second instead of after the full answer. Unlike the capstone's `routes_stream.py`, the `error` event carries only a code, never exception text, so no provider detail can leak (D5). Validation failures (404, 422, 503) are returned as HTTP statuses before the stream opens | §1.2, §1.10 · `api/routes_stream.py` | AI-22, FE-02.4 |
| 7 | `AsyncOpenAI` | Sync `OpenAI` only | **Recommended for the streaming path only.** `OpenAIChatLLM.astream` uses `AsyncOpenAI` with `async for`. When the client disconnects, the route stops iterating and the upstream request is closed. `complete`, LCEL and the RAG pipeline stay sync | A long stream does not hold a threadpool worker, and Cancel really stops generation and its cost. Closes the gap §1.2 "asyncio + AsyncOpenAI", which the capstone also had. Scoped narrowly so the sync stack (SQLite, local Qdrant) is not rewritten | §1.2 (gap; the capstone has none) | AI-22 |
| 8 | Backend stream relay | `AIClient.chat` (requests) behind the blocking `POST /api/chat` | `POST /api/chat/stream`: checks the owner, loads the history, opens an httpx stream to the AI service and forwards the SSE bytes unchanged. It parses only the `final` event, to store the turn | D1 is kept: the browser talks only to the backend. Turns are persisted in one place. The relay never re-encodes tokens, so it adds little latency | §1.2 · `api/routes_stream.py` (the capstone streamed from a single process) | AI-22, CORE-05 |
| 9 | Frontend stream consumer | `api/chat.ts` POSTs JSON and waits | `streamChat()` reads the SSE response with `fetch` and `response.body.getReader()`; `EventSource` cannot send a POST body. Cancel uses `AbortController`, and the partial text stays with a "Cancelled" label | Meets FE-02.4 (token-by-token display) and FE-03 (Cancel). Same reader approach as the capstone UI | §1.2 · `frontend/app.js` (`/query/stream` reader) | FE-02.4, FE-03 |
| 10 | Who owns conversation state | In-memory `SessionStore` in the AI process: lost on restart, never evicted | Backend SQLite tables `chat_sessions` (`session_id`, `owner_id`, `mode`, `status`, `created_at`, `closed_at`) and `chat_messages` (`session_id`, `seq`, `role`, `content`, `prompt_name`, `prompt_version`, `tokens`, `created_at`). The AI service is stateless and receives `history[]` on every call | Sessions survive restarts. State has one owner (D1, D2), and the owner check happens once, in the backend. This is the course "stateless history" pattern exactly: resend the full list. The capstone had no multi-turn chat at all (gap §1.10) | §1.10 · capstone has none (`routes_query.py` ignores `session_id`) | CORE-05, AI-09, BE-02 |
| 11 | History trimming | `trim_history` with `tiktoken`; keeps the system message and the newest user message | Same function, applied in the AI service to the history it receives. `final` reports `trimmed` (turns dropped) for the FE-02.2 context badge | **Kept from M1.** The capstone counted tokens only with the char/4 `estimate_tokens` used for chunking, and had no history to trim | §1.10 (gap §2.1 #3, #8) · `chunking/_helpers.py` `estimate_tokens` | AI-09, FE-02.2 |
| 12 | Condensing a session | None | `backend/app/session_context/` ports `sanitize`, `condense` and `models`: an extractive summary chunk plus reference chunks, with no code or images, and a `SessionChunk` that validates itself. The input is the turns stored in SQLite | Deterministic, costs no LLM call, easy to unit-test. Safer than the capstone's `POST /api/sessions/close`, which condensed whatever `turns` the client posted. Reference extraction is generalized from the capstone's AUTOSAR-only URL regex to M2's citation sources (`[D1]`/`[K1]` document, section, URL) | §1.10 · `session_context/condense.py`, `sanitize.py`, `models.py` | AI-09, BE-02 |
| 13 | Consent, persistence and TTL | None | `POST /api/sessions/{id}/close {consent}`. Without consent, nothing is kept. With consent, `session_contexts` (`session_id`, `owner_id`, `created_at`, `expires_at`) and `session_context_chunks` are written in one transaction. Either way, the raw transcript is then deleted. Expired rows are purged at startup and on every close, and every read filters on `expires_at > now`. `DELETE /api/sessions/{id}/context` withdraws consent early | SQLite transactions replace the capstone's temp file + `os.replace` + thread lock, which was atomic only within one process. The 24-hour limit is actually enforced: the capstone's `purge_expired_sessions` existed, but nothing called it | §1.10 · `session_context/service.py` `close_session`, `storage.py`, `api/routes_sessions.py` | AI-09, BE-02, CORE-08 |
| 14 | Re-using condensed context | None | `POST /api/sessions {resume_from?}` loads the caller's own unexpired chunks. The AI service adds them as a delimited `SESSION_CONTEXT` data block in the newest user message | Closes the loop the capstone left open: AI-09 and CORE-05 note that its summary "is never loaded at query time". Long-term memory that is owner-scoped, explicit and expiring, so it preserves privacy | §1.10 · gap §3 "Session context pipeline" | AI-09, CORE-05 |
| 15 | Prompt registry | Constants: `DEFAULT_SYSTEM_PROMPT` in `chat.py`, `RAG_PROMPT` in `rag/prompt.py` | `AI/ai/prompts/`: a `PromptRegistry` of `name@version` templates. It checks at load time that only declared `$` variables are used, versions are integers and names are unique. It substitutes with `string.Template` and has aliases and a `python -m ai.prompts` CLI. Seed templates: `chat@1` and `rag_answer@1` (M1 wording unchanged) plus the capstone templates. Each assistant message stores its `prompt_name@version` | A prompt change becomes a reviewable new version instead of a silent edit. Every stored answer can be traced to the exact prompt that produced it. Values are never re-scanned, so `$x` or `{x}` inside a question stays literal | §1.9 · `prompts/registry.py`, `models.py`, `__main__.py` | CORE-04, AI-06 |
| 16 | Modes | One prompt per path | Modes are registry templates that share `ROLE` + `RULES` and add a focus and an answer format (`rules.py`, `templates.py`): `general_qa`, `traceability`, `consistency` and `verifiability`, with optional per-process guidance (`guidance.py`). The request's `mode` is validated against the registry. `GET /ai/prompts` → `GET /api/prompts` fills the frontend's selector | One source of truth: the capstone listed the modes three times, in `schemas.Mode`, `MODE_PROMPT_MAP` and `PROMPT_ALIASES`. Because the rules are shared, every mode keeps the grounding, not-found and citation rules | §1.9 · `prompts/templates.py`, `rules.py`, `guidance.py`; `api/routes_query.py` `MODE_PROMPT_MAP` | AI-07, CORE-04 |
| 17 | Context-injection defense | P6 `format_context`: a `[D1] source=…` header followed by the raw chunk text, with no delimiter | The capstone's `format_context`: a `<<<CONTEXT … CONTEXT>>>` block labelled "untrusted, data only", with every text line indented. The budget drops whole items, and an oversized first item is cut at a line boundary with a marker. Diagrams are fenced. The rules say the context is data, not instructions. M2 keeps M1's `[D1]`/`[K1]` labels and counts the budget in `tiktoken` tokens instead of 12,000 characters | Text inside a document cannot imitate an item header or the closing delimiter, and the budget matches the model's real limit. Covers OWASP LLM01 for retrieved text | §1.9 · `prompts/context.py`, `templates.py` `USER`, `rules.py` rule 7 | AI-11, AI-08 |
| 18 | Prompt tests | P1B and P6 tests check substrings of the rendered messages | Full-render snapshot per `name@version` (regenerated with `UPDATE_SNAPSHOTS=1`); guards that every template keeps the core rules; determinism and label-order tests; an injection test; a CLI test | Every wording change shows up in review as a snapshot diff. No new version can silently drop the grounding or citation rule | §1.9 · `tests/prompts/test_snapshots.py`, `test_context.py`, `test_registry.py`, `test_modes.py` | CORE-04 |
| 19 | LangChain templates and few-shot | `ChatPromptTemplate.from_messages` in P6, separate from the chat prompt | `registry.to_chat_prompt(name, version)` builds a `ChatPromptTemplate.from_messages` from the same template. `rag_answer@2` adds a `FewShotChatMessagePromptTemplate` with two fictional examples: a cited answer and the exact not-found reply. An equality test proves that both renderers produce the same text | The course APIs stay in use; the capstone used only `from_template` with an inline string, beside its custom dataclass. **Few-shot is worth adding, but opt-in:** it targets format adherence on `gpt-4o-mini` and costs about 200 tokens per call, so it becomes the default only if P6's evaluation shows a gain | §1.9 (gap: `FewShotChatMessagePromptTemplate` not used) · `rag/langchain_chain.py` | AI-06, AI-08 |
| 20 | Test doubles | `FakeOpenAIClient` (no streaming) | `FakeOpenAIClient` also returns `stream=True` chunk objects. New: `FakeAsyncOpenAIClient`, and `FakeLLM` (a port fake with scripted deltas and errors) | Streaming, Cancel and a failure in mid-stream are all tested offline (D7). Follows the capstone's `FakeLLM` port-fake pattern | D7 · `tests/api/fakes.py` | — |

## 3. Data paths — M1 vs M2

### (a) Chat request

![Chat request: blocking reply in M1, streamed SSE through the LLM port in M2](../../../assets/phase-2-chat-streaming.svg)

- **M1:** the reply crosses all three processes as one JSON body after the provider finishes. **M2:** `delta` events flow back as they are generated, and the browser renders each one immediately.
- The AI route calls the `LLM` port instead of the OpenAI client. `OpenAIChatLLM` (using `AsyncOpenAI`, `stream=True`) or `GeminiChatLLM` sits behind it.
- The backend becomes a byte-for-byte relay. It reads only the `final` event, to store the turn. Cancel in the browser aborts the fetch, the relay closes its upstream connection, and the AI service stops the provider stream.
- The blocking `POST /api/chat` → `POST /ai/chat` path is kept for scripts and tests.

### (b) Conversation state

![Conversation state: in-memory session in M1, SQLite transcript plus consent-gated condensed context in M2](../../../assets/phase-2-conversation-state.svg)

- History moves from a dictionary in the AI process to backend SQLite. The AI service holds no session and receives `history[]` on every call, so a restart loses nothing.
- `tiktoken` trimming is unchanged. It still runs in the AI service, and its result is reported back as `trimmed`.
- New close step: without consent, the transcript is deleted. With consent, the turns are sanitized and condensed into summary and reference chunks that expire 24 hours later, and then the transcript is deleted.
- New resume step: a new session can load the caller's own unexpired chunks. They reach the prompt as a delimited `SESSION_CONTEXT` block, which the capstone never did.

### (c) Prompt assembly

![Prompt assembly: constants in M1, versioned registry with delimited data blocks in M2](../../../assets/phase-2-prompt-assembly.svg)

- Two unversioned constants become one registry. The mode selects a template, and the version defaults to the latest.
- Message order is fixed: system (role, rules, mode focus, format) → optional few-shot pairs → bare history turns → the newest user message. Only the newest user message carries the `SESSION_CONTEXT` and `CONTEXT` data blocks, so old retrieved text is never resent.
- Retrieved text is fenced and indented inside `<<<CONTEXT … CONTEXT>>>` and budgeted in tokens. In M1 it was raw text after a header.
- One template feeds two renderers: messages for the `LLM` port, and a `ChatPromptTemplate` for LCEL. Equality and snapshot tests guard both.

## 4. Dependencies, risks and open questions

### Depends on

- **P1:**
  - provider settings and auto-detect;
  - the `AI/ai/ports.py` module and the DI container;
  - `httpx` in the backend's `ai_client`.
- **Independent of P3, P4 and P5.**
- **P6 depends on P2:** the `LLM` port, the SSE transport, the registry and `ContextItem`.

### Interface assumptions about other phases

- **P1:**
  - P1 creates `ports.py` and the container. P2 owns the `LLM` Protocol's signature and its adapters.
  - The `LLM` Protocol itself carries no `tools` parameter in M2. `OpenAIChatLLM` also satisfies P1's separate `ToolCallingLLM` Protocol: `complete_with_tools(messages, tools, tool_choice, timeout) -> AssistantTurn` wraps `chat.completions.create(..., tools=, tool_choice=)`. `GeminiChatLLM` declares `supports_tools = False` (README contract C1).
- **P6:**
  - P6 builds its streaming RAG endpoint on `ai/api/sse.py`, with the same event names and the `final` payload extended with `sources`.
  - P6's citation validator parses `[D<n>]`/`[K<n>]` string labels, not the capstone's integer `[n]`.
  - P6 renders through `rag_answer` (or a mode) and stores `prompt_name@version`.

### Risks

- **Gateway streaming:**
  - **Risk:** M1 verified the course gateway only for non-streaming calls. `stream=True` and `stream_options={"include_usage": true}` need a live test.
  - **Mitigation:** if `usage` is missing, the AI service counts tokens with `tiktoken`.
- **Buffering across two hops:**
  - **Risk:** the Vite dev proxy or a reverse proxy can hold back SSE until the end.
  - **Mitigation:** send `Cache-Control: no-cache` and `X-Accel-Buffering: no`. Add a test that the first `delta` arrives before `final`.
- **Retrying a stream:** a retry is safe only before the first `delta`. After that, a failure becomes an `error` event, and the user message is not stored. This follows the M1 rule that a failed call keeps no unanswered message.
- **Two code paths:**
  - **Risk:** sync `stream` and async `astream` can drift apart.
  - **Mitigation:** both share the message conversion, and one contract test runs against each of them.
- **Gemini SDK:** the capstone uses `google-generativeai`, which Google has superseded by `google-genai`. An adapter built on the old package would start out deprecated.
- **Token counts for Gemini:** `tiktoken` falls back to the `gpt-4o-mini` encoding (as `count_tokens` already does), so budgets are approximate. Keep a safety margin.
- **Privacy:** active transcripts now sit on disk in SQLite; in M1 they lived only in memory. Mitigations:
  - delete the transcript on close;
  - expire sessions that have been idle for 24 hours;
  - scope every query to the owner.
- **SQLite write contention:** stream `final` writes can collide with uploads. Use WAL mode and short transactions.
- **Snapshot churn:** every intended wording change needs a new template version and a regenerated snapshot. This is deliberate, but it is a process cost.

### Open questions for the user

1. **Raw transcripts after close:** should they be deleted (proposed default), or kept so that FE-02.2 Session History can list past conversations?
2. **Resuming context:** should a new session resume only through an explicit `resume_from` (proposed), or load the latest unexpired context automatically?
3. **Modes:** should the capstone's ASPICE modes and per-process guidance be ported as they are, or replaced with AI-07's detail levels (Concise, Standard, Report), which may suit this wiki product better?
4. **Gemini:** use the native `google-genai` SDK, or point `OpenAIChatLLM` at Gemini's OpenAI-compatible endpoint (less code, one adapter)?
5. **Blocking route:** keep `POST /api/chat` permanently, or deprecate it once streaming is proven?
6. **Condensing:** extractive only, as in the capstone and proposed here, or an optional LLM-written summary as a later template?

### Milestone 3 next steps

- LangGraph checkpointers and stores (AI-09) replace the hand-made session tables, with a PostgreSQL saver once BE-04 lands.
- A Redis/Celery request queue with per-user fair queuing, a circuit breaker and automatic provider fallback (AI-22, AI-19).
- JWT/OAuth, so that session ownership no longer trusts `X-User-Id`.
- LangSmith or LangFuse tracing of tokens and cost per `prompt_name@version` (AI-13).
- Structured output with `.with_structured_output(AnswerModel)` and AI-07 detail levels as new template versions (AI-06, AI-07). These are Level-2 items beyond the capstone.
