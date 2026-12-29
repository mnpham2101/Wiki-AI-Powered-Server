# Phase 6 — Manual End-to-End Use-Case Tests

Milestone 1 · Plan: [phase-6-integration-use-cases.md](phase-6-integration-use-cases.md)

Seven tests that confirm the two Milestone 1 use cases work end to end: UC-1 (upload, embed, ask, answer) and UC-2 (replace, re-embed, ask, different answer). Tests also cover core-KB embedding on curator accept, cross-user isolation, and optional live tests with the real LLM. Each test says what to click, what you should see on screen and in the **backend/AI logs**. Time: about 45 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | UC-1: Upload document, approve for embedding, ask a question, get answer with facts from v1 | M1-R18 |
| 2 | UC-2: Replace document with v2, approve, ask same question, get facts from v2 (not v1) | M1-R19 |
| 3 | Verify v1 archived: `archive/v1/` holds the old file; Chroma holds only v2 chunks | M1-R19 |
| 4 | Core-KB embedding: Curator accepts a document, it embeds into `core_kb`, all users can ask about it | M1-R03, M1-R18 |
| 5 | Cross-user isolation: Alice's ask only references her docs + core_kb; Bob's answer doesn't leak | AI-23.6 |
| 6 | Answer with sources: response includes source tags and document metadata | M1-R18 |
| 7 | (Optional) Live test with real LLM | M1-R18, M1-R19 |

---

## Setup

**1. Start all servers.**

Terminal A (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
$env:KNOWLEDGE_ROOT = "$env:TEMP\p6-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p6-manual\harness.db"
$env:CHROMA_PATH    = "$env:TEMP\p6-manual\chroma"
$env:SEED_ADMIN_ID  = "user_001"
cd backend
..\.venv\Scripts\python run_backend.py
```

**macOS / Linux (Bash):**
```bash
export KNOWLEDGE_ROOT="/tmp/p6-manual/Knowledge"
export SQLITE_PATH="/tmp/p6-manual/harness.db"
export CHROMA_PATH="/tmp/p6-manual/chroma"
export SEED_ADMIN_ID="user_001"
cd backend
../.venv/bin/python run_backend.py
```

Terminal B (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
$env:CHROMA_PATH    = "$env:TEMP\p6-manual\chroma"
$env:KNOWLEDGE_ROOT = "$env:TEMP\p6-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p6-manual\harness.db"
cd AI
..\.venv\Scripts\python run_ai.py
```

**macOS / Linux (Bash):**
```bash
export CHROMA_PATH="/tmp/p6-manual/chroma"
export KNOWLEDGE_ROOT="/tmp/p6-manual/Knowledge"
export SQLITE_PATH="/tmp/p6-manual/harness.db"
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

**2. Prepare test users and files.**

You need three users:
- **alice** (editor): uploads documents
- **bob** (editor): his own separate documents
- **carol** (curator): reviews and accepts documents for core_kb

Create all three accounts as described in [Phase 4, Setup step 2](phase-4-manual-test-guide.md#setup). Sign in with the User ID; the password is not checked.

Prepare test documents on your Desktop (copy from test-assets):
- `falcon-maintenance-policy-v1.md` (Phase 6 test data)
- `falcon-maintenance-policy-v2.md` (Phase 6 test data, different facts)
- `brightwater-core-glossary.md` (Phase 6 core_kb test data)

Questions to ask:
- **Q1:** "How often must a Falcon X2 drone receive routine inspection?" (expected v1: "every 30 days", v2: "every 45 days")
- **Q2:** "What torque must be applied to the rotor bolts?" (expected v1: "42 Nm", v2: "57 Nm")
- **C1:** "What is a Quiet Hold?" (core_kb, should be "11-minute cool-down")

**3. Open File Explorer** to monitor folders:
- **Windows:**
  - `%TEMP%\p6-manual\Knowledge\User-Workspace\alice\archive\` (to see v1 archived)
  - `%TEMP%\p6-manual\Knowledge\Core-KB\` (to see accepted documents)
- **macOS/Linux:**
  - `/tmp/p6-manual/Knowledge/User-Workspace/alice/archive/` (to see v1 archived)
  - `/tmp/p6-manual/Knowledge/Core-KB/` (to see accepted documents)

---

## Test 1 — UC-1: Upload, embed, ask, get answer with facts from v1

This test demonstrates the first use case: a user uploads a document, approves it for embedding, asks a question, and gets an answer with the document's facts cited.

**Step 1: Upload and embed**

1. Log in as **alice** → **Profile** → **Materials**.
2. Upload `falcon-maintenance-policy-v1.md`.
3. Click **View** to preview the content (shows v1 facts).
4. Click **Approve for embedding** (or the equivalent button).

**Expect**
- **Screen**: status changes to `embedded`. No error message.
- **Backend log**: `event=file.embedding_approved doc_id=... user=alice`
- **AI log**: `event=embedding.added collection=user_alice ... chunks=1`

**Step 2: Ask a question**

5. Open the **Ask** panel (look for a chat/question icon or "Ask" tab in the UI).
6. Type **Q1:** "How often must a Falcon X2 drone receive routine inspection?"
7. Press Send.

**Expect**
- **Screen**: Answer appears with inline citations like `[D1]` or `[D2]`. The answer should contain the **v1 fact: "every 30 days"**.
- **Answer format**: "Every Falcon X2 drone must receive a routine inspection every 30 days [D1]. ..." followed by **Sources:** listing the tags and document info.
- **Backend log**: 
  ```
  event=ask.started user=alice
  (AI service call to /ai/rag/query)
  event=ask.answered user=alice answer_chars=...
  ```
- **AI log**:
  ```
  event=retrieve.done strategy=dense user=alice k=4 results=1
  event=rag.context user=alice labels=D1=... chunks=1
  event=rag.answer user=alice sources=1 answer_chars=...
  ```

**Console output (success)**

```
# Backend ask
2026-12-28 14:30:12,345 | INFO  | backend.ai_client | event=ask.started user=alice
INFO:     127.0.0.1:52103 - "POST /api/ask HTTP/1.1" 200 OK
2026-12-28 14:30:13,678 | INFO  | backend.ai_client | event=ask.answered user=alice answer_chars=142

# AI retrieval and RAG
2026-12-28 14:30:12,789 | INFO  | ai.retrieval | event=retrieve.done strategy=dense user=alice k=4 results=1
2026-12-28 14:30:12,912 | INFO  | ai.rag | event=rag.context user=alice labels=D1=falcon-maintenance-policy-v1:v1:0
2026-12-28 14:30:13,456 | INFO  | ai.rag | event=rag.answer user=alice sources=1 answer_chars=142 preview="Every Falcon X2 drone must receive a routine inspection every 30 days..."
```

---

## Test 2 — UC-2: Replace, re-embed, ask same question, get facts from v2

This test demonstrates the second use case: replacing a document updates the answer automatically after re-embedding.

**Step 1: Replace the document**

1. Still as **alice** in Materials. Click **Replace** on `falcon-maintenance-policy-v1.md`.
2. Pick `falcon-maintenance-policy-v2.md` from Desktop. Click **View** to preview (shows v2 facts).
3. Notice the status is still `embedded` from v1 (we haven't approved v2 yet).

**Expect**
- **Screen**: row now shows **v2**, preview shows new facts (e.g., "every 45 days" not "every 30 days").
- **File browser**: old file `v1/falcon-maintenance-policy-v1.md` appears in the archive subfolder of alice's workspace.
- **Backend log**: `event=file.replaced user=alice version=2 archived=...`

**Step 2: Ask the same question (before approving v2)**

4. Open the **Ask** panel and ask **Q1** again.

**Expect**
- **Screen**: Answer still contains **v1 fact: "every 30 days"**. Status hasn't changed to embedded yet, so Chroma still holds v1 chunks.
- **Answer**: Same as Test 1 step 2.
- **Backend log**: `event=ask.started`, but no `event=file.embedding_approved` yet.

**Step 3: Approve v2 for embedding**

5. Click **Approve for embedding** on the v2 file.

**Expect**
- **Screen**: status changes to `embedded` again.
- **Backend log**: `event=file.embedding_approved doc_id=... user=alice`
- **AI log**: 
  ```
  event=embedding.deleted collection=user_alice doc_id=... removed=1
  event=embedding.added collection=user_alice doc_id=... version=2 chunks=1
  ```

**Step 4: Ask the same question (after approving v2)**

6. Ask **Q1** again in the Ask panel.

**Expect**
- **Screen**: Answer now contains **v2 fact: "every 45 days"** (not "every 30 days").
- **Sources**: Still shows `[D1]`, but the content is from v2.
- **AI log**: `event=retrieve.done ... results=1` (now retrieving v2 chunks).

**Verification**: The answer changed from v1 to v2 without uploading a new file—just by replacing and approving for embedding. This proves UC-2 works.

---

## Test 3 — Verify v1 archived and Chroma holds only v2 chunks

This test confirms that old files are archived and old Chroma chunks are deleted.

**Step 1: Check the archive folder**

1. Open File Explorer or terminal file browser:
   - **Windows:** `%TEMP%\p6-manual\Knowledge\User-Workspace\alice\archive\v1\`
   - **macOS/Linux:** `/tmp/p6-manual/Knowledge/User-Workspace/alice/archive/v1/`

**Expect**
- **File exists**: `falcon-maintenance-policy-v1.md` is in the `v1/` subfolder.
- **Original filename preserved**: not renamed.

**Step 2: Inspect Chroma directly**

2. Open a terminal in the AI-Harness folder and run:

**Windows (PowerShell):**
```powershell
cd AI
$env:CHROMA_PATH = "$env:TEMP\p6-manual\chroma"
..\.venv\Scripts\python -c "
from ai_service.vectorstore.client import connect
client = connect()
col = client.get_collection('user_alice')
docs = col.get(include=['metadatas'])
for id, meta in zip(docs['ids'], docs['metadatas']):
    print(f'{id}: version={meta[\"version\"]}')
"
```

**macOS/Linux (Bash):**
```bash
cd AI
export CHROMA_PATH="/tmp/p6-manual/chroma"
../.venv/bin/python -c "
from ai_service.vectorstore.client import connect
client = connect()
col = client.get_collection('user_alice')
docs = col.get(include=['metadatas'])
for id, meta in zip(docs['ids'], docs['metadatas']):
    print(f'{id}: version={meta[\"version\"]}')
"
```

**Expect**
- **Output**: Only one chunk with `version=2`. No `version=1` chunks remain.
  ```
  <doc_id>:v2:0: version=2
  ```

---

## Test 4 — Core-KB embedding: Curator accepts, it embeds, all users can ask

This test demonstrates that when a curator accepts a document, it's embedded into `core_kb` and becomes searchable by all users.

**Step 1: Alice sends a document for review**

1. Still as **alice**. Upload `brightwater-core-glossary.md` to Materials.
2. Click **Request review** and enter Core-KB version `1.0`.

**Expect**
- **Screen**: Green message "… sent to knowledge curators as brightwater-core-glossary_v1.0.md".
- **Backend log**: `event=curation.requested user=alice ... core_version=1.0`

**Step 2: Curator (carol) accepts the document**

3. Log out. Log in as **carol** (curator) → **Notifications** (or curation panel).
4. Find the pending review from alice. Click **View**, then **Accept**.

**Expect**
- **Screen**: Green message "… accepted → Knowledge/Core-KB/brightwater-core-glossary_v1.0.md".
- **Backend log**: `event=curation.accepted reviewer=carol doc_id=... core_version=1.0`
- **AI log**: 
  ```
  event=embedding.requested doc_id=... user=alice owner_type=core
  event=embedding.added collection=core_kb doc_id=... version=1 chunks=1
  ```
- **Explorer**: `%TEMP%\p6-manual\Knowledge\Core-KB\brightwater-core-glossary_v1.0.md` exists.

**Step 3: Alice asks about the core document**

5. Log out. Log in as **alice** → **Ask** panel.
6. Ask **C1:** "What is a Quiet Hold?" (from the glossary).

**Expect**
- **Screen**: Answer contains the glossary definition: "11-minute cool-down" tagged as **[K1]** (core knowledge).
- **Sources**: Shows `[K1] brightwater-core-glossary_v1.0.md` with `owner_type: core`.
- **AI log**: `event=retrieve.done ... results=1` (retrieved from `core_kb`).

**Step 4: Bob also sees the core document**

7. Log out. Log in as **bob** → **Ask** panel.
8. Ask **C1** again: "What is a Quiet Hold?"

**Expect**
- **Screen**: Same answer as Alice: "11-minute cool-down" [K1].
- **This proves:** Core-KB is shared across all users. Both alice and bob can ask about it.

---

## Test 5 — Cross-user isolation: Alice and Bob are isolated

This test confirms that Alice's ask never returns Bob's private documents, and vice versa.

**Setup**

1. Still as **bob** (from Test 4 step 7). Upload a private document to Materials (pick any file or create a simple one with private info).
2. Approve for embedding.
3. Ask a question about your document and confirm you get an answer [D1].

**Step 1: Alice doesn't see Bob's answer**

4. Log out. Log in as **alice**.
5. Try to ask a question using keywords from Bob's document (e.g., "Bob's favorite color" or specific terms only in Bob's file).

**Expect**
- **Screen**: Answer says "I don't know" or returns empty results, NOT Bob's private chunks.
- **Answer**: Does **not** contain `[D*]` tags from Bob's doc. May contain only core_kb chunks if relevant.
- **This proves:** Alice's retrieval only searches `user_alice` and `core_kb`, never `user_bob`.

**Step 2: Verify via log inspection**

6. Check the **AI log** for the ask:
   ```
   event=retrieve.done strategy=dense user=alice k=4 results=...
   ```

**Expect**
- **User ID** in the log is `alice`, not `bob`.
- **Retrieved chunks**: only from `user_alice` and `core_kb`, never from `user_bob`.

---

## Test 6 — Answer with sources: response includes citations and metadata

This test confirms that answers are properly formatted with inline tags and a sources list.

**Step 1: Ask a question (from previous tests)**

1. Log in as **alice** → **Ask** panel.
2. Ask **Q2:** "What torque must be applied to the rotor bolts?" (should return v2 answer).

**Expect**

- **Screen answer**:
  ```
  The Falcon X2 rotor bolts must be torqued to 57 Nm [D1]. 
  
  Sources:
  - [D1] Document: falcon-maintenance-policy.md, version 2, section: Rotor assembly
  ```

- **HTTP response** (via browser DevTools Network tab, POST /api/ask):
  ```json
  {
    "answer": "The Falcon X2 rotor bolts must be torqued to 57 Nm [D1].\nSources:\n- [D1] Document: ...",
    "sources": [
      {
        "label": "D1",
        "doc_id": "...",
        "version": 2,
        "source": "falcon-maintenance-policy.md",
        "chunk_index": 0
      }
    ]
  }
  ```

**Verify the structure:**
- ✅ Answer text has inline tags: `[D1]`, `[D2]`, etc.
- ✅ Each source has: `label`, `doc_id`, `version`, `source`, `chunk_index`.
- ✅ Core-KB chunks are tagged `[K1]`, `[K2]`, etc.

---

## Test 7 — (Optional) Live test with real LLM

This test uses real OpenAI embeddings and chat models. Requires `LLM_BASE_URL`, `LLM_API_KEY`, and `EMBEDDING_API_KEY` set in `AI-Harness/.env`.

**Step 1: Run the demo script**

From the `AI-Harness/` directory:

**Windows (PowerShell):**
```powershell
cd integration_tests
..\.venv\Scripts\python demo_use_cases.py
```

**macOS/Linux (Bash):**
```bash
cd integration_tests
../.venv/bin/python demo_use_cases.py
```

**Expect**
- **Console output**: Prints UC-1, UC-2, and core-KB scenarios with real LLM responses.
- **Last line**: `RESULT: PASS` (all scenarios passed).
- **Demo output**: Shows answers with real semantic understanding (not just keyword matching).

**Example output**
```
========== UC-1: Upload v1, Ask Q1 ==========
Document: falcon-maintenance-policy-v1.md (v1)
Question: How often must a Falcon X2 drone receive routine inspection?
Answer: Every Falcon X2 drone must receive a routine inspection every 30 days [D1]. This is a critical maintenance requirement to ensure optimal performance and safety.
Sources: [D1] falcon-maintenance-policy-v1.md v1

========== UC-2: Replace v2, Ask Q1 ==========
Document: falcon-maintenance-policy-v2.md (v2)
Question: How often must a Falcon X2 drone receive routine inspection?
Answer: Every Falcon X2 drone must receive a routine inspection every 45 days [D1]. The updated schedule balances maintenance costs with operational safety requirements.
Sources: [D1] falcon-maintenance-policy-v2.md v2

========== CORE-KB: Ask about glossary ==========
Question: What is a Quiet Hold?
Answer: A Quiet Hold is an 11-minute cool-down procedure [K1] performed after high-intensity operations to stabilize internal systems.
Sources: [K1] brightwater-core-glossary_v1.0.md

RESULT: PASS
```

---

## Clean-up

1. Stop Terminal A, B, and C with `Ctrl+C`.
2. Delete the temp folder and test documents from Desktop:
   - **Windows:** `%TEMP%\p6-manual`
   - **macOS/Linux:** `/tmp/p6-manual`
3. Log out in the browser.

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | UC-1: Upload, embed, ask, answer (v1) | | |
| 2 | UC-2: Replace, re-embed, ask, answer (v2) | | |
| 3 | Verify v1 archived, Chroma holds v2 | | |
| 4 | Core-KB embedding on curator accept | | |
| 5 | Cross-user isolation (Alice ≠ Bob) | | |
| 6 | Answer with sources and citations | | |
| 7 | (Optional) Live test with real LLM | | |

---

## Common Issues

**Issue: Answer says "I don't know" when you expect facts**
- Ensure the document was **approved for embedding**, not just uploaded. Check the status in Materials (should be `embedded`).
- Wait a few seconds after approval: embedding takes 1–2 seconds.
- Check the AI log for `event=embedding.added`: if missing, the approval didn't work.

**Issue: Old facts (v1) still appear after replacing to v2**
- Ensure v2 was **approved for embedding** after the replace. The status should show `embedded` again.
- Check the AI log: look for `event=embedding.deleted` (v1 removal) followed by `event=embedding.added` (v2 addition).
- If you see only "added", the "deleted" may have failed. This is a bug; check the logs carefully.

**Issue: Bob's chunks appear in Alice's answer**
- This is a **data isolation bug**. Check the retrieval logs: the user_id should match the question asker.
- Run Test 5 to confirm the isolation bug. File an issue.

**Issue: Sources list is empty or incorrect**
- Check the HTTP response in browser DevTools (Network tab, POST /api/ask).
- If `sources: []` but the answer has text, the RAG chain ran but sources formatting failed.
- Check the AI log for `event=rag.answer`: it should list the number of sources.

**Issue: Core-KB chunk isn't embedded after curator accepts**
- Check the backend log for `event=curation.core_embed_failed` (a known Phase 6 limitation; see phase-6-integration-use-cases.md §7.1).
- Workaround: call the AI route `POST /ai/documents/embed` directly with `owner_type=core`.

**Issue: Frontend "Ask" panel doesn't appear**
- Check that the backend can reach the AI service: look for `event=ask.started` in the backend log when you submit a question.
- Ensure `AI_SERVICE_URL` in backend config points to the AI service (default: `http://localhost:8002`).

**Issue: "Approve for embedding" button doesn't appear**
- This is part of P6-15 (frontend task). Check that the Materials tab was updated with the button.
- If missing, file an issue or manually call `POST /api/files/{doc_id}/approve-embedding` via curl.

---

## Notes

- **Offline vs. Live**: Tests 1–6 work with fake embeddings (offline). They prove the plumbing works, but not semantic understanding. Test 7 (live) uses real embeddings to verify semantic retrieval.
- **Source citations**: All answers must cite their sources with inline tags (`[D1]`, `[K1]`, etc.) and include a structured `sources[]` list in the JSON response.
- **UC-2 proof**: The answer text changes from v1 facts to v2 facts **without uploading a new document**, just by replacing and re-approving. This proves the vector store update works correctly (D8).
- **Core-KB sharing**: Every user sees the same core_kb chunks. No special request is needed; they're automatically included in every retrieval.
