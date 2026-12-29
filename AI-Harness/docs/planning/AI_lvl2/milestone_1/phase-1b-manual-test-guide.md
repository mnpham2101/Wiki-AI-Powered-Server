# Phase 1B — Manual Smoke Tests

Milestone 1 · Plan: [phase-1b-ai-connection-chat.md](phase-1b-ai-connection-chat.md)

Two tests that confirm the Phase 1B behaviors work end to end against the **real LLM gateway**: a single prompt, then a continuous chat as a different user with a different role. There is no chat screen in the web UI yet, so the tests send requests to the backend (`POST /api/chat`) from PowerShell, the same way the frontend will. Edge cases and error codes are covered by the automated suite (`pytest`). Time: about 5 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Admin sends a single prompt | M1-R05, M1-R06 |
| 2 | Editor chats over several turns; sessions stay private; unknown users are rejected | M1-R06 |

**Not tested by hand:** budget exhaustion (a 403 on a key that worked before). The $5 gateway budget cannot be spent on purpose, and there is no way to mock it from outside, so it is covered only by the offline tests (`test_llm_errors.py`, `test_routes_chat.py`).

---

## Setup

**1. Check the keys.** `AI-Harness/.env` must have `LLM_API_KEY`, `EMBEDDING_API_KEY` and `LLM_BASE_URL` filled in. Quick check (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
cd AI; ..\.venv\Scripts\python -m ai_service.llm.client
```

**macOS / Linux (Bash):**
```bash
cd AI && ../.venv/bin/python -m ai_service.llm.client
```

Expect `chat: ok=True …` and `embedding: ok=True …`. If not, fix `.env` before going on.

**2. Start the servers.** The backend uses a throw-away folder, so the repo's data is not touched.

**Terminal A** (from `AI-Harness/`). Keep it visible: this is the **backend log**.

Windows (PowerShell):
```powershell
$env:KNOWLEDGE_ROOT = "$env:TEMP\p1b-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p1b-manual\harness.db"
$env:SEED_ADMIN_ID  = "user_001"
cd backend; ..\.venv\Scripts\python run_backend.py
```

macOS / Linux (Bash):
```bash
export KNOWLEDGE_ROOT="/tmp/p1b-manual/Knowledge"
export SQLITE_PATH="/tmp/p1b-manual/harness.db"
export SEED_ADMIN_ID="user_001"
cd backend && ../.venv/bin/python run_backend.py
```

**Terminal B** (from `AI-Harness/`). Keep it visible: this is the **AI log**.

Windows (PowerShell):
```powershell
cd AI; ..\.venv\Scripts\python run_ai.py
```

macOS / Linux (Bash):
```bash
cd AI && ../.venv/bin/python run_ai.py
```

**3. Prepare the helper.** Terminal C (from `AI-Harness/`):

```powershell
function Chat($User, $Message, $SessionId = $null) {
  $body = @{ message = $Message }
  if ($SessionId) { $body.session_id = $SessionId }
  try {
    Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/chat `
      -Headers @{ "X-User-Id" = $User } -ContentType "application/json" -Body ($body | ConvertTo-Json)
  } catch {
    "HTTP $([int]$_.Exception.Response.StatusCode): $($_.ErrorDetails.Message)"
  }
}
```

**Users and roles**

| User id | Role | Created |
|---|---|---|
| `user_001` | System Admin | seeded by `SEED_ADMIN_ID` |
| `user_002` | Editor | in test 2 |

---

## Test 1 — Admin sends a single prompt

1. In terminal C, send one prompt as the admin:

```powershell
$a = Chat "user_001" "In one sentence, what does a wiki do?"
$a
```

**Expect**
- Terminal C: an object with `session_id` (12 hex characters) and a non-empty `reply`. There is **no** `turns` field (the backend returns only `session_id` and `reply`).
- AI log: a new session owned by `user_001`, then one turn with 3 messages (system + user + assistant).
- Backend log: the request was proxied for `user_001`.

**AI log (success)**
```
… | INFO  | ai.chat | event=chat.session_created session=<id> owner=user_001
… | INFO  | ai.chat | event=chat.turn session=<id> turn=1 messages=3
```

**Backend log (success)**
```
… | INFO  | backend.ai_client | event=ai.chat.proxied user=user_001 session=<id> turns=1
INFO:     127.0.0.1:… - "POST /api/chat HTTP/1.1" 200 OK
```

## Test 2 — Editor chats over several turns; sessions stay private; unknown users are rejected

1. Switch role: create an editor as the admin, then talk as that editor from now on.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/users -Headers @{ "X-User-Id" = "user_001" } `
  -ContentType "application/json" -Body (@{ user_id = "user_002"; display_name = "Editor User"; role = "editor" } | ConvertTo-Json)
```

2. Start a conversation as **user_002**, then continue it in the same session:

```powershell
$b1 = Chat "user_002" "Remember this fictional fact: the codename of the Zephyr-9 harbour drone project is VELVET-ANCHOR-417. Reply only with 'Noted.'"
$b1
$b2 = Chat "user_002" "What is the codename of the Zephyr-9 harbour drone project?" $b1.session_id
$b2
$b3 = Chat "user_002" "Spell that codename backwards." $b1.session_id
$b3
```

3. Check privacy and identity:

```powershell
Chat "user_001" "What is the codename?" $b1.session_id                  # admin tries to join the editor's session
Chat "user_001" "What is the codename of the Zephyr-9 harbour drone project?"   # admin, brand-new session
Chat "ghost"    "hello"                                                 # a user that does not exist
```

**Expect**
- Step 2: `$b1.reply` is `Noted.` (or very close). `$b2.reply` contains **VELVET-ANCHOR-417**. `$b3.reply` is the codename reversed (`714-RONCHA-TEVLEV`). All three share the same `session_id`.
- Step 3, first line: `HTTP 404: … session not found`. A user cannot continue another user's session.
- Step 3, second line: a reply that does **not** know the codename (the admin's new session has no history).
- Step 3, third line: `HTTP 401: … unknown user`. The AI service is never reached for `ghost` (no `ai.chat` lines for it).
- The history grows each turn: 3, 5, then 7 messages.

**AI log (success)**
```
… | INFO  | ai.chat | event=chat.session_created session=<id2> owner=user_002
… | INFO  | ai.chat | event=chat.turn session=<id2> turn=1 messages=3
… | INFO  | ai.chat | event=chat.turn session=<id2> turn=2 messages=5
… | INFO  | ai.chat | event=chat.turn session=<id2> turn=3 messages=7
… | WARNING | ai.chat | event=chat.session_not_found session=<id2> owner=user_001
… | WARNING | ai.chat | event=chat.failed session=<id2> owner=user_001 status=404 detail=session not found
… | INFO  | ai.chat | event=chat.session_created session=<id3> owner=user_001
… | INFO  | ai.chat | event=chat.turn session=<id3> turn=1 messages=3
```

**Backend log (success)**
```
… | INFO  | backend.users | event=user.created actor=user_001 user=user_002 role=editor workspace=…
… | INFO  | backend.ai_client | event=ai.chat.proxied user=user_002 session=<id2> turns=1
… | INFO  | backend.ai_client | event=ai.chat.proxied user=user_002 session=<id2> turns=2
… | INFO  | backend.ai_client | event=ai.chat.proxied user=user_002 session=<id2> turns=3
… | WARNING | backend.ai_client | event=ai.chat.failed user=user_001 status=404 detail=session not found
… | WARNING | backend.auth | event=auth.unknown_user user=ghost
INFO:     127.0.0.1:… - "POST /api/chat HTTP/1.1" 401 Unauthorized
```

---

## Cleanup

Stop terminals A and B (Ctrl+C). The throw-away data is in a temporary folder; delete it when you are done.

**Windows (PowerShell):**
```powershell
Remove-Item -Recurse -Force "$env:TEMP\p1b-manual"
```

**macOS / Linux (Bash):**
```bash
rm -rf /tmp/p1b-manual
```
