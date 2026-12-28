# Phase 1B — Basic AI Connection and Chat (Overall Report)

## Objective

Phase 1B connects the AI service to the LLM provider and proves the connection with chat. It delivers a tested client layer, single-prompt and multi-turn chat with in-memory sessions, and a backend proxy so that the frontend reaches the AI service only through `/api`. It also gives every later phase an offline way to test against the LLM.

**Key deliverables:**
- LLM client factories for chat and embeddings, with rate-limit retry and 403 classification (`ai_service/llm/client.py`)
- Offline test doubles used by every later phase: `FakeOpenAIClient`, `FakeEmbeddings`, `FakeChatModel` and friends (`ai_service/llm/fakes.py`)
- `ChatSession` (full history resent each turn, trimmed with `tiktoken`) and `SessionStore` (one session per `session_id`, owner-checked)
- `POST /ai/chat` on the AI service, requiring a user the backend has verified
- Backend `AIClient` and `POST /api/chat` proxy that import no AI package
- Opt-in live tests against real endpoints

## Architecture Scope Overview

![Phase 1B data flow](../assets/phase-1b-flow.svg)

The request travels through three layers, one per subphase:
- **Backend proxy (1B.3):** `POST /api/chat` authenticates with `current_user`, then `AIClient` forwards to the AI service and maps the answer
- **AI service chat (1B.2):** `POST /ai/chat` verifies the user, `SessionStore` finds or creates the `ChatSession`, and `ChatSession.ask` appends, trims, sends and appends again
- **LLM connection (1B.1):** `chat_completion` calls the provider through a client built by a factory, retrying rate limits and failing fast on authentication errors. In tests a fake replaces the provider

---

## Subphases and Implementation Status

| Subphase | Tasks | Status | Report |
|----------|-------|--------|--------|
| **1B.1 LLM connection (AI)** | P1B-01 (fake OpenAI client) · P1B-02 (fake embeddings and chat models) · P1B-03 (client factories) · P1B-04 (retry, connection check, 403 classification) | ✅ Done | [Phase1B1_LLM_Connection_report.md](Phase1B1_LLM_Connection_report.md) |
| **1B.2 Chat (AI)** | P1B-05 (`ChatSession`, trimming) · P1B-06 (`SessionStore`) · P1B-07 (`POST /ai/chat`, user verification) · P1B-08 (live tests) | ✅ Done | [Phase1B2_Chat_report.md](Phase1B2_Chat_report.md) |
| **1B.3 Backend proxy** | P1B-09 (`AIClient`) · P1B-10 (`POST /api/chat`) | ✅ Done | [Phase1B3_Backend_Proxy_report.md](Phase1B3_Backend_Proxy_report.md) |

**For detailed design, implementation and test coverage of each subphase, see the individual subphase reports listed above.** The 1B.2 report also covers the `ChatSession` and `SessionStore` architecture in depth, with four diagrams.

---

## Objectives Achieved

✅ **M1-R05 (connect to the AI service):** clients for chat and embeddings are built from `AISettings`, reach live endpoints (verified: chat and embeddings return 200), retry rate limits with 1 s, 2 s backoff, and report state through `check_connection()` / `check_embeddings()`  
✅ **M1-R06 (single prompt and continuous chat):** `ask_once()` sends one prompt; `ChatSession` keeps the history and resends it every turn; `POST /ai/chat` and `POST /api/chat` expose it  
✅ **Offline test foundation:** P3 to P6 can import fakes and factories without a key or a network  
✅ **Isolation kept:** the backend imports no AI package (`test_isolation.py`)  

---

## Key Architectural Principles

- **Stateless LLM, stateful session:** the provider keeps nothing, so `ChatSession.messages` is the memory and the whole list is sent each turn ([1B.2](Phase1B2_Chat_report.md))
- **One door to the provider:** all production LLM access goes through `client.py`; fakes live in `fakes.py` and are never imported by production code ([1B.1](Phase1B1_LLM_Connection_report.md))
- **Seam-based testing:** the fake replaces only the provider call (or, in the backend, the HTTP object), so retry, mapping and ownership rules run for real in every test
- **Model-scoped keys, no fallback:** the chat key never substitutes for the embedding key; a 403 is `forbidden` before a key+model has worked once and `budget_exhausted` after
- **No anonymous access:** `X-User-Id` is required and verified on `/ai/chat` and on `/api/chat`; there is no default identity anywhere
- **Owner-only sessions:** another user's `session_id` gives the same 404 as an unknown one
- **Fail closed:** missing key, unknown user, or an unreachable backend or AI service gives a named error (401/503), never a silent fallback
- **One log line per action** (`event=<area>.<action>`), and no key value in any log line

---

## Test Coverage Summary

| Subphase | Test files | Tests | Where |
|----------|-----------|-------|-------|
| **1B.1** | `test_fakes_openai.py` 6 · `test_fakes_embeddings.py` 6 · `test_llm_client.py` 8 · `test_llm_errors.py` 10 | 30 | `AI/tests/test-scripts/` |
| **1B.2** | `test_chat_session.py` 6 · `test_session_store.py` 5 · `test_routes_chat.py` 16 | 27 | `AI/tests/test-scripts/` |
| **1B.3** | `test_ai_client.py` 4 · `test_ai_proxy_chat.py` 6 | 10 | `backend/tests/` |
| **Live (opt-in)** | `test_llm_live.py` 5 · `test_llm_integration.py` 1 | 6, deselected by default | `AI/tests/test-scripts/` |

**Offline, no network, no keys, no cost:**

```powershell
cd AI-Harness\AI
python -m pytest -q          # AI suite; live tests are deselected
cd ..\backend
python -m pytest -q          # backend suite, including the isolation guard
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

**Live, on request** (spends a few cents of a key's $5 budget; skips when a key or URL is empty):

```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_llm_live.py -m live -v
```

---

## Phase 1B "done when" status

Checked against the Phase 1B plan, section 3.

| Criterion | Status |
|-----------|--------|
| AI suite passes offline: 57 Phase 1B tests | ✅ 63 passed in total. The plan expects 5 live tests deselected; there are 6 because the earlier P1B-03 integration test is also marked `live` |
| Backend suite passes: 10 Phase 1B tests plus `test_isolation.py` | ✅ 90 passed |
| `fakes.py` and `client.py` export the contract names | ✅ every name in the Phase 1B contract imports (names checked, signatures not diffed) |
| 401 without a verified `X-User-Id`, LLM never reached | ✅ asserted in `test_routes_chat.py` (AI side) and `test_ai_proxy_chat.py` (backend side) |
| No `anonymous` default remains | ✅ `ChatSession.owner_id` is now required (`8856585`). The word still appears in `auth.py`, where it is the value that is rejected |
| `pytest -m live` passes 5/5; skips when keys are empty | ✅ 5 of 5 passed once, when P1B-08 landed. ⏳ After the `owner_id` change the live tests were only collected, not re-run. ⏳ The skip-without-keys behaviour was not exercised |
| No key value in any log line, test output or commit | ✅ for the P1B-07 test run (DEBUG log grep, 0 hits). Not re-audited for the other tasks. `.env` is git-ignored and untouched |
| Manual end-to-end through backend and AI service | ⏳ not run (needs both services and real keys) |

---

## Outputs for Later Phases

| Output | Used By |
|--------|---------|
| `fakes.py`: `FakeOpenAIClient`, `FakeEmbeddings`, `FakeEmbeddingFunction`, `FakeChatModel`, `make_echo_chat_model`, error factories, `FakeBackendHttp` | P3 (SemanticChunker), P4 (Chroma), P5 (dense retrieval), P6 (RAG chain) |
| `client.py`: `get_openai_client`, `get_embedding_client`, `get_chat_model`, `get_embeddings`, `get_chroma_embedding_function`, `chat_completion`, `error_code`, `is_verified` | P3 to P6 |
| `chat.py`: `count_tokens`, `trim_history`, `ChatSession` and `sessions.py`: `SessionStore` | P6 may reuse `count_tokens` |
| `ai_service/api/auth.py`: `verified_user`, `get_backend_http` | P4 and P6 AI routes that are user-scoped |
| `POST /ai/chat` (verified `X-User-Id`) | backend proxy · P6 |
| `backend/app/ai_client.py`: `AIClient`, `AIServiceError`, `get_ai_client` | P4 adds `embed_document`; P6 adds `ask` |
| `POST /api/chat` | frontend chat panel (`chat.ts`, Phase 6) |

---

## Commits

Chronological.

| Task | Commit | Report |
|------|--------|--------|
| P1B-07 (plan) `docs(planning): require verified user and classify 403 in Phase 1B` | `a221a74` | Phase 1B plan |
| (plan, no task tag) `docs(planning): add Phase 1B manual test guide and use ai_service package` | `8bd8c87` | Phase 1B plan |
| P1B-01 `test(llm): add FakeOpenAIClient and error factories` | `606dfbb` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| P1B-02 `test(llm): add fake embeddings and fake chat models` | `e41808e` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| P1B-03 `feat(llm): add chat and embedding client factories` | `f06aa53` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| P1B-04 `feat(llm): add rate-limit retry and 403 classification` | `1eb8490` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| P1B-03 `test(llm): add integration test for chat_completion with real API` | `99600a9` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| (1B.1 report, no task tag) `doc: add report for Phase1B1_LLM_Connection` | `b5d1d0f` | [1B.1](Phase1B1_LLM_Connection_report.md) |
| P1B-05 `feat(chat): add single prompt and ChatSession history` | `d1fe81a` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-06 `feat(chat): add in-memory chat session store` | `f44ce9b` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-07 `feat(chat): add POST /ai/chat route with verified user` | `2d5a808` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-08 `test(chat): add opt-in live chat and embedding tests` | `234da55` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-05 `fix(config): resolve TIKTOKEN_CACHE_DIR against the harness root` | `53a6a77` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-05 `docs(chat): add ChatSession and SessionStore design report` | `f79f3b2` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-09 `feat(ai-proxy): add backend AI client for chat` | `9ef9cc9` | [1B.3](Phase1B3_Backend_Proxy_report.md) |
| P1B-10 `feat(ai-proxy): add POST /api/chat proxy route` | `75c6422` | [1B.3](Phase1B3_Backend_Proxy_report.md) |
| P1B-05 `refactor(chat): require owner_id on ChatSession, drop anonymous default` | `8856585` | [1B.2](Phase1B2_Chat_report.md) |
| P1B-05 `docs(chat): drop resolved anonymous-default note from design report` | `ec007bf` | [1B.2](Phase1B2_Chat_report.md) |

---

## Status: Complete in code ✅

All ten Phase 1B tasks are implemented and tested, and the offline suites pass (AI 63, backend 90). 

Manual end-to-end test is to be done and updated later

Phase 2 and later can build on the fakes, the factories and the session and proxy layers.
