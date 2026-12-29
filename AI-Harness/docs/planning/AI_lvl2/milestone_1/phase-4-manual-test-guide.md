# Phase 4 — Manual System Test

Milestone 1 · Plan: [phase-4-chroma-vector-store.md](phase-4-chroma-vector-store.md)

Five tests that confirm Phase 4 embedding, storage, and isolation behaviors work end to end. Each test says what to click, what you should see on screen, in **File Explorer**, and in the **backend/AI logs**. Edge cases and error codes are covered by the automated suite (`pytest`). Time: about 30 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Editor uploads a document and approves it for embedding (UC-1) | M1-R14, M1-R16 |
| 2 | Chroma folder and collections are created on disk | AI-20, AI-23.6 |
| 3 | Editor replaces the document and approves the new version (UC-2) | M1-R15, M1-R16 |
| 4 | Verify isolation: Alice's chunks are not visible to Bob | AI-23.6 |
| 5 | Query a collection via `/ai/collections` endpoints | AI-20 |

---

## Setup

**1. Start the servers.** The backend and AI service use temporary folders, so the repo's `Knowledge/` and `AI/data/chroma` folders are not touched until the first real request.

Terminal A (from `AI-Harness/`). Keep it visible: this is the **backend log**.

**Windows (PowerShell):**
```powershell
$env:KNOWLEDGE_ROOT = "$env:TEMP\p4-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p4-manual\harness.db"
$env:CHROMA_PATH    = "$env:TEMP\p4-manual\chroma"
$env:SEED_ADMIN_ID  = "user_001"
cd backend
..\.venv\Scripts\python run_backend.py
```

**macOS / Linux (Bash):**
```bash
export KNOWLEDGE_ROOT="/tmp/p4-manual/Knowledge"
export SQLITE_PATH="/tmp/p4-manual/harness.db"
export CHROMA_PATH="/tmp/p4-manual/chroma"
export SEED_ADMIN_ID="user_001"
cd backend
../.venv/bin/python run_backend.py
```

Terminal B (from `AI-Harness/`). Keep it visible: this is the **AI service log**.

**Windows (PowerShell):**
```powershell
$env:CHROMA_PATH    = "$env:TEMP\p4-manual\chroma"
$env:KNOWLEDGE_ROOT = "$env:TEMP\p4-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p4-manual\harness.db"
cd AI
..\.venv\Scripts\python run_ai.py
```

**macOS / Linux (Bash):**
```bash
export CHROMA_PATH="/tmp/p4-manual/chroma"
export KNOWLEDGE_ROOT="/tmp/p4-manual/Knowledge"
export SQLITE_PATH="/tmp/p4-manual/harness.db"
cd AI
../.venv/bin/python run_ai.py
```

Terminal C (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
cd frontend\lvl2
npm run dev
```

**macOS / Linux (Bash):**
```bash
cd frontend/lvl2
npm run dev
```

Open **http://localhost:5174**.

**2. Create the test accounts.** The backend seeds only the admin (`SEED_ADMIN_ID`), `curator`, `editor` and `viewer`. Create the other accounts once per database, after the backend is running. A new temporary folder means a new database, so create them again there.

| User ID | Role | Used in |
|---|---|---|
| `alice` | `editor` | Phase 4, 5, 6 |
| `bob` | `editor` | Phase 4, 5, 6 |
| `carol` | `knowledge_curator` | Phase 6 |

Use exactly these IDs. The AI service names a user's Chroma collection `user_<user id>`, so `alice` owns `user_alice`.

Option A, in the browser: sign in as `user_001`, open **Admin → Users** and add each account.

Option B, from a new terminal:

**Windows (PowerShell):**
```powershell
$admin = @{ "X-User-Id" = "user_001" }
$users = @(
  @{ user_id = "alice"; display_name = "Alice"; role = "editor" },
  @{ user_id = "bob";   display_name = "Bob";   role = "editor" },
  @{ user_id = "carol"; display_name = "Carol"; role = "knowledge_curator" }
)
foreach ($u in $users) {
  Invoke-RestMethod -Method Post http://localhost:8001/api/users -Headers $admin -ContentType "application/json" -Body ($u | ConvertTo-Json)
}
```

**macOS / Linux (Bash):**
```bash
for u in alice:Alice:editor bob:Bob:editor carol:Carol:knowledge_curator; do
  IFS=: read -r id name role <<< "$u"
  curl -s -X POST http://localhost:8001/api/users -H "X-User-Id: user_001" -H "Content-Type: application/json" \
    -d "{\"user_id\":\"$id\",\"display_name\":\"$name\",\"role\":\"$role\"}"
  echo
done
```

The backend log shows `event=user.created` for each account. A `409` response means the account already exists.

**3. Prepare test files.** Copy these files to your Desktop:
- `AI-Harness/AI/tests/test-assets/p4-vectorstore/alice/greenhouse-policy-v1.md` → rename to `greenhouse-policy-v1.md`
- `AI-Harness/AI/tests/test-assets/p4-vectorstore/alice/greenhouse-policy-v2.md` → rename to `greenhouse-policy-v2.md`
- `AI-Harness/AI/tests/test-assets/p4-vectorstore/bob/harbor-ferry-schedule.md` → rename to `harbor-ferry-schedule.md`

**4. Open File Explorer** to monitor the Chroma database:
- **Windows:** Paste `%TEMP%\p4-manual\chroma` into the address bar.
- **macOS/Linux:** Open `/tmp/p4-manual/chroma` in your file browser.
- It appears after test 1.

**Sign-in**

Sign in with the **User ID** only. The password is not checked, so leave it empty.

| User ID | Role | Created by |
|---|---|---|
| `user_001` | System Admin | seeded from `SEED_ADMIN_ID` |
| `alice` | Editor | step 2 |
| `bob` | Editor | step 2 |

---

## Test 1 — Editor uploads a document and approves it for embedding (UC-1)

1. Log in as **alice** → **Profile** → **Materials**. The table is empty.
2. Click the drop zone and pick `greenhouse-policy-v1.md` from your Desktop.
3. Click **View** on the new row to see the file contents.
4. Look for an **Approve for embedding** button (or similar) and click it.

**Expect**

- **Screen**: row `greenhouse-policy-v1.md` · `MD` · `v1` · status changes to `embedded` or similar. No error message.
- **Explorer**: The temp folder path appears with `chroma.sqlite3` file and a `0_...` subfolder (Chroma's internal structure).
  - **Windows:** `%TEMP%\p4-manual\chroma\`
  - **macOS/Linux:** `/tmp/p4-manual/chroma/`
- **Backend log**: `event=file.uploaded ...` followed by `event=embedding.requested ...` and eventually `event=file.embedding_approved ...` or status `embedded`.
- **AI service log**: 
  ```
  event=backend.file_fetched doc_id=... user=alice size=...
  event=embedding.started doc_id=... version=1
  event=embedding.chunked doc_id=... chunks=1 (default size produces 1 chunk)
  event=embedding.added collection=user_alice doc_id=... version=1 chunks=1
  event=collection.opened name=user_alice count=1
  ```

**Console output (success)**

```
# Backend: file uploaded
2026-12-27 10:15:23,456 | INFO  | backend.files | event=file.uploaded user=alice doc_id=abc123def456 filename=greenhouse-policy-v1.md version=1 size=521 path=Knowledge/User-Workspace/alice/uploads/greenhouse-policy-v1.md

# Backend: approve-embedding button clicked
INFO:     127.0.0.1:52103 - "POST /api/files/abc123def456/approve-embedding HTTP/1.1" 200 OK
2026-12-27 10:15:35,678 | INFO  | backend.ai_client | event=embedding.requested doc_id=abc123def456 user=alice
2026-12-27 10:15:36,123 | INFO  | backend.files | event=file.embedding_approved doc_id=abc123def456 user=alice status=embedded

# AI service: embedding pipeline
2026-12-27 10:15:35,890 | INFO  | ai.backend_client | event=backend.file_fetched doc_id=abc123def456 user=alice size=521
2026-12-27 10:15:35,912 | INFO  | ai.vectorstore | event=embedding.started doc_id=abc123def456 version=1
2026-12-27 10:15:35,924 | INFO  | ai.vectorstore | event=embedding.chunked doc_id=abc123def456 chunks=1
2026-12-27 10:15:36,001 | INFO  | ai.vectorstore | event=embedding.added collection=user_alice doc_id=abc123def456 version=1 chunks=1
2026-12-27 10:15:36,023 | INFO  | ai.vectorstore | event=collection.opened name=user_alice count=1
```

---

## Test 2 — Chroma folder and collections are created on disk

This test verifies that the embeddings are really persisted on disk and that the collection structure is correct.

1. Open File Explorer or terminal file browser:
   - **Windows:** `%TEMP%\p4-manual\chroma\`
   - **macOS/Linux:** `/tmp/p4-manual/chroma/`
2. Navigate into the `0_...` subfolder and look for files. There should be a `chroma.sqlite3` file and possibly other Chroma index files.
3. (Optional) Run a command-line inspection of the Chroma database (requires Python):

**Windows (PowerShell):**
```powershell
cd AI
$env:CHROMA_PATH = "$env:TEMP\p4-manual\chroma"
..\.venv\Scripts\python -c "
from ai_service.vectorstore.client import connect
client = connect()
collections = client.list_collections()
for c in collections:
    print(f'{c.name}: {c.count()} chunks')
    if c.name == 'user_alice':
        docs = c.get(include=['metadatas'])
        for id, meta in zip(docs['ids'], docs['metadatas']):
            print(f'  {id}: version={meta[\"version\"]}, owner={meta[\"owner_id\"]}')
"
```

**macOS / Linux (Bash):**
```bash
cd AI
export CHROMA_PATH="/tmp/p4-manual/chroma"
../.venv/bin/python -c "
from ai_service.vectorstore.client import connect
client = connect()
collections = client.list_collections()
for c in collections:
    print(f'{c.name}: {c.count()} chunks')
    if c.name == 'user_alice':
        docs = c.get(include=['metadatas'])
        for id, meta in zip(docs['ids'], docs['metadatas']):
            print(f'  {id}: version={meta[\"version\"]}, owner={meta[\"owner_id\"]}')
"
```

**Expect**

- **Explorer**: `chroma.sqlite3` file exists in the Chroma folder. The database is created automatically by `connect()` on first use.
- **Command output**:
  ```
  user_alice: 1 chunks
    abc123def456:v1:0: version=1, owner=alice
  core_kb: 0 chunks
  ```
- **Collections exist**: `user_alice` (1 chunk from greenhouse-policy-v1) and `core_kb` (empty, no documents uploaded to it yet).

---

## Test 3 — Editor replaces the document and approves the new version (UC-2)

This test verifies that version 2 replaces version 1, and old chunks are cleaned up.

1. Still as **alice** in Materials.
2. Click **Replace** on `greenhouse-policy-v1.md` and pick `greenhouse-policy-v2.md` from your Desktop.
3. Click **View** to verify it shows the new content (`05:15` watering time instead of `06:30`).
4. Click **Approve for embedding** again.

**Expect**

- **Screen**: row now shows `v2`; the preview shows new content (`05:15`, `Petra Vlasic` instead of `Orin Castellano`). Status changes to `embedded`.
- **Backend log**: `event=file.replaced ... version=2 ...` followed by `event=embedding.requested ...` and `event=file.embedding_approved ...`.
- **AI service log**:
  ```
  event=embedding.started doc_id=... version=2
  event=embedding.deleted collection=user_alice doc_id=... removed=1 (old version 1)
  event=embedding.added collection=user_alice doc_id=... version=2 chunks=1 (new version)
  event=collection.opened name=user_alice count=1
  ```

**Console output (success)**

```
# Backend: file replaced
2026-12-27 10:16:40,567 | INFO  | backend.files | event=file.replaced user=alice doc_id=abc123def456 filename=greenhouse-policy-v2.md version=2 archived=Knowledge/User-Workspace/alice/archive/v1/greenhouse-policy-v1.md

# Backend: approve-embedding for v2
INFO:     127.0.0.1:52103 - "POST /api/files/abc123def456/approve-embedding HTTP/1.1" 200 OK
2026-12-27 10:16:52,891 | INFO  | backend.ai_client | event=embedding.requested doc_id=abc123def456 user=alice
2026-12-27 10:16:53,345 | INFO  | backend.files | event=file.embedding_approved doc_id=abc123def456 user=alice status=embedded

# AI service: embedding pipeline for v2
2026-12-27 10:16:52,912 | INFO  | ai.vectorstore | event=embedding.started doc_id=abc123def456 version=2
2026-12-27 10:16:52,934 | INFO  | ai.vectorstore | event=embedding.deleted collection=user_alice doc_id=abc123def456 removed=1
2026-12-27 10:16:52,956 | INFO  | ai.vectorstore | event=embedding.added collection=user_alice doc_id=abc123def456 version=2 chunks=1
2026-12-27 10:16:52,978 | INFO  | ai.vectorstore | event=collection.opened name=user_alice count=1
```

**Verification**: Run the inspection command again:

```
user_alice: 1 chunks
  abc123def456:v2:0: version=2, owner=alice  ← version changed to 2
core_kb: 0 chunks
```

Notice `v2:0`, not `v1:0`. Version 1 chunks are gone (deleted by the replace operation).

---

## Test 4 — Verify isolation: Alice's chunks are not visible to Bob

This test verifies that the Knowledge Isolation Principle (AI-23.6) is enforced: Bob cannot see Alice's chunks.

1. Log out. Log in as **bob** → **Profile** → **Materials**.
2. Upload `harbor-ferry-schedule.md`.
3. Click **Approve for embedding**.

**Expect**

- **Screen**: `harbor-ferry-schedule.md` appears and status becomes `embedded`.
- **AI service log**:
  ```
  event=backend.file_fetched doc_id=... user=bob
  event=embedding.started doc_id=... version=1
  event=embedding.added collection=user_bob doc_id=... version=1 chunks=1
  ```
- **Collections**: Two separate collections now exist:
  ```
  user_alice: 1 chunks (greenhouse-policy-v2)
  user_bob:   1 chunks (harbor-ferry-schedule)
  core_kb:    0 chunks
  ```

**Verification**: Run the inspection command and verify isolation:

**Windows (PowerShell):**
```powershell
..\.venv\Scripts\python -c "
from ai_service.vectorstore.store import readable_stores
from ai_service.vectorstore.client import connect
from ai_service.llm.fakes import FakeEmbeddingFunction

client = connect()
ef = FakeEmbeddingFunction()

# Alice's perspective
print('Alice reads:')
for store in readable_stores(client, 'alice', ef):
    docs = store.collection.get(include=['metadatas'])
    for id, meta in zip(docs['ids'], docs['metadatas']):
        print(f'  {id}: {meta[\"doc_id\"]}')

# Bob's perspective
print('Bob reads:')
for store in readable_stores(client, 'bob', ef):
    docs = store.collection.get(include=['metadatas'])
    for id, meta in zip(docs['ids'], docs['metadatas']):
        print(f'  {id}: {meta[\"doc_id\"]}')
"
```

**macOS / Linux (Bash):**
```bash
../.venv/bin/python -c "
from ai_service.vectorstore.store import readable_stores
from ai_service.vectorstore.client import connect
from ai_service.llm.fakes import FakeEmbeddingFunction

client = connect()
ef = FakeEmbeddingFunction()

# Alice's perspective
print('Alice reads:')
for store in readable_stores(client, 'alice', ef):
    docs = store.collection.get(include=['metadatas'])
    for id, meta in zip(docs['ids'], docs['metadatas']):
        print(f'  {id}: {meta[\"doc_id\"]}')

# Bob's perspective
print('Bob reads:')
for store in readable_stores(client, 'bob', ef):
    docs = store.collection.get(include=['metadatas'])
    for id, meta in zip(docs['ids'], docs['metadatas']):
        print(f'  {id}: {meta[\"doc_id\"]}')
"
```

**Expected output**:

```
Alice reads:
  abc123def456:v2:0: abc123def456
Bob reads:
  xyz789abc123:v1:0: xyz789abc123
```

Alice and Bob have completely separate collections. No cross-user data leakage.

---

## Test 5 — Query a collection via `/ai/collections` endpoints

This test verifies the HTTP API for querying stored collections.

1. Open a new terminal and use `curl` to query the collections:

```bash
# List all collections
curl -s http://localhost:8002/ai/collections -H "X-User-Id: alice" | python -m json.tool

# Get items in Alice's collection
curl -s "http://localhost:8002/ai/collections/user_alice/items" -H "X-User-Id: alice" | python -m json.tool
```

**Expect**

- **Collections list** (Alice's view):
  ```json
  {
    "collections": [
      {"name": "user_alice", "count": 1},
      {"name": "core_kb", "count": 0}
    ]
  }
  ```

- **Collection items** (Alice's collection):
  ```json
  {
    "name": "user_alice",
    "count": 1,
    "items": [
      {
        "id": "abc123def456:v2:0",
        "document": "Owner: alice. ...",
        "metadata": {
          "doc_id": "abc123def456",
          "version": 2,
          "source": "greenhouse-policy-v2.md",
          "owner_type": "user",
          "owner_id": "alice"
        }
      }
    ]
  }
  ```

- **AI service log**: `event=collection.listed` for each API call.

---

## Clean-up

1. Stop Terminal A, B, and C with `Ctrl+C`.
2. Delete the folder `%TEMP%\p4-manual` and test files from your Desktop.
3. Log out in the browser.

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | Upload and approve for embedding (UC-1) | | |
| 2 | Chroma folder and collections created | | |
| 3 | Replace document and approve v2 (UC-2) | | |
| 4 | Verify cross-user isolation | | |
| 5 | Query collections via HTTP API | | |

---

## Common Issues

**Issue: `AI/data/chroma` folder not created**
- Check that `CHROMA_PATH` is set in Terminal B (AI service).
- Verify the approve-embedding button triggers the embedding pipeline (check AI log).

**Issue: "Cannot connect to AI service" error in backend**
- Ensure Terminal B (AI service) is running and listening on `http://localhost:8002`.
- Check that `AI_SERVICE_URL` in backend config points to the correct address.

**Issue: Embedding takes a long time**
- If not using fake embeddings, the real OpenAI API calls may take 1-2 seconds per document.
- Check `EMBEDDING_API_KEY` and `LLM_BASE_URL` in `AI-Harness/.env`.

**Issue: "403 Unauthorized" on approve-embedding**
- Ensure you are logged in and the `X-User-Id` header is sent correctly.
- Verify the user is the owner of the file (you cannot approve another user's document).
