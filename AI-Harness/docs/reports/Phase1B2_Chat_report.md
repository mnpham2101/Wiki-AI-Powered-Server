# Phase 1B.2 — ChatSession and SessionStore: Architecture and Detailed Design

## Introduction

This report explains how multi-turn chat works in the AI service: how a request reaches a `ChatSession`, where the conversation memory lives, and how sessions are kept apart.

**Tasks covered:**
- **TASK-M1-P1B-05** — `ChatSession`, `ask_once`, token counting and history trimming (`ai_service/llm/chat.py`)
- **TASK-M1-P1B-06** — `SessionStore`, the in-memory registry of sessions (`ai_service/llm/sessions.py`)
- **TASK-M1-P1B-07** — `POST /ai/chat` and user verification, shown here only as the caller of the two classes (`api/routes_chat.py`, `api/auth.py`)

**Key points:**
- The LLM is **stateless**. A `ChatSession` is the memory: a list of messages that is resent in full on every call.
- One `SessionStore` per process holds many `ChatSession` objects in a dict keyed by `session_id`.
- Every session has an `owner_id`. Asking for someone else's session gives the same error as an unknown id.
- Everything is in memory: sessions are lost when the AI service restarts.

---

## 1. HLD Architecture

### 1.1 Call flow: `POST /ai/chat`

![POST /ai/chat call flow](../assets/chat-session-callflow.svg)

> **Scope note.** The backend proxy (`POST /api/chat`, tasks P1B-09 and P1B-10) had not been built when this diagram was drawn, so the first lifeline is dashed. It has since been implemented in Phase 1B.3: see [Phase1B3_Backend_Proxy_report.md](Phase1B3_Backend_Proxy_report.md). The AI service receives the same request shape either way. For the whole phase see [Phase1B_Overall_report.md](Phase1B_Overall_report.md).

**Ordering matters.** `user_id` is declared before `store` in the route signature, so an unverified caller gets 401 before the store, and therefore the LLM key, is touched.

**Error mapping** (`_to_http`): unknown session 404; provider rejects the key 502; 403 on a key+model that already worked once 503 `budget exhausted`; 403 before any success 502; rate limit or connection error 503; other provider status 502.

### 1.2 Class diagram

![Class diagram](../assets/chat-session-classes.svg)

| Relation | Meaning |
|---|---|
| `routes_chat` holds one `SessionStore` | The module variable `_store`. It is the only place a store is created |
| `SessionStore` owns 0..* `ChatSession` | Composition through `_sessions: dict[str, ChatSession]`. A session exists only inside the store |
| `SessionStore` raises `SessionNotFoundError` | Subclass of `KeyError`; the route turns it into 404 |
| `SessionStore` hands `client` to each `ChatSession` | One `OpenAI` client instance is shared by every session |
| `ChatSession` uses `count_tokens` / `trim_history` | Token budget control with `tiktoken` |
| `ChatSession` calls `chat_completion` | Retry on 429, fail fast on 401, mark the key+model as verified |
| `routes_chat` depends on `verified_user` | FastAPI `Depends`; resolved before the store |

---

## 2. Detailed Design

### 2.1 `ChatSession`

#### Stateless: why the list exists

- The chat API keeps no conversation between calls. If the model is only sent "Is it easy?", it has no idea what "it" is. 
- "stateless history" pattern keep every message in a list and send the **whole list** each time. The list is the memory, and `ChatSession` owns it.

#### Structure of the message list

![messages list and message structure](../assets/chat-session-messages.svg)

`self.messages` is a `list[dict]`. Each element is one dict with exactly two keys:

```python
[
    {"role": "system",    "content": "You are helpful."},
    {"role": "user",      "content": "What is Python?"},
    {"role": "assistant", "content": "Python is a programming language."},
    {"role": "user",      "content": "Is it easy?"},
    {"role": "assistant", "content": "Yes, very beginner-friendly."},
]
```

| Key | Type | Meaning |
|---|---|---|
| `role` | `"system"`, `"user"` or `"assistant"` | Who is speaking |
| `content` | `str` | The text, sent to the model as is |

| Role | Created by | Rules |
|---|---|---|
| `system` | `__init__`, from `system_prompt` | Always index `[0]`; never trimmed away |
| `user` | start of `ask()` | Removed again if the LLM call fails, so no unanswered question stays in the history |
| `assistant` | end of `ask()`, after a successful call | Stored so the next turn can see it |

The list is only ever appended to, or trimmed from the front, so list order is time order: after the system message, `user, assistant` pairs follow, one pair per turn.

#### How the list is built up: `ask()`

A conversation spans several HTTP requests. Steps 0a to 0c happen **before** `ask()` runs and decide which `ChatSession` (and so which `messages` list) the question goes to. Steps 1 to 5 run **inside** `ask()`.

##### Before `ask()`: where the session comes from (steps 0a-0c)

The server never guesses whether a request is the first one. The **client** says so by leaving `session_id` out (or `null`). The very first message of a conversation has no id because no session exists yet; the id is created by the server and handed back in the reply.

```jsonc
// step 0a: turn 1. The client has no session_id yet, so it sends none
POST /ai/chat
{ "message": "What is Python?" }                 // no session_id

// SessionStore.get_or_create(None, owner_id):
//   session_id is None -> new conversation
//   -> ChatSession(uuid4().hex[:12], ...) is created, __init__ sets messages = [system]
//   -> it is stored in SessionStore._sessions under its new id

// step 0b: the reply carries the new id; the client must keep it for the next request
{ "session_id": "3f9a1c2b7d0e", "reply": "Python is a programming language.", "turns": 1 }

// step 0c: turn 2. The client sends the id back
POST /ai/chat
{ "session_id": "3f9a1c2b7d0e", "message": "Is it easy?" }

// SessionStore.get_or_create("3f9a1c2b7d0e", owner_id):
//   id found and owner matches -> returns the SAME ChatSession object
//   __init__ does not run again, so messages still holds turn 1
```

| Step | Request | What happens | `messages` |
|---|---|---|---|
| 0a | Turn 1, **no** `session_id` | `get_or_create(None, owner)` creates a new `ChatSession`; `__init__` runs once | `[system]` |
| 0b | Reply to turn 1 | The reply returns the new `session_id`; the client must store it | |
| 0c | Turn 2, **with** `session_id` | `get_or_create(id, owner)` returns the existing object; `__init__` is skipped | `[system, u1, a1]` (kept from turn 1) |

If the client forgets step 0b and omits `session_id` again, step 0a repeats: every request starts a new session with an empty history, which behaves like single-turn chat.

##### Inside `ask()` (steps 1-5)

Messages are added with `list.append`, which puts one dict at the **end** of the list. A user message goes in at step 1, the assistant message at step 4, so each turn adds a user/assistant pair after the earlier ones. Only the trim in step 2 changes the front of the list.

```python
def ask(self, question: str) -> str:
    # Steps 0a-0c happen before ask() runs, across HTTP requests:
    # step 0a: the first request has no session_id, so SessionStore creates this ChatSession
    # step 0b: the client sends the returned session_id back with its next message
    # step 0c: SessionStore returns this same object, so self.messages still holds every earlier turn
    with self._lock:
        # step 1: append the new question at the end, after all earlier turns
        self.messages.append({"role": "user", "content": question})
        if self.max_history_tokens:
            # step 2: over the token budget: drop the oldest user+assistant pair (system message stays)
            self.messages = trim_history(self.messages, self.max_history_tokens, self.model)
        try:
            # step 3: send the WHOLE list: the LLM is stateless and only knows earlier turns because we resend them
            reply = chat_completion(self.client, self.model, self.messages)
        except Exception:
            self.messages.pop()   # step 3 failed: undo step 1, do not keep an unanswered user message
            raise
        # step 4: append the reply at the end, so the next turn's request includes it
        self.messages.append({"role": "assistant", "content": reply})
        # step 5: count the turn, then log and return the reply
        self.turns += 1
        return reply
```

How `messages` changes at each step (`u1`/`a1` are the question and reply of turn 1, `u2`/`a2` of turn 2):

| Step | Action | `messages` in turn 1 | `messages` in turn 2 |
|---|---|---|---|
| 0a / 0c | create the session (turn 1) or look it up (turn 2) | `[system]` (new) | `[system, u1, a1]` (existing) |
| 1 | `append` the user message at the end | `[system, u1]` | `[system, u1, a1, u2]` |
| 2 | trim the front if over budget | unchanged (small) | unchanged (small) |
| 3 | send the whole list to the LLM | sends 2 messages: `[system, u1]` | sends 4 messages: `[system, u1, a1, u2]` |
| 4 | `append` the assistant reply at the end | `[system, u1, a1]` | `[system, u1, a1, u2, a2]` |
| 5 | `turns += 1`, log, return the reply | `turns = 1` | `turns = 2` |

After turn 2 the list is `[0] system, [1] u1, [2] a1, [3] u2, [4] a2`, the five messages in the figure above. The request of turn 2 carries `[0]` to `[3]`; the new reply becomes `[4]` only after the call returns.

If step 3 raises (rate limit, provider error), the `except` branch pops the question that step 1 added, so `messages` is exactly as it was before the call and `turns` is unchanged. The caller can retry the same question.

#### Trimming

Each turn adds two messages, so the list grows without limit. Before sending, `trim_history` checks the size:

- `count_tokens` sums `len(enc.encode(content)) + 4` for every message, plus 3 for the reply primer, using the `tiktoken` encoding of the model (falls back to the `gpt-4o-mini` encoding for model names `tiktoken` does not know).
- While the total is over `max_history_tokens` (default 3000) and more than two messages remain, it deletes `[1:3]`, the oldest user+assistant pair.
- It always keeps the system message and the newest user message, even if that alone is over budget.
- The trimmed list **replaces** `self.messages`, so dropped turns are forgotten for good. A `chat.trimmed` log line records how many messages were dropped.

#### Concurrency

`self._lock` makes `ask()` one critical section. FastAPI runs sync routes in a thread pool, so two requests for the same session could otherwise interleave their appends and corrupt the order. With the lock, the second request waits for the first.

#### `ask_once`

`ask_once(question)` builds a two-message list (`system` + `user`), makes one call and keeps nothing. It is the single-prompt case of M1-R06; `ChatSession` is the continuous case.

### 2.2 `SessionStore`

#### The hierarchy

![SessionStore hierarchy](../assets/chat-session-store-hierarchy.svg)

```
App runtime (FastAPI)
└─ routes_chat._store                       one SessionStore per process
   └─ SessionStore
      ├─ client, model, system_prompt, max_history_tokens   shared settings
      └─ _sessions: dict[str, ChatSession]                  key = session_id
         ├─ "3f9a1c2b7d0e" → ChatSession (owner "alice")
         │                    └─ messages = [system, user, assistant, user, assistant]
         └─ "a7f2e9c1b3d6" → ChatSession (owner "bob")
                              └─ messages = [system, user, assistant]
```

Each `ChatSession` has its own `messages` list, so histories never mix. The store is only a registry: it finds sessions but does not know what is inside them.

#### How the store is created

`get_session_store()` is a lazy singleton: a module-level `_store` starts as `None`, the first call builds the store from `get_settings()` and the OpenAI client, and every later call returns the same object. If `LLM_API_KEY` is empty, `LLMNotConfiguredError` becomes a 503. `reset_session_store()` sets `_store` back to `None`; tests use it.

#### `get_or_create(session_id, owner_id)`

| Input | Result |
|---|---|
| `session_id is None` | Build `ChatSession(uuid4().hex[:12], …, owner_id)`, store it, log `chat.session_created` |
| id exists and `owner_id` matches | Return the existing object (history kept) |
| id unknown | `SessionNotFoundError`, log `chat.session_not_found` |
| id exists but belongs to another user | The **same** `SessionNotFoundError` |

Using one error for "unknown" and "not yours" means a caller cannot probe which ids exist. The session id is 12 hex characters (48 bits) from `uuid4`, generated by the standard library; the owner check, not secrecy of the id, is what protects a session.

`SessionStore._lock` covers `get_or_create`, so two simultaneous "new conversation" requests cannot corrupt the dict. The lock is released before `ask()` runs, so a slow LLM call blocks only its own session (through `ChatSession._lock`), not the whole store.

#### Lifetime and limits

- Sessions live in process memory: they are lost when the AI service restarts.
- Nothing evicts old sessions, so memory grows with the number of conversations (accepted for Milestone 1; persistence is a later milestone).
- `get_session_store()` has no lock around the lazy creation, so two truly simultaneous first requests could each build a store and one would be discarded together with its sessions. It is harmless in practice (the first request normally arrives alone), but worth knowing.

---

## Code Breakdown

| File | Symbol | Role |
|---|---|---|
| `ai_service/llm/chat.py` | `count_tokens`, `trim_history` | Token budget with `tiktoken`; drop the oldest user+assistant pair |
| | `ask_once` | One system + user prompt, no memory |
| | `ChatSession` | Owns `messages`, `turns`, `owner_id`; `ask()` appends, trims, sends, appends |
| `ai_service/llm/sessions.py` | `SessionNotFoundError` | Unknown id or someone else's id |
| | `SessionStore` | Registry `_sessions`; `get_or_create`; `__len__` |
| `ai_service/api/routes_chat.py` | `get_session_store`, `chat`, `_to_http` | Singleton, route and error mapping |
| `ai_service/api/auth.py` | `verified_user` | Backend check of `X-User-Id` |

## Test Coverage

| File | Task | Tests | What it proves |
|---|---|---|---|
| `test_chat_session.py` | P1B-05 | 6 | Single prompt sends system + user; turn 2 resends turn 1; sessions do not share history; history is trimmed to the budget; trim keeps system + newest user; a failed call leaves no unanswered message |
| `test_session_store.py` | P1B-06 | 5 | New session gets a 12-char hex id; same id and owner returns the same object; unknown id raises; another user's id raises; two sessions keep separate history |
| `test_routes_chat.py` | P1B-07 | 16 | Route happy path and history, 401/503 user checks before any LLM call, 404, 422, LLM error mapping including the 403 budget rule |
| `test_llm_live.py` | P1B-08 | 5 (opt-in) | The same flows against the real gateway |

All offline tests use `FakeOpenAIClient`, which records the `messages` it receives. That is how the tests prove that turn 2 really resends turn 1.

```powershell
cd AI-Harness\AI
python -m pytest -q          # offline; live tests are deselected
python -m pytest tests\test-scripts\test_llm_live.py -m live -v   # opt-in, spends a few cents of key budget
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

## Commits

| Task | Commit |
|---|---|
| P1B-05 `feat(chat): add single prompt and ChatSession history` | `d1fe81a` |
| P1B-06 `feat(chat): add in-memory chat session store` | `f44ce9b` |
| P1B-07 `feat(chat): add POST /ai/chat route with verified user` | `2d5a808` |
| P1B-08 `test(chat): add opt-in live chat and embedding tests` | `234da55` |
| fix `fix(config): resolve TIKTOKEN_CACHE_DIR against the harness root` | `53a6a77` |
| refactor `refactor(chat): require owner_id on ChatSession, drop anonymous default` | `8856585` |
