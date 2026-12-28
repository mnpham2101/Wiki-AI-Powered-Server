# Phase 1B.3 — Backend AI Proxy Implementation Report

## Introduction

This report covers the two backend tasks that let the frontend chat with the AI service without the backend ever importing AI code:

**Tasks Covered:**
- **TASK-M1-P1B-09** — Backend AI client: `AIClient`, `AIServiceError`, `get_ai_client` (`backend/app/ai_client.py`) and the fake HTTP test double (`backend/tests/fake_ai_http.py`)
- **TASK-M1-P1B-10** — `POST /api/chat` proxy route (`backend/app/ai_proxy/routes_chat.py`), registered in `backend/app/main.py`

**Key Implementation Details:**
- `AIClient` is the backend's single outbound call to the AI service (Phase 0 D3). It uses `requests` only and imports no AI package; `test_isolation.py` enforces this
- The HTTP object is injectable: `AIClient(base_url, http=requests)`. A test passes `FakeHttp` and nothing touches the network
- The route authenticates with the Phase 1A dependency `current_user`. An unknown or missing `X-User-Id` gets 401 and the AI service is never called
- `AIClient` turns every failure into one exception, `AIServiceError(status_code, detail)`. The route passes through the statuses the frontend can act on and turns everything else into 502
- The reply sent to the frontend carries `session_id` and `reply`; `turns` is logged but not returned
- Each action logs one `event=...` line under the logger `backend.ai_client`

## High-Level Architecture

### Where this sub-phase sits in Phase 1B

![Phase 1B data flow](../assets/phase-1b-flow.svg)

> **Scope note.** This sub-phase implements the two left-hand boxes of the diagram: the backend `POST /api/chat` route and `ai_client.py`. They call `POST /ai/chat`, which Phase 1B.2 built ([Phase1B2_Chat_report.md](Phase1B2_Chat_report.md)). The two sides were written independently against the shared contract (Phase 0 §3.4) and meet only over HTTP.
>
> | Diagram box | Status after 1B.3 |
> |---|---|
> | Backend `ai_client.py` (`AIClient`) | **Implemented** (P1B-09) |
> | Backend `POST /api/chat` | **Implemented** (P1B-10) |
> | AI service `POST /ai/chat`, `SessionStore`, `ChatSession` | Implemented in 1B.2 |
> | `llm/client.py`, `llm/fakes.py` | Implemented in 1B.1 ([Phase1B1_LLM_Connection_report.md](Phase1B1_LLM_Connection_report.md)) |
> | Frontend chat panel calling `/api/chat` | Not part of Phase 1B |

### The proxy path and how answers are mapped

![Backend proxy flow](../assets/phase-1b3-proxy-flow.svg)

The diagram shows four hops and one mapping table:
- **Frontend** sends `POST /api/chat` with `{session_id?, message}` and an `X-User-Id` header
- **Backend route** checks the user with `current_user`, then hands the message to the client
- **AIClient** posts `{session_id, message}` to `{ai_service_url}/ai/chat` with the same `X-User-Id`
- **AI service** verifies the user again, finds or creates the `ChatSession`, asks the LLM and answers `{session_id, reply, turns}`
- **Mapping table** (bottom): what the backend answers for each kind of AI result

The backend adds no chat logic of its own. It does not know about messages, trimming or tokens; that all lives in the AI service.

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The HTTP object is the seam. `AIClient` calls `self.http.request("POST", url, json=..., headers=..., timeout=...)`, which is the shape of both the `requests` module and `requests.Session`.
* Client tests pass a `FakeHttp`; route tests keep the real `AIClient` and give it a `FakeHttp` through a FastAPI dependency override.
* Everything above the seam runs for real: URL building, headers, status handling, error classification, route mapping and the `current_user` check against a real temporary SQLite database.

#### Production code and the seam

```python
# production code: backend/app/ai_client.py
class AIClient:
    def __init__(self, base_url: str, http=requests, timeout: float = 60.0): ...

    def _post(self, path, user_id, payload):
        try:
            # plug-in point: the requests module in production, FakeHttp in tests
            r = self.http.request("POST", f"{self.base_url}{path}", json=payload,
                                  headers={"X-User-Id": user_id}, timeout=self.timeout)
        except requests.RequestException:
            raise AIServiceError(503, "AI service unreachable")
        if r.status_code != 200:
            raise AIServiceError(r.status_code, detail_from(r))
        return r.json()


# test code: backend/tests/test_ai_proxy_chat.py
app.dependency_overrides[get_ai_client] = lambda: AIClient("http://ai.test", http=FakeHttp([...]))
```

#### What the fake returns, and which logic it exercises

`FakeHttp.request(...)` records the call, then either raises `error` or pops the next queued `FakeResponse`. `FakeResponse` exposes `status_code`, `.json()` and `.text`, and its `.json()` raises `ValueError` for a non-JSON body, like the real object.

| Fake script | Business logic exercised | Test |
|---|---|---|
| `[200 {session_id, reply, turns}]` | URL, JSON body, `X-User-Id` header and the `ai.chat.proxied` log line | `test_chat_posts_contract_body_and_user_header` |
| `[404 {"detail": "session not found"}]` | `AIServiceError` keeps status and detail | `test_ai_error_status_and_detail_are_kept` |
| `[500 "Internal Server Error"]` | non-JSON error body: detail falls back to the first 200 characters of the text | `test_non_json_error_body` |
| `error=ConnectionError` | transport failure becomes 503 and logs `ai.unreachable` | `test_unreachable_ai_service_is_503` |
| two `200` replies, same `session_id` | the second request forwards the `session_id` the first one returned | `test_two_turn_chat_is_proxied_with_session_id` |
| empty script, no/unknown user | 401 and `http.calls == []` | `test_missing_or_unknown_user_is_401_and_ai_not_called` |
| `[404 …]` through the route | pass-through of 404 and its detail | `test_ai_404_passes_through` |
| `error=ConnectionError` through the route | 503 `AI service unreachable` | `test_ai_down_is_503` |
| `[500 "boom"]` through the route | any other status becomes 502 | `test_ai_500_becomes_502` |

---

### 2. Business Decision Flow

#### 2.1 When the frontend sends a chat message

```
POST /api/chat   {session_id?, message}   X-User-Id: <id>
   ↓
FastAPI validates the body                 message 1..8000 chars, else 422
   ↓
Depends(current_user)                      missing/unknown id → 401 (AI not called)
   ↓
Depends(get_ai_client)                     AIClient(ai_service_url)
   ↓
ai.chat(user_id, message, session_id)
   ↓
POST {ai_service_url}/ai/chat              json={session_id, message}, header X-User-Id, timeout 60 s
   ↓
200  → log ai.chat.proxied → return {session_id, reply}
else → AIServiceError → route maps the status (see 2.2)
```

The route signature lists `current_user` before `get_ai_client`, so an unauthenticated caller is rejected before the client is built.

#### 2.2 Where the error is checked and turned into a decision

Two places decide, in this order:

| Layer | Input | Decision |
|---|---|---|
| `AIClient._post` | `requests.RequestException` (connection refused, timeout, …) | `AIServiceError(503, "AI service unreachable")`, log `ai.unreachable` |
| `AIClient._post` | status other than 200 | `AIServiceError(status, detail)`; `detail` is the JSON field `detail`, or the first 200 characters of the body if it is not JSON |
| `AIClient.chat` | any `AIServiceError` | log `ai.chat.failed` and re-raise unchanged |
| route `chat()` | status in `{401, 404, 422, 502, 503}` | same status, same detail |
| route `chat()` | any other status (for example 500) | 502, detail kept |

Passing the AI statuses through keeps the AI service's specific messages visible to the frontend, for example `session not found` (404) or `LLM error 403: budget exhausted` (503). Any other status, such as a bare 500, becomes 502 ("bad gateway"), which marks the failure as coming from the upstream AI service.

#### 2.3 Two identity checks

A chat request is authenticated twice, by two different services:

1. **Backend** `current_user` reads the user from the backend's own SQLite table. Unknown user: 401, and the AI service is not called.
2. **AI service** `verified_user` asks the backend `GET /api/users/{id}` (a user may read their own profile) and fails closed with 503 if the backend cannot answer.

The second check is the AI service's own protection (it must not trust a header it did not verify) and costs one extra HTTP round trip per chat message, backend to AI and back to backend. The two timeouts differ on purpose: 60 s for the LLM call, 5 s for the user check.

#### 2.4 What the proxy does not do

- It does not keep sessions. The `session_id` is created and owned by the AI service; the backend forwards whatever the frontend sends.
- It does not retry. Retrying on a rate limit is `chat_completion`'s job inside the AI service.
- It does not return `turns`. The frontend contract (§3.3) is `{session_id, reply}`; `turns` appears only in the backend log.

---

## Code Breakdown

### `backend/app/ai_client.py`

| Symbol | Task | Role |
|--------|------|------|
| `AIServiceError(status_code, detail)` | P1B-09 | The single exception the client raises, with the AI status and message |
| `AIClient.__init__(base_url, http, timeout)` | P1B-09 | Strips the trailing `/`; `http` defaults to `requests`; timeout 60 s |
| `AIClient._post(path, user_id, payload)` | P1B-09 | One POST with the `X-User-Id` header; transport error to 503; non-200 to `AIServiceError` |
| `AIClient.chat(user_id, message, session_id)` | P1B-09 | Posts `{session_id, message}` to `/ai/chat`, logs the outcome, returns the JSON |
| `get_ai_client()` | P1B-09 | Builds an `AIClient` from `get_settings().ai_service_url`; the dependency tests override |

### `backend/app/ai_proxy/routes_chat.py`

| Symbol | Task | Role |
|--------|------|------|
| `ChatIn` / `ChatOut` | P1B-10 | Request `{session_id?, message 1..8000}`; response `{session_id, reply}` |
| `PASS_THROUGH = {401, 404, 422, 502, 503}` | P1B-10 | AI statuses returned unchanged |
| `chat(body, user, ai)` | P1B-10 | `current_user` + `get_ai_client` dependencies; calls `ai.chat`; maps `AIServiceError` |

### `backend/tests/fake_ai_http.py`

| Symbol | Role |
|--------|------|
| `FakeResponse(status_code, payload)` | `.status_code`, `.json()` (raises `ValueError` for a string payload), `.text` |
| `FakeHttp(responses, error)` | Replaces `requests`: records `calls`, returns queued responses or raises `error` |

### Design rules enforced by the code

- **No AI import in `backend/app`.** `test_isolation.py` fails the suite if `ai_service`, `openai`, `langchain` or `chromadb` appears
- **No anonymous path.** `current_user` is the only way in; there is no default user
- **No fallback on failure.** An unreachable AI service is reported as 503, never answered with a canned reply
- **One log line per outcome** under `backend.ai_client`: `ai.chat.proxied`, `ai.chat.failed`, `ai.unreachable`. Keys and message text are not logged

---

## Test Coverage

**Test files:** `backend/tests/`

| File | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_ai_client.py` | P1B-09 | 4 | Contract body, URL and `X-User-Id` header; error status and detail kept; non-JSON error body; unreachable service is 503 and logged |
| `test_ai_proxy_chat.py` | P1B-10 | 6 | Two-turn chat forwards the returned `session_id`; missing or unknown user is 401 and the AI is not called; empty message is 422; AI 404 passes through; AI down is 503; AI 500 becomes 502 |
| `test_isolation.py` | P0-03 | 1 (existing) | The backend still imports no AI package |

**Total new: 10 tests, all offline (no network, no keys, no cost).** The full backend suite is 90 passed.

**Run tests:**
```powershell
cd AI-Harness\backend
python -m pytest tests\test_ai_client.py tests\test_ai_proxy_chat.py tests\test_isolation.py -v
python -m pytest -q          # whole backend suite
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

**Not run in this phase:** the manual end-to-end call (frontend request through the backend to the real gateway, described in the Phase 1B plan under P1B-10). It needs both services running and spends a few cents of key budget, so it is left for the user to run:

```powershell
$h  = @{ "X-User-Id" = "admin" }
$r1 = Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/chat -Headers $h -ContentType "application/json" `
      -Body (@{ message = "Remember: the codename is VELVET-ANCHOR-417. Reply only with 'Noted.'" } | ConvertTo-Json)
$r2 = Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/chat -Headers $h -ContentType "application/json" `
      -Body (@{ session_id = $r1.session_id; message = "What is the codename?" } | ConvertTo-Json)
$r2.reply   # contains VELVET-ANCHOR-417
```

---

## Integration with Other Phases

**Inputs used:**
- `BackendSettings.ai_service_url` and `get_settings()` (P0-02): where to send the request
- `current_user` and `GET /api/users/{id}` (P1A): backend authentication, and the endpoint the AI service calls to verify a user
- Logger naming `backend.*` and the `event=` log format (P0-05)
- `test_isolation.py` (P0-03): keeps AI packages out of `backend/app`

**Contract with Phase 1B.2:**
- The backend sends exactly the request `ChatIn` accepts and reads exactly the fields `ChatOut` returns (`session_id`, `reply`, `turns`)
- AI error details (`session not found`, `LLM error 403: budget exhausted`, …) reach the frontend unchanged

**Later phases:**
- P4 adds `embed_document` and P6 adds `ask` to `AIClient`, reusing `_post` and `AIServiceError`
- The frontend (Phase 6) adds `chat.ts` next to the other API clients and calls `POST /api/chat`

---

## Commits

### TASK-M1-P1B-09 — Backend AI client for chat

**Commit:** `feat(ai-proxy): add backend AI client for chat [TASK-M1-P1B-09]` (`9ef9cc9`)

**Files Created:**
- `backend/app/ai_client.py` — `AIServiceError`, `AIClient`, `get_ai_client`
- `backend/tests/fake_ai_http.py` — `FakeResponse`, `FakeHttp`
- `backend/tests/test_ai_client.py` — 4 tests

---

### TASK-M1-P1B-10 — Backend `POST /api/chat` proxy

**Commit:** `feat(ai-proxy): add POST /api/chat proxy route [TASK-M1-P1B-10]` (`75c6422`)

**Files Created / Modified:**
- `backend/app/ai_proxy/__init__.py` — empty package marker
- `backend/app/ai_proxy/routes_chat.py` — `ChatIn`, `ChatOut`, `chat()`
- `backend/app/main.py` — imports the router and includes it
- `backend/tests/test_ai_proxy_chat.py` — 6 tests

---

## Objectives Achieved

✅ **M1-R05 (connect to the AI service), backend side:** one client class is the only outbound path from the backend to the AI service, injectable and offline-testable  
✅ **M1-R06 (single prompt and continuous chat), backend side:** `POST /api/chat` forwards the message and the `session_id`, so the frontend gets continuous chat through `/api` only  
✅ **Isolation kept:** the backend still imports no AI package  
⏳ **Manual end-to-end through both services:** not run here (see Test Coverage)

**Key principles:**
- **Thin proxy:** no chat logic in the backend; sessions, memory and the LLM stay in the AI service
- **Fail closed, name the cause:** unknown user is 401 before any AI call; an unreachable AI service is 503, never a silent fallback
- **Honest error codes:** specific AI statuses pass through; unknown ones become 502
- **Testable by default:** `http` is injectable and the route takes its client from a dependency, so tests need no network and no keys

---

## Summary

**TASK-M1-P1B-09 and M1-P1B-10** deliver the backend half of chat:

- **M1-P1B-09** adds `AIClient`, the one place the backend talks to the AI service, with a single error type and an injectable HTTP object
- **M1-P1B-10** adds `POST /api/chat`, which authenticates with `current_user`, forwards through `AIClient` and maps the answer

Together with [Phase 1B.1](Phase1B1_LLM_Connection_report.md) and [Phase 1B.2](Phase1B2_Chat_report.md), this completes Phase 1B; see [Phase1B_Overall_report.md](Phase1B_Overall_report.md).
