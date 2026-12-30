# Phase 4 — User limitations, usage ledger and tracing (Milestone 2)

> Requirements: M2-R4.1 – M2-R4.8 ([requirements](../../../requirements/5.%20requirements_M2_harness_improvements.md#goal-4--user-limitations-usage-ledger-and-tracing)) · Level-2: AI-13 (token tracking per user, budgets, warn at 80%, LangSmith), AI-22 (per-user rate caps), BE-05 §5.3 (usage dashboard), §5.4 (`configure_token_budgets` → system_admin), §5.6 (rate limiting per user) · References: OWASP LLM *Unbounded Consumption* · Depends on: P1, P2-01 · Effort: S

## 1. Introduction

### What this phase changes and why

An assistant that keeps calling again with no stopping point needs two things: **limits** (loop limits, token budget, timeouts) and **measurement** (trace, tokens, latency, cost per turn). Today the harness has neither for users: one user can send unlimited requests, and the only stop is the gateway's own "budget exhausted" 403, which stops everyone at once.

Phase 4 adds, without new infrastructure:

- **Admission control in the backend** (the public boundary): per-user sliding-window rate limit, daily request and token quotas, per-role message length. The AI service is never called for a rejected request, so rejected traffic costs nothing.
- **A usage envelope from the AI service** (`usage` in every reply, filled from the OpenAI response's `usage` field and LangChain's usage callback) and a **ledger** row per request in SQLite, with cost from a price table.
- **Usage APIs** for users (own) and admins (all), and an admin API to edit limits, audited.
- **LangSmith tracing**, opt-in by env, with safe metadata.

Limits are per role with optional per-user overrides, so the system admin can give a demo account more room without changing code.

### Inputs

| Input | From |
|---|---|
| `current_user`, `require_roles`, `errors` (`BadRequest`, `Forbidden`) | M1 P1A |
| `audit_repo.append` | P2-01 |
| `ChatResult.usage`, `request_id` | P1-05, P1-06 |
| `chat_completion(client, model, messages)` | M1 P1B `llm/client.py` |
| Topic judge usage fields | P3-05 |

### Outputs

| Output | Used by |
|---|---|
| Tables `usage_limits`, `user_limit_overrides`, `usage_ledger` | P5, P6, P7 |
| `backend/app/limits/service.py::admit`, `effective_limits`, `SlidingWindowRateLimiter` | `/api/chat`, P5 `ask_wiki`, P6 `/api/assistant`, P7 agent reviews (`kind="review"`), P7 router turns (`kind="converse"`, `require_assistant`) |
| `backend/app/usage/repo.py::record`, `quota_status` | same |
| `GET /api/me/usage`, `GET /api/admin/usage`, `PUT /api/admin/limits/{role}`, `PUT /api/admin/users/{user_id}/limits` | frontend, demo |
| `AI/ai_service/operations/usage.py::UsageMeter`, `operations/tracing.py` | P3-05, P6, P7 |

## 2. Plan

### From → to

| # | Item | M1 (from) | M2 (to) | Why it is better | Req |
|---|---|---|---|---|---|
| 1 | Limits | none | `usage_limits` per role + `user_limit_overrides` | Admin-tunable budgets (AI-13, BE-05 §5.4) | R4.1 |
| 2 | Rate | unlimited | in-memory sliding window per user (60 s) in the backend; 429 + `Retry-After` | Stops bursts before they cost anything (AI-22) | R4.2 |
| 3 | Daily quota | none | requests/day and tokens/day from the ledger (UTC day); 429 with reset time | One user cannot drain the shared gateway budget | R4.3 |
| 4 | Message size | 8,000 chars for everyone | per-role `max_message_chars` (≤ 8,000) → 422 | Cheapest token control | R4.3 |
| 5 | Usage numbers | discarded | `usage` envelope; `usage_ledger` row per request incl. blocked ones; cost via `MODEL_PRICES_JSON` | Cost attributed per user and request | R4.4 |
| 6 | Feedback to user | none | `quota {requests_left, tokens_left, warning}`; banner at ≥ 80% | Warn before the hard stop (AI-13) | R4.5 |
| 7 | Visibility | none | `/api/me/usage`, `/api/admin/usage`; limit edits audited | Usage dashboard data (BE-05 §5.3) | R4.6 |
| 8 | Tracing | none | LangSmith via env; metadata `request_id`, role, `user_hash`; no secrets | Trace each run without code changes | R4.7 |

### 2.1 Tables and default limits

```sql
CREATE TABLE IF NOT EXISTS usage_limits (
  role                TEXT PRIMARY KEY,
  requests_per_minute INTEGER NOT NULL,
  requests_per_day    INTEGER NOT NULL,
  tokens_per_day      INTEGER NOT NULL,
  max_message_chars   INTEGER NOT NULL,
  assistant_enabled   INTEGER NOT NULL DEFAULT 0,
  updated_by          TEXT NOT NULL DEFAULT 'system',
  updated_at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_limit_overrides (
  user_id             TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  requests_per_minute INTEGER, requests_per_day INTEGER, tokens_per_day INTEGER,
  max_message_chars   INTEGER, assistant_enabled INTEGER,      -- NULL = use the role default
  updated_by TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_ledger (
  entry_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at        TEXT NOT NULL,
  day               TEXT NOT NULL,             -- UTC YYYY-MM-DD, indexed
  user_id           TEXT NOT NULL,
  role              TEXT NOT NULL,
  request_id        TEXT NOT NULL,
  endpoint          TEXT NOT NULL,             -- chat | assistant | mcp.ask_wiki | review | route
  outcome           TEXT NOT NULL,             -- answered | partial | blocked:<reason> | rejected:<limit> | error
  model             TEXT NOT NULL DEFAULT '',
  llm_calls         INTEGER NOT NULL DEFAULT 0,
  tool_calls        INTEGER NOT NULL DEFAULT 0,
  prompt_tokens     INTEGER NOT NULL DEFAULT 0,
  completion_tokens INTEGER NOT NULL DEFAULT 0,
  cost_usd          REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS usage_by_user_day ON usage_ledger(user_id, day);
```

Seed defaults (open question 4 in the README):

| role | req/min | req/day | tokens/day | max chars | assistant |
|---|---|---|---|---|---|
| viewer | 10 | 100 | 100,000 | 2,000 | no |
| editor | 20 | 300 | 300,000 | 8,000 | yes |
| workspace_admin | 20 | 300 | 300,000 | 8,000 | yes |
| knowledge_curator | 30 | 500 | 500,000 | 8,000 | yes |
| system_admin | 30 | 500 | 500,000 | 8,000 | yes |

Rejected requests (`rejected:rate`, `rejected:quota`) are written to the ledger with zero tokens but do **not** count toward `requests_per_day` (otherwise a user stuck at the limit could never recover).

### 2.2 Admission

```
admit(db, user, kind, message_chars, now)
  limits = effective_limits(db, user)
  if kind == "assistant" → require_assistant(limits)    → 403 "assistant mode is not enabled for your role"
  if kind == "review" and user.role != knowledge_curator → 403 "only knowledge curators run agent reviews"
  if kind != "review" and message_chars > limits.max_message_chars
                                                         → 422 "message too long (max N characters)"
  if not rate_limiter.allow(user_id, limits.rpm, now)    → 429, Retry-After = seconds until the oldest hit leaves the window
  used = quota_status(db, user_id, today)
  if used.requests >= limits.req_day or used.tokens >= limits.tokens_day
                                                         → 429, detail includes reset_at (next 00:00 UTC)
  return limits, used
```

Kinds: `chat`, `assistant` (P6), `mcp.ask_wiki` (P5), `review` (P7, M2-R4.8), `converse` (P7 router, M2-R4.8). A `converse` turn is admitted once, before routing, with the same rate, length and quota checks as `chat`; the router's dispatcher then calls `require_assistant(limits)` for an assistant part, without a second rate-limit hit. Ledger rows with `endpoint="route"` (the router's own model call) count toward `tokens_per_day` but not toward `requests_per_day`. A review is admitted once when it starts; it runs many model calls in the background, and its single ledger row (`endpoint="review"`, all calls summed) is written when it ends, so the token quota applies to the next request after it.

The rate limiter is in-process (`dict[user_id, deque[timestamps]]` + lock, injectable clock). With one backend worker in M2 this is exact; multi-worker needs Redis (M3, BE-11).

Error body for 429: `{"detail": "...", "limit": "rate"|"requests_per_day"|"tokens_per_day", "retry_after_s": n}`, header `Retry-After: n`.

### 2.3 Usage envelope, ledger, warnings

AI side:

- `llm/client.py` gains `chat_completion_with_usage(...) -> (text, {"prompt_tokens", "completion_tokens"})` reading `response.usage` (the existing `chat_completion` calls it and drops the usage, so M1 callers stay unchanged).
- `operations/usage.py::UsageMeter` accumulates calls per request: `add_completion(model, usage)`, `add_tool_call()`, `add_judge(usage)`; LangChain paths (judge, agent) use `langchain_core.callbacks.UsageMetadataCallbackHandler` and feed its totals into the meter.
- `ChatResult.usage` comes from the meter.

Backend side:

- `usage_repo.record(db, user, request_id, endpoint, outcome, usage)` computes `cost_usd = prompt/1e6 × input_price + completion/1e6 × output_price` from `MODEL_PRICES_JSON` (env, e.g. `{"gpt-4o-mini": {"input": 0.15, "output": 0.60}}`; unknown model → 0 and a warning).
- `quota_status` → `{requests, tokens, requests_left, tokens_left, warning}` with `warning = max(requests/req_day, tokens/tokens_day) >= 0.8`.
- `/api/chat` response gets `quota`; the frontend shows a yellow banner when `warning` is true and the 429 detail when blocked.

### 2.4 Usage and limits APIs

| Method & path | Role | Response |
|---|---|---|
| `GET /api/me/usage?days=7` | any | per-day rows for the caller + current `quota` + effective limits |
| `GET /api/admin/usage?day=YYYY-MM-DD` | system_admin, knowledge_curator, workspace_admin | per-user totals (requests, tokens, cost, blocked counts) for that day |
| `GET /api/admin/limits` | system_admin | role defaults + overrides |
| `PUT /api/admin/limits/{role}` | system_admin | updated row; audit `limits.role_updated` with before/after |
| `PUT /api/admin/users/{user_id}/limits` / `DELETE …` | system_admin | override row; audit `limits.user_override_set` / `_removed` |

### 2.5 LangSmith tracing (opt-in)

- Enabled only when `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are set (env-only). `LANGSMITH_PROJECT=ai-harness-dev` default in `.env.example` (commented).
- `operations/tracing.py::run_config(ctx, name)` returns a LangChain `RunnableConfig` with `run_name=name`, `tags=[f"role:{ctx.role}", "m2"]`, `metadata={"request_id", "user_hash": sha256(user_id)[:12], "session_id"}`; used by the judge (P3-05) and the agent (P6). The raw OpenAI SDK path in `ChatSession` is wrapped with `langsmith.wrappers.wrap_openai` only when tracing is enabled.
- Never put API keys, the service token, document contents of other users or raw ledger rows in metadata. When LangSmith is unreachable the request continues; local `event=harness.step` logs remain the fallback.

## 3. Data path

```
browser ─► /api/chat ─► admit() ──rejected──► 429/422/403 + ledger row (rejected:*)      [no AI call]
                          │ ok
                          ▼
                   AIClient.chat ─► AI: pipeline + UsageMeter ─► envelope {reply, guard, usage}
                          │
                          ▼
                   usage_repo.record(...)  ─► quota_status ─► response {reply, guard, quota}
```

## 4. Tasks

### TASK-M2-P4-01 — Limits and ledger tables with defaults

- **Traces:** M2-R4.1
- **Objective:** the three tables, role defaults seeded, `effective_limits(db, user)`.
- **Files:** modify `backend/app/db.py`; create `backend/app/limits/__init__.py`, `limits/repo.py`, `limits/seed.py`, `backend/app/usage/__init__.py`, `usage/repo.py` (table access only), `backend/tests/test_limits_repo.py`; modify `main.py` (seed).
- **Changes:**

```python
# backend/app/limits/repo.py
from dataclasses import dataclass

FIELDS = ("requests_per_minute", "requests_per_day", "tokens_per_day", "max_message_chars", "assistant_enabled")


@dataclass(frozen=True)
class Limits:
    requests_per_minute: int
    requests_per_day: int
    tokens_per_day: int
    max_message_chars: int
    assistant_enabled: bool


def effective_limits(db, user: dict) -> Limits:
    base = dict(db.execute("SELECT * FROM usage_limits WHERE role = ?", (user["role"],)).fetchone())
    over = db.execute("SELECT * FROM user_limit_overrides WHERE user_id = ?", (user["user_id"],)).fetchone()
    if over:
        base |= {k: over[k] for k in FIELDS if over[k] is not None}
    return Limits(*(base[k] for k in FIELDS[:4]), bool(base["assistant_enabled"]))
```

- **Tests:** five role rows after start; override replaces only non-null fields; deleting a user cascades its override; seeding twice keeps admin edits.
- **Verify:** backend suite green.
- **Commit:** `feat(limits): add role limits, overrides and ledger [TASK-M2-P4-01]`

### TASK-M2-P4-02 — Per-user rate limiter and `admit`

- **Traces:** M2-R4.2, M2-R4.8
- **Objective:** `SlidingWindowRateLimiter` and the `admit` function (rate part + message length + assistant flag + review role rule + `converse` kind); `/api/chat` calls it.
- **Files:** create `backend/app/limits/service.py`, `backend/tests/test_limits_service.py`; modify `backend/app/errors.py` (add `TooManyRequests(429)` with `retry_after_s`, handler sets `Retry-After`), `backend/app/ai_proxy/routes_chat.py`.
- **Changes:**

```python
# backend/app/limits/service.py
import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    def __init__(self, window_s: float = 60.0, clock=time.monotonic):
        self.window, self.clock = window_s, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int) -> tuple[bool, int]:
        now = self.clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= limit:
                return False, int(self.window - (now - q[0])) + 1
            q.append(now)
            return True, 0


RATE = SlidingWindowRateLimiter()


def admit(db, user: dict, kind: str, message_chars: int, limiter: SlidingWindowRateLimiter = RATE):
    limits = effective_limits(db, user)
    if kind == "assistant":
        require_assistant(limits)
    if kind == "review" and user["role"] != "knowledge_curator":
        raise Forbidden("only knowledge curators run agent reviews")
    if kind != "review" and message_chars > limits.max_message_chars:
        raise BadRequest(f"message too long (max {limits.max_message_chars} characters)")
    ok, retry = limiter.allow(user["user_id"], limits.requests_per_minute)
    if not ok:
        raise TooManyRequests("too many requests, slow down", limit="rate", retry_after_s=retry)
    return limits


def require_assistant(limits) -> None:
    if not limits.assistant_enabled:
        raise Forbidden("assistant mode is not enabled for your role")
```

The limiter is provided through a dependency (`get_rate_limiter`) so tests inject one with a fake clock.

- **Tests:** n allowed, (n+1)th → 429 with `Retry-After`; after the window → allowed again; users are independent; long message → 422 and no AI call (fake AI records nothing); viewer on `assistant` → 403; editor on `review` → 403; curator on `review` with `message_chars=0` → admitted; `converse` with a too-long message → 422; `require_assistant` on a role with `assistant_enabled=no` → 403 and counted by the rate limiter.
- **Verify:** backend suite green.
- **Commit:** `feat(limits): add per-user rate limit at admission [TASK-M2-P4-02]`

### TASK-M2-P4-03 — Daily request and token quotas

- **Traces:** M2-R4.3, M2-R4.8
- **Objective:** `admit` also checks the day's ledger totals.
- **Files:** modify `backend/app/limits/service.py`, `backend/app/usage/repo.py` (`quota_status(db, user_id, day, limits)`); tests.
- **Changes:** `quota_status` sums `prompt_tokens + completion_tokens` and counts rows with `outcome NOT LIKE 'rejected:%'` and `endpoint != 'route'` for `day = today_utc()`; `admit` raises `TooManyRequests(limit="requests_per_day"|"tokens_per_day", retry_after_s=seconds_to_utc_midnight)`.
- **Tests:** pre-insert ledger rows to 100% → 429 with the right `limit`; rows from yesterday do not count; rejected rows do not count; `route` rows add tokens but no request; reset time correct with a fixed clock.
- **Verify:** backend suite green.
- **Commit:** `feat(limits): enforce daily request and token quotas [TASK-M2-P4-03]`

### TASK-M2-P4-04 — Usage envelope and ledger write

- **Traces:** M2-R4.4, M2-R4.8
- **Objective:** real token numbers in `usage`; one ledger row per request with cost. `usage_repo.record` accepts any endpoint name from the list in §2.1 and an `outcome` of `partial` (used by P7 reviews), so P7 writes its row without changing this module.
- **Files:** modify `AI/ai_service/llm/client.py` (`chat_completion_with_usage`), `AI/ai_service/context/history.py` (`ChatSession.ask` returns usage via `last_usage`), create `AI/ai_service/operations/usage.py`; modify `orchestration/chat_pipeline.py`; backend `usage/repo.py::record`, `config.py` (`model_prices: dict` from `MODEL_PRICES_JSON`), `ai_proxy/routes_chat.py`; tests both sides; `.env.example`.
- **Changes (AI):**

```python
# AI/ai_service/operations/usage.py
from dataclasses import dataclass, asdict


@dataclass
class UsageMeter:
    model: str = ""
    llm_calls: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    judge_calls: int = 0

    def add_completion(self, model: str, usage: dict) -> None:
        self.model, self.llm_calls = model, self.llm_calls + 1
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)

    def add_judge(self, usage: dict) -> None:
        self.judge_calls += 1
        self.prompt_tokens += usage.get("input_tokens", usage.get("prompt_tokens", 0))
        self.completion_tokens += usage.get("output_tokens", usage.get("completion_tokens", 0))

    def as_dict(self) -> dict:
        return asdict(self)
```

`FakeOpenAIClient` returns a `usage` object (`prompt_tokens=10, completion_tokens=5` by default) so tests can assert numbers.

- **Changes (backend):** after every AI reply (and in the `except AIServiceError` path with `outcome="error"`), `usage_repo.record(...)`; blocked replies use `outcome=f"blocked:{guard.reason}"`; admission rejections are recorded in the exception handler path with `outcome=f"rejected:{limit}"`.
- **Tests:** answered chat → ledger row with tokens 10/5 and cost from a test price table; blocked → row with 0 answer tokens (plus judge tokens if any); unknown model → cost 0 and `event=usage.unknown_price`; AI service down → `outcome=error`.
- **Verify:** both suites green.
- **Commit:** `feat(usage): record tokens and cost per request [TASK-M2-P4-04]`

### TASK-M2-P4-05 — Quota status in replies and the 80% banner

- **Traces:** M2-R4.5
- **Objective:** `/api/chat` returns `quota`; the UI warns at 80% and explains 429s.
- **Files:** modify `backend/app/ai_proxy/routes_chat.py` (`ChatOut.quota`), `frontend/lvl2/src/api/chat.ts` (type), the chat view component that renders replies (`components/chat/*`, banner inside the prompt panel); backend tests.
- **Tests:** backend at 79% → `warning=false`; 80% → `true`; values of `requests_left`/`tokens_left` correct.
- **Verify:** backend suite green; `npm run build`; manual: set `editor` override `requests_per_day=5`, send 4 → banner, 6th → 429 message "Daily limit reached, resets at 07:00" (local time of 00:00 UTC).
- **Commit:** `feat(usage): return quota status and warn at 80% [TASK-M2-P4-05]`

### TASK-M2-P4-06 — Usage and limits APIs

- **Traces:** M2-R4.6
- **Objective:** endpoints in §2.4 with role checks and audit for edits.
- **Files:** create `backend/app/usage/routes.py`, `backend/app/limits/routes.py`, `backend/app/limits/schemas.py`, `backend/tests/test_usage_api.py`, `backend/tests/test_limits_api.py`; modify `main.py`.
- **Tests:** `/api/me/usage` for viewer returns only own rows; `/api/admin/usage` 200 for admin/curator/workspace_admin, 403 for editor/viewer; `PUT /api/admin/limits/editor` as admin → updated + audit row with before/after; as workspace_admin → 403; validation: negative numbers → 422, `max_message_chars > 8000` → 422.
- **Verify:** backend suite green.
- **Commit:** `feat(usage): add usage and limits admin APIs [TASK-M2-P4-06]`

### TASK-M2-P4-07 — LangSmith tracing, opt-in

- **Traces:** M2-R4.7
- **Objective:** traces appear in LangSmith when enabled; nothing changes when disabled; metadata is safe.
- **Files:** create `AI/ai_service/operations/tracing.py`, `AI/tests/test-scripts/test_tracing.py`; modify `context/history.py` (wrap the OpenAI client with `langsmith.wrappers.wrap_openai` only when enabled), `.env.example` (commented block), `AI/README.md` (how to enable).
- **Changes:**

```python
# AI/ai_service/operations/tracing.py
import hashlib
import os


def tracing_enabled() -> bool:
    return os.getenv("LANGSMITH_TRACING", "").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))


def run_config(ctx, name: str, session_id: str | None = None) -> dict:
    return {"run_name": name, "tags": [f"role:{ctx.role}", "m2"],
            "metadata": {"request_id": ctx.request_id, "session_id": session_id or "",
                         "user_hash": hashlib.sha256(ctx.user_id.encode()).hexdigest()[:12]}}
```

- **Tests:** disabled by default; enabled only with both env vars; metadata has no raw `user_id`, no key-like values (regex `sk-|lsv2_`), no message text.
- **Verify:** AI suite green; manual: set the env vars, send one chat, open the LangSmith project, find the run by `request_id` metadata.
- **Commit:** `feat(ops): add opt-in LangSmith tracing [TASK-M2-P4-07]`

## 5. Phase 4 done when

- Both suites green; manual P4-05 scenario works; `GET /api/admin/usage` shows today's tokens and cost after a few chats.

## 6. Risks and open questions

| Risk | Mitigation |
|---|---|
| In-memory rate limiter resets on restart or differs per worker | M2 runs one backend worker; documented; Redis limiter in M3 (BE-11) |
| Gateway `usage` missing for some responses | Missing fields count as 0 with `event=usage.missing`; tiktoken estimate can be added later |
| Price table goes stale | Prices in env, shown in `/api/admin/usage` response for transparency |
| Ledger grows | Index on `(user_id, day)`; retention job is M3 |

Open questions: (1) default limits table (README Q4); (2) should hitting the token quota downgrade to a cheaper model instead of refusing (AI-13 option)? Proposed: refuse in M2 (only one chat model on the model gateway).
