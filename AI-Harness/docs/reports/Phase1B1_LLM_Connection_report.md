# Phase 1B.1 — LLM Connection (AI) Implementation Report

## Introduction

This report covers the four AI-side tasks that connect the AI service to the LLM provider and give every later phase an offline way to test against it:

**Tasks Covered:**
- **TASK-M1-P1B-01** — Fake OpenAI client and error factories: `FakeOpenAIClient`, `fake_embed`, `make_*_error`
- **TASK-M1-P1B-02** — Fake embeddings and fake chat models: `FakeEmbeddings`, `FakeEmbeddingFunction`, `FakeChatModel`, `make_echo_chat_model`
- **TASK-M1-P1B-03** — Client factories: `get_openai_client`, `get_embedding_client`, `get_chat_model`, `get_embeddings`, `get_chroma_embedding_function`
- **TASK-M1-P1B-04** — Rate-limit retry, connection check and 403 classification: `chat_completion`, `error_code`, `check_connection`, `check_embeddings`

**Key Implementation Details:**
- All production LLM access goes through one module, `ai_service/llm/client.py`; all test doubles live in `ai_service/llm/fakes.py` and are never imported by production code
- Every factory takes `override=None`; a test passes a fake and gets it back unchanged, with no settings or key read
- Chat and embeddings use separate, model-scoped keys (`LLM_API_KEY`, `EMBEDDING_API_KEY`) with **no fallback** between them
- `chat_completion()` retries only `RateLimitError` (1 s, 2 s backoff, 3 attempts); authentication errors fail fast
- A 403 is classified as `forbidden` (wrong key or model) before a key+model pair has succeeded once, and as `budget_exhausted` after
- Keys are never logged; each action logs one `event=...` line

## High-Level Architecture

### Where this sub-phase sits in Phase 1B

![Phase 1B data flow](../assets/phase-1b-flow.svg)

> **Scope note.** This sub-phase implements only the `llm/client.py` layer of the diagram: `chat_completion()` and `get_openai_client()` (the two orange boxes at the bottom of the AI service), plus the offline test doubles in `llm/fakes.py` (the purple "Offline tests" box) and the connection checks that wrap them. Nothing above that is built yet:
>
> | Diagram box | Status after 1B.1 |
> |---|---|
> | `llm/client.py` `chat_completion()`, `get_openai_client()` | **Implemented** (P1B-03, P1B-04) |
> | `llm/fakes.py` `FakeOpenAIClient` and friends | **Implemented** (P1B-01, P1B-02) |
> | `llm/chat.py` `ChatSession`, `trim_history()` | Not yet: P1B-05 |
> | `llm/sessions.py` `SessionStore` | Not yet: P1B-06 |
> | `api/routes_chat.py` `POST /ai/chat` | Not yet: P1B-07 |
> | Backend `ai_client.py`, `POST /api/chat` | Not yet: P1B-09, P1B-10 |
>
> The "chat" that exists after 1B.1 is the single one-message call made by `check_connection()`. Multi-turn chat arrives with P1B-05.

### How tests, factories and business code connect

![Tests, factory and business code](../assets/phase-1b1-test-wiring.svg)

The diagram shows three roles and one seam:
- **Test code** (left): builds a `FakeOpenAIClient` scripted with errors and replies, calls production code, and asserts on the result, the recorded `fake.calls`, the injected sleep delays and the log lines
- **Business code** (centre): `client.py` runs the same code path in tests and in production. `check_connection()` calls the factory, the factory returns the client, `chat_completion()` runs the retry and error rules
- **Factory** (centre, orange): `get_openai_client(override, settings)` decides which object becomes the `client` argument. With `override` it returns the fake untouched; without it, it builds the real `OpenAI(...)`
- **The seam** (centre bottom): `client.chat.completions.create(model, messages)` is the only line that reaches a provider. Behind it sits the fake in tests and the course gateway in production

The fake replaces the provider, which is the provider's job. Everything above the seam, the retry loop, backoff, fail-fast rules and error classification, is our logic and is tested for real.

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* Apply Test First: tests are written during planning before development.
* Planning defines the API call shape used by both tests and production.
* Tests inject `FakeOpenAIClient`; production uses `chat.completions.create(model=..., messages=...)`.
* Factory functions encapsulate business logic (doX, doY, doZ  etc) and API calls to AI llm service, which the tests verify. 

#### Production code, factory function to be tested

```python
# production code: ai_service/llm/client.py
def chat_completion(client, model, messages, *, max_attempts=3, base_delay=1.0, sleep=None):
    for attempt in range(max_attempts):
        try:
            # plug-in point (input.run()): real provider or fake, depending on `client`
            response = client.chat.completions.create(model=model, messages=messages)
            # doZ: success path
            _verified.add(("chat", model))
            return response.choices[0].message.content or ""
        except openai.RateLimitError:
            # doX: retry with 1 s, 2 s backoff, give up on the last attempt
            ...
        except openai.AuthenticationError:
            # doY: fail fast, never retry
            ...


# test code: written during planning (P1B-01, P1B-02), before chat_completion exists (P1B-04)
def test_rate_limit_is_retried_with_backoff():
    fake = FakeOpenAIClient(errors=[make_rate_limit_error(), make_rate_limit_error()], replies=["ok"])
    chat_completion(fake, "gpt-4o-mini", MSGS, sleep=sleeps.append)     # test runs the fake


# production call
chat_completion(get_openai_client(), model, messages)                   # production runs the real client
```

#### What the fake returns, and which business logic it exercises

`client.chat.completions.create(...)` lands in `FakeOpenAIClient._create_completion(...)`. That method pops the next scripted error (and raises it) or the next scripted reply (and returns it). The business logic is the code in `chat_completion` that reacts to what comes back, so the fake's script decides which branch runs:

| Fake script | `fake._create_completion` does | Business logic exercised | Test |
|-------------|-------------------------------|--------------------------|------|
| `errors=[429, 429]`, `replies=["ok"]` | raises, raises, returns `"ok"` | **doX**: retry with backoff, `sleeps == [1.0, 2.0]` | `test_rate_limit_is_retried_with_backoff` |
| `errors=[429, 429, 429]` | raises three times | **doX**: give up on the last attempt and raise | `test_rate_limit_gives_up_after_max_attempts` |
| `errors=[401]` | raises once | **doY**: fail fast, one call, `llm.auth_failed` logged | `test_auth_error_is_not_retried` |
| `errors=[connection error]` | raises once | no catch, no retry, propagates | `test_connection_error_is_not_retried` |
| `replies=[None]` | returns content `None` | **doZ**: `or ""` returns `""` | `test_none_content_becomes_empty_string` |
| `replies=["OK"]`, then `errors=[403]` | returns, then raises | `_verified` set on success, so `error_code` gives `budget_exhausted` | `test_403_after_a_success_is_budget_exhausted` |

One difference from the pseudo-code: here `doX` and `doY` do not run before `input.run()`. They wrap it and react to its result, so the fake is mostly a way to make the plug-in return or raise on demand.

---
### 2. Business Decision Flow

#### 2.1 When `main` is invoked

`client.py` ends with:

```python
if __name__ == "__main__":          # python -m ai_service.llm.client
    from ai_service.logging_setup import setup_logging
    setup_logging("INFO")
    chat, emb = check_connection(), check_embeddings()
    print(f"chat:      ok={chat['ok']} model={chat['model']} error={chat['error']}")
    print(f"embedding: ok={emb['ok']} model={emb['model']} dims={emb['dims']} error={emb['error']}")
    raise SystemExit(0 if chat["ok"] and emb["ok"] else 1)
```

**Invocation:** 

* When the module is executed as a script:

```powershell
cd AI-Harness\AI
python -m ai_service.llm.client
```

* When any other code imports the module (`routes_chat.py`, the tests, later phases), `__name__` is `"ai_service.llm.client"`, so the block is skipped and nothing runs at import time. Run it from `AI/` with `-m` so that `ai_service` resolves as a package.

**Purpose:** a manual smoke test of the real gateway after editing `.env`. The exit code (0 = both ok, 1 = a check failed) lets a script branch on the result.

**Flow:**

```
Developer runs: python -m ai_service.llm.client
   ↓
Python sets __name__ == "__main__" and executes the block
   ↓
setup_logging("INFO")
   ↓
check_connection()                      (client=None, settings=None)
   ↓
check_embeddings()
   ↓
print two summary lines
   ↓
SystemExit(0) if both ok, else SystemExit(1)
```

**Design choice:** `check_connection` calls `chat_completion` with `max_attempts=1`. A health check should answer quickly and report `rate_limit` rather than silently waiting 3 s.

#### 2.2 When a chat is created: get the completion, check the error, raise exception

In 1B.1 "a chat" is one call to `chat_completion()`, made directly or through `check_connection()`. 

```
chat_completion(client, model, messages, max_attempts=3, base_delay=1.0, sleep=None)

for attempt in 0 .. max_attempts-1:
   ┌─ try ───────────────────────────────────────────────────────────┐
   │  response = client.chat.completions.create(model, messages)     │ ← the seam
   │  _verified.add(("chat", model))     remember this pair works    │
   │  return response.choices[0].message.content or ""               │
   └─────────────────────────────────────────────────────────────────┘
        │ raises?
        ├── RateLimitError (429)
        │      last attempt?
        │        yes → log event=llm.rate_limited model=... attempts=3 → RAISE RateLimitError 
        │        no  → run delay logic
        │
        ├── AuthenticationError (401)
        │      log event=llm.auth_failed model=...  → RAISE the original AuthenticationError (no retry)
        │
        └── anything else (403, connection error, other status)
               not caught here → propagates to the caller immediately
```

Decisions in `chat_completion`:

| Exception from the provider | Retry? | What `chat_completion` does | Why |
|------|--------|------------------------------|-----|
| `RateLimitError` (429) | Yes, up to 3 attempts | Sleep 1 s, then 2 s; raise on the last attempt | Rate limits are temporary |
| `AuthenticationError` (401) | No | Log `llm.auth_failed`, raise | A wrong key stays wrong |
| `PermissionDeniedError` (403) | No | Propagates uncaught | Budget or model access will not change in seconds |
| `APIConnectionError` | No | Propagates uncaught | Reported to the caller as `connection` |
| Success with `None` content | n/a | Returns `""` | Callers can rely on a `str` |

**Where the error is checked and turned into a decision:** the caller catches `openai.OpenAIError` and asks `error_code()` to print user-friendly error log.


**The 403 rule.** Each gateway key is model-scoped and has a $5 budget, so a 403 has two causes that look identical: 
1) the key is wrong for that model, 
2) the budget ran out. 

The `_verified` set tells them apart. After one successful call for a `(purpose, model)` pair, the key is known to work for it, so a later 403 can only mean the budget is gone. `PermissionDeniedError` is checked before `APIStatusError` because it is a subclass of it.

**Failure ordering inside the factory.** A missing key is detected before any network call: `_require()` raises `LLMNotConfiguredError("LLM_API_KEY is empty; set it in AI-Harness/.env")`, naming the variable. An empty `EMBEDDING_API_KEY` never falls back to the chat key.

---

## Code Breakdown

### `ai_service/llm/fakes.py`

| Symbol | Task | Role |
|--------|------|------|
| `FAKE_DIM = 64` | P1B-01 | Dimension of fake vectors |
| `fake_embed(text, dim)` | P1B-01 | Bag-of-words hash (md5, not `hash()`, so it is deterministic across processes) into `dim` buckets, L2-normalised; texts that share words are close |
| `FakeOpenAIClient` | P1B-01 | Same shape as `openai.OpenAI`; scripted `replies` and `errors`; records `calls` and `embedding_calls` with deep-copied messages |
| `make_rate_limit_error` / `make_auth_error` / `make_permission_error` / `make_connection_error` | P1B-01 | Build real `openai` exceptions (429, 401, 403, connection) |
| `FakeEmbeddings` | P1B-02 | fake LangChain `Embeddings` interface |
| `FakeEmbeddingFunction` | P1B-02 | fake Chroma `EmbeddingFunction` interface; same vectors as `FakeEmbeddings` |
| `FakeChatModel` | P1B-02 | fake Scripted LangChain chat model for `prompt \| llm \| parser` chains |
| `make_echo_chat_model()` | P1B-02 | Replies with every message it received, so a test can see which context reached the model |

### `ai_service/llm/client.py`

| Symbol | Task | Role |
|--------|------|------|
| `LLMNotConfiguredError`, `_require`, `_base_url` | P1B-03 | Missing-key error naming the env var; empty base URL means the library default |
| `get_openai_client` / `get_embedding_client` | P1B-03 | `OpenAI` clients using the chat key and the embedding key respectively |
| `get_chat_model` / `get_embeddings` | P1B-03 | LangChain `ChatOpenAI` / `OpenAIEmbeddings` for P3-P6 |
| `get_chroma_embedding_function` | P1B-03 | Chroma `OpenAIEmbeddingFunction` reading `EMBEDDING_API_KEY` |
| `_verified`, `is_verified`, `reset_verified` | P1B-04 | Process-wide record of key+model pairs that have succeeded once |
| `chat_completion` | P1B-04 | Retry on rate limit, fail fast on auth, mark verified |
| `error_code` | P1B-04 | Exception to stable error string |
| `check_connection` / `check_embeddings` | P1B-04 | Health checks returning `{ok, model, error[, dims]}` |
| `__main__` block | P1B-04 | Manual smoke test of the real gateway |

### Design rules enforced by the code

- **Production never returns a fake by itself.** A fake enters only through `override` or a function argument supplied by a test
- **`override` short-circuits everything.** The factory returns it before reading settings, so tests need no keys
- **`max_retries=0` on the chat client.** The OpenAI SDK would otherwise retry internally and hide the backoff; `chat_completion` owns the retrying so it is visible in logs and testable
- **Embedding client keeps the SDK default retries.** Only chat retry behaviour is specified by this phase

---

## Test Coverage

**Test files:** `AI/tests/test-scripts/`

| File | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_fakes_openai.py` | P1B-01 | 6 | Replies in order then default; messages are recorded as a copy; errors raised first but the call is still recorded; embeddings accept `str` and `list`; `fake_embed` is deterministic and normalised; error factories build real `openai` errors with the right status |
| `test_fakes_embeddings.py` | P1B-02 | 6 | Query and document vectors match; shared words are closer; Chroma function equals the LangChain fake; Chroma accepts the fake; `FakeChatModel` works in an LCEL chain; echo model returns its context |
| `test_llm_client.py` | P1B-03 | 8 | Overrides returned unchanged without keys; chat client uses chat key and gateway and logs no key; empty URL means library default; embedding client uses embedding key; LangChain objects use the right keys; missing keys raise named errors with no fallback |
| `test_llm_errors.py` | P1B-04 | 10 | Retry with 1 s, 2 s backoff; give up after 3 attempts; auth and connection errors not retried; `None` content becomes `""`; `check_connection` ok, auth failure and missing key; `check_embeddings` dims; 403 is `forbidden` before success and `budget_exhausted` after |

**Total: 30 tests, all offline (no network, no keys, no cost).**

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_fakes_openai.py tests\test-scripts\test_fakes_embeddings.py tests\test-scripts\test_llm_client.py tests\test-scripts\test_llm_errors.py -v
# Output: 30 passed, 2 warnings
```

**Known warning:** chromadb reports `DeprecationWarning: The EmbeddingFunction class does not implement name()` for `FakeEmbeddingFunction`. It is harmless today and is tracked as open question 5 in the Phase 1B plan; P4 decides whether to add `name()`.

**Integration test against the real API:**

`test_llm_integration.py` contains end-to-end tests marked with `@pytest.mark.live` that require valid LLM_API_KEY and EMBEDDING_API_KEY in `.env`. These tests only run when explicitly requested:

```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_llm_integration.py -m live -v -s
# test_chat_completion_with_real_api PASSED
# AI Response: Hello! 2 + 2 is 4.
```

This test verifies that `chat_completion()` works end-to-end with the real API, including gateway authentication, API key configuration, and that responses are properly returned.

**Manual check against the real gateway:**
```powershell
cd AI-Harness\AI
python -m ai_service.llm.client
# chat:      ok=True model=gpt-4o-mini error=
# embedding: ok=True model=text-embedding-3-small dims=1536 error=
```

---

## Integration with Other Phases

**Phase 0 inputs used:**
- `AISettings` / `get_settings()` (P0-02): keys, base URL and model names that every factory reads
- `setup_logging()` (P0-05): used by the `__main__` block; logger name `ai.chat`
- `.env` with the course gateway keys (P0-07): used by the manual check

**Later tasks in Phase 1B:**
- P1B-05 `ChatSession` calls `chat_completion()` and is tested with `FakeOpenAIClient`
- P1B-06 `SessionStore` and P1B-07 `POST /ai/chat` use `get_openai_client()`, `error_code()` and `is_verified()` to map LLM errors to HTTP 502/503
- P1B-08 live tests use `check_connection()` / `check_embeddings()` as fixtures that establish the *verified* baseline

**Later phases (per the Phase 1B contract):**
- P3 (semantic chunking) and P5 (dense retrieval) use `FakeEmbeddings` and `get_embeddings()`
- P4 (Chroma) uses `FakeEmbeddingFunction` and `get_chroma_embedding_function()`
- P6 (RAG chain) uses `FakeChatModel`, `make_echo_chat_model()` and `get_chat_model()`

---

## Commits

### TASK-M1-P1B-01 — Fake OpenAI client and error factories

**Commit:** `test(llm): add FakeOpenAIClient and error factories [TASK-M1-P1B-01]` (`606dfbb`)

**Files Created:**
- `AI/ai_service/llm/__init__.py` — empty package marker
- `AI/ai_service/llm/fakes.py` — `fake_embed`, `FakeOpenAIClient`, four error factories
- `AI/tests/test-scripts/test_fakes_openai.py` — 6 tests

---

### TASK-M1-P1B-02 — Fake embeddings and fake chat models

**Commit:** `test(llm): add fake embeddings and fake chat models [TASK-M1-P1B-02]` (`e41808e`)

**Files Modified / Created:**
- `AI/ai_service/llm/fakes.py` — adds `FakeEmbeddings`, `FakeEmbeddingFunction`, `FakeChatModel`, `make_echo_chat_model`
- `AI/tests/test-scripts/test_fakes_embeddings.py` — 6 tests

---

### TASK-M1-P1B-03 — Client factories

**Commit:** `feat(llm): add chat and embedding client factories [TASK-M1-P1B-03]` (`f06aa53`)

**Files Created:**
- `AI/ai_service/llm/client.py` — `LLMNotConfiguredError` and five `get_*` factories with `override`
- `AI/tests/test-scripts/test_llm_client.py` — 8 tests

---

### TASK-M1-P1B-04 — Rate-limit retry, connection check, 403 classification

**Commit:** `feat(llm): add rate-limit retry and 403 classification [TASK-M1-P1B-04]` (`1eb8490`)

**Files Modified / Created:**
- `AI/ai_service/llm/client.py` — adds `chat_completion`, `error_code`, `check_connection`, `check_embeddings`, `is_verified`, `reset_verified`, `__main__` block
- `AI/tests/test-scripts/test_llm_errors.py` — 10 tests

---

## Objectives Achieved

✅ **M1-R05 (connect to the AI service):** the AI service builds clients for chat and embeddings from `AISettings`, reaches the course gateway (verified live: chat 200, embeddings 200 with 1536 dims), retries rate limits with backoff, and reports connection state through `check_connection()` / `check_embeddings()`  
✅ **Offline test foundation:** `fakes.py` gives P3-P6 deterministic stand-ins for the OpenAI client, LangChain embeddings and chat models, and the Chroma embedding function  
⏳ **M1-R06 (single prompt and continuous chat):** not part of 1B.1; starts with P1B-05

**Key principles:**
- **Seam-based testing:** the fake replaces only the provider call, so the retry, backoff and error rules run for real in every test
- **Fail fast, name the cause:** missing keys raise errors that name the env var; auth errors are never retried; 403 is classified by whether the key has already worked
- **Model-scoped keys:** chat and embedding keys are never substituted for each other
- **No secrets in output:** keys appear in no log line, test output or this report
- **Testable by default:** every factory accepts `override`, and `chat_completion` accepts `sleep`, so tests need no network, no keys and no waiting

---

## Summary

**TASK-M1-P1B-01 to M1-P1B-04** deliver the LLM connection layer of the AI service:

- **M1-P1B-01 / 02** establish the offline test doubles that every later phase imports
- **M1-P1B-03** turns `AISettings` into real clients, with an `override` hook that lets a test inject a fake
- **M1-P1B-04** adds the one function that talks to the provider, `chat_completion()`, with retry, fail-fast and 403 classification, plus health checks and a manual smoke test

**Architecture achieves:**
- One place for provider access (`client.py`) and one place for test doubles (`fakes.py`)
- Business rules (retry, backoff, error classification) tested offline in milliseconds, with the real gateway reserved for a manual check and the opt-in live tests in P1B-08
- A stable contract of function signatures that P3-P6 can import without touching the provider
- 30 offline tests passing, and a live gateway check passing with exit code 0
