# Phase 5 — Manual Retrieval Tests

Milestone 1 · Plan: [phase-5-retrieval-dense-sparse.md](phase-5-retrieval-dense-sparse.md)

Six tests that confirm Phase 5 retrieval (dense and sparse strategies) work end to end, with proper isolation and scoring. Each test uses `curl` or a simple Python script to call `POST /ai/retrieve`. Edge cases are covered by the automated suite (`pytest`). Time: about 20 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Set up: upload documents and approve for embedding | M1-R14 (Phase 4) |
| 2 | Dense retrieval: search by meaning finds the right chunk | M1-R17 |
| 3 | Sparse retrieval: BM25 search by exact words/codes | M1-R17 |
| 4 | Verify isolation: Alice's search doesn't return Bob's chunks | AI-23.6 |
| 5 | Filter by owner: search only user's own collection | M1-R17 |
| 6 | Merge and score: core_kb results mixed with user results | M1-R17 |

---

## Setup

**1. Start the servers** (from your Phase 4 manual tests, if you ran them).

Terminal A (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
$env:KNOWLEDGE_ROOT = "$env:TEMP\p5-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p5-manual\harness.db"
$env:CHROMA_PATH    = "$env:TEMP\p5-manual\chroma"
$env:SEED_ADMIN_ID  = "user_001"
cd backend
..\.venv\Scripts\python run_backend.py
```

**macOS / Linux (Bash):**
```bash
export KNOWLEDGE_ROOT="/tmp/p5-manual/Knowledge"
export SQLITE_PATH="/tmp/p5-manual/harness.db"
export CHROMA_PATH="/tmp/p5-manual/chroma"
export SEED_ADMIN_ID="user_001"
cd backend
../.venv/bin/python run_backend.py
```

Terminal B (from `AI-Harness/`):

**Windows (PowerShell):**
```powershell
$env:CHROMA_PATH    = "$env:TEMP\p5-manual\chroma"
$env:KNOWLEDGE_ROOT = "$env:TEMP\p5-manual\Knowledge"
$env:SQLITE_PATH    = "$env:TEMP\p5-manual\harness.db"
cd AI
..\.venv\Scripts\python run_ai.py
```

**macOS / Linux (Bash):**
```bash
export CHROMA_PATH="/tmp/p5-manual/chroma"
export KNOWLEDGE_ROOT="/tmp/p5-manual/Knowledge"
export SQLITE_PATH="/tmp/p5-manual/harness.db"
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

**2. Create the accounts and use the same test files as Phase 4.** Create `alice` and `bob` as described in [Phase 4, Setup step 2](phase-4-manual-test-guide.md#setup). This database is separate from the Phase 4 one, so create them even if you ran Phase 4. Sign in with the User ID; the password is not checked.

**3. Install `jq` for pretty JSON output** (optional, makes curl results readable):

```powershell
choco install jq   # or download from https://jqlang.github.io/jq/download/
```

---

## Test 1 — Set up: upload documents and approve for embedding

This test ensures documents are stored in Chroma before retrieval. Run it even if you ran Phase 4: the servers above use new temporary folders.

1. Log in as **alice** → **Profile** → **Materials** → upload `greenhouse-policy-v1.md` → **Approve for embedding**.
2. Upload `greenhouse-policy-v2.md` and approve (this creates version 2 of the same document).
3. Log out. Log in as **bob** → upload `harbor-ferry-schedule.md` → **Approve for embedding**.

**Expect**

- **Backend log**: three `event=file.embedding_approved` messages (one per approval).
- **AI service log**: three `event=embedding.added` messages.
- **Chroma collections**:
  ```
  user_alice: 1 chunks (greenhouse-policy v2 only; v1 was deleted)
  user_bob:   1 chunks (harbor-ferry-schedule)
  core_kb:    0 chunks
  ```

---

## Test 2 — Dense retrieval: search by meaning finds the right chunk

Dense retrieval searches by embedding similarity. It ranks chunks by cosine distance.

**Query:** "How many minutes does the lamp warm up?" (Alice's scope)

```powershell
# Using curl + jq
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "How many minutes does the lamp warm up?",
    "strategy": "dense",
    "k": 3
  }' | jq '.results[] | {rank: .rank, score: .score, content: .content[0:40]}'
```

**Expect**

- **HTTP 200** with a list of 1–3 results (fewer if fewer than `k` chunks in scope).
- **Top result** should be from Alice's collection (greenhouse-policy v2 contains the lamp information: "twenty minutes").
- **Score:** `0.5–0.9` range (higher is better; exact value depends on the embedding function's seed).
- **Owner:** `owner_type: "user"`, `owner_id: "alice"`.
- **AI service log**: `event=retrieve.done strategy=dense user=alice k=3 results=1 (or 3)`.

**Console output (illustrative)**

```json
{
  "results": [
    {
      "rank": 1,
      "content": "The spectrometer lamp must warm up for twenty minutes...",
      "score": 0.6234,
      "metadata": {
        "doc_id": "abc123def456",
        "version": 2,
        "source": "greenhouse-policy-v2.md",
        "owner_type": "user",
        "owner_id": "alice"
      }
    },
    {
      "rank": 2,
      "content": "Holiday policy: every employee receives twenty-five paid...",
      "score": 0.3892,
      "metadata": {
        "owner_type": "core",
        "owner_id": ""
      }
    },
    {
      "rank": 3,
      "content": "Packing list for the Lisbon conference: laptop charger...",
      "score": 0.2156,
      "metadata": {
        "owner_type": "user",
        "owner_id": "alice"
      }
    }
  ]
}
```

---

## Test 3 — Sparse retrieval: BM25 search by exact words/codes

Sparse retrieval uses BM25 to rank chunks by word overlap. It is best for exact codes and rare proper nouns.

**Query:** "MV Quillon Pier 9" (Bob's search for his ferry schedule)

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: bob" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "MV Quillon Pier 9",
    "strategy": "sparse",
    "k": 3
  }' | jq '.results[] | {rank: .rank, score: .score, owner: .metadata.owner_type}'
```

**Expect**

- **Top result** should be Bob's harbor-ferry-schedule chunk (contains "Quillon" and "Pier 9").
- **Score:** `0.5–2.0` range (BM25 is unbounded; higher is better).
- **Owner:** `user`, `owner_id: "bob"`.
- **Result count:** 1–3 (sparse returns only chunks that share at least one word with the query).
- **AI service log**: `event=retrieve.done strategy=sparse user=bob k=3 results=1`.

**Console output (illustrative)**

```json
{
  "results": [
    {
      "rank": 1,
      "content": "MV Quillon, Pier 9 at 07:40 / 16:10, 55 min to Gullrock...",
      "score": 1.4723,
      "metadata": {
        "owner_type": "user",
        "owner_id": "bob"
      }
    }
  ]
}
```

---

## Test 4 — Verify isolation: Alice's search doesn't return Bob's chunks

This test confirms the Knowledge Isolation Principle. Alice's search never sees Bob's chunks.

**Query:** "MV Quillon ferry" (Alice searches for a ferry — should NOT find Bob's private document)

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "MV Quillon ferry",
    "strategy": "sparse",
    "k": 5
  }' | jq '.results[] | .metadata.owner_id'
```

**Expect**

- **Result:** No hits from `bob` (Bob's harbor-ferry-schedule is not returned).
- **Results:** All entries have `owner_id: "alice"` or `owner_id: ""` (core_kb only).
- **HTTP 200** (even if results are empty; this is normal).
- **AI service log**: `event=retrieve.done strategy=sparse user=alice k=5 results=0 (or more from alice/core only)`.

**Verification**: Run the same query as Bob and confirm he gets his ferry chunk:

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: bob" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "MV Quillon ferry",
    "strategy": "sparse",
    "k": 5
  }' | jq '.results[0].metadata.owner_id'
```

**Expected output:** `"bob"` (Bob sees his own chunk; Alice does not).

---

## Test 5 — Filter by owner: search only user's own collection

The `/ai/retrieve` route accepts a `where` filter. This test searches only the user's own chunks, excluding core_kb.

**Query:** "How many minutes" (Alice's search, filtered to `owner_type: "user"`)

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "How many minutes",
    "strategy": "dense",
    "k": 3,
    "where": {"owner_type": "user"}
  }' | jq '.results[] | {rank: .rank, owner: .metadata.owner_type}'
```

**Expect**

- **All results** have `owner_type: "user"` (no core_kb chunks).
- **Top result** should still be the lamp warmup chunk (highest score from Alice's collection).
- **Result count:** 1 (only Alice's one chunk matches the filter).
- **AI service log**: `event=retrieve.done strategy=dense user=alice k=3 results=1`.

**Compare to unfiltered** (run the same query without the `where` filter):

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "How many minutes",
    "strategy": "dense",
    "k": 3
  }' | jq '.results | length'
```

**Expected output:** `3` (unfiltered returns up to `k=3` results, including core_kb if available).

---

## Test 6 — Merge and score: core_kb results mixed with user results

This test shows that dense search merges and sorts results from both the user's collection and core_kb by score.

**Query:** "paid vacation days per year" (Shared in core_kb policy, not in user collections)

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "paid vacation days per year",
    "strategy": "dense",
    "k": 5
  }' | jq '.results[] | {rank: .rank, score: .score, owner: .metadata.owner_type, owner_id: .metadata.owner_id}'
```

**Expect**

- **Top result** should be from `core_kb` (the holiday policy is stored there, not in Alice's collection).
- **owner_type**: mixed (some `"user"`, some `"core"`).
- **Scores sorted** in descending order: highest score first (regardless of owner).
- **AI service log**: `event=retrieve.done strategy=dense user=alice k=5 results=...`.

**Example output**

```json
{
  "results": [
    {
      "rank": 1,
      "score": 0.6523,
      "owner": "core",
      "owner_id": ""
    },
    {
      "rank": 2,
      "score": 0.3401,
      "owner": "user",
      "owner_id": "alice"
    },
    {
      "rank": 3,
      "score": 0.2847,
      "owner": "user",
      "owner_id": "alice"
    }
  ]
}
```

Notice: core_kb ranked highest by score, even though it's in a different collection.

---

## Optional: Test 7 — Live retrieval with real embeddings

This test uses the real OpenAI embeddings (requires `EMBEDDING_API_KEY` and `LLM_BASE_URL` set in `AI-Harness/.env`).

**Query:** "How soon after shopping should I claim reimbursement?" (paraphrase; dense finds it, sparse doesn't)

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "How soon after shopping should I claim reimbursement?",
    "strategy": "dense",
    "k": 1
  }' | jq '.results[0].content[0:60]'
```

**Expect** (with real embeddings)

- **Dense returns** the expense policy chunk from core_kb (even though the question shares no word with it).
- **Sparse returns** `[]` (no shared words; BM25 scores 0).
- **Score:** `0.70–0.85` range (real embedding semantic similarity).
- **AI service log**: `event=retrieve.done strategy=dense user=alice k=1 results=1`.

**Compare sparse** (same query, sparse strategy):

```powershell
curl -s http://localhost:8002/ai/retrieve `
  -H "X-User-Id: alice" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "How soon after shopping should I claim reimbursement?",
    "strategy": "sparse",
    "k": 1
  }' | jq '.results'
```

**Expected output:** `[]` (empty; sparse can only find chunks that share a word).

---

## Clean-up

1. Stop Terminal A, B, and C with `Ctrl+C`.
2. Delete the folder:
   - **Windows:** `%TEMP%\p5-manual`
   - **macOS/Linux:** `/tmp/p5-manual`

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | Set up: embed documents | | |
| 2 | Dense retrieval by meaning | | |
| 3 | Sparse retrieval by words | | |
| 4 | Verify cross-user isolation | | |
| 5 | Filter by owner_type | | |
| 6 | Merge and sort by score | | |

---

## Common Issues

**Issue: `422 Unprocessable Entity` from `/ai/retrieve`**
- Check the JSON body format: `query` (string), `strategy` (string: `"dense"` or `"sparse"`), `k` (int), optional `where` (dict).
- Example: `curl ... -d '{"query": "text", "strategy": "dense", "k": 3}'`

**Issue: Empty results `[]` when searching**
- **Sparse:** this is normal if the query shares no words with any chunk. Try a query with exact words from the content.
- **Dense:** this means the user's collections don't exist yet. Upload and approve documents first (Test 1).

**Issue: No chunks found even after uploading**
- Verify the approval completed: check the backend log for `event=file.embedding_approved` and the AI log for `event=embedding.added`.
- Wait a few seconds: embedding takes 1–2 seconds per document.

**Issue: "Cannot connect to AI service"**
- Ensure Terminal B (AI service) is running and listening on `http://localhost:8002`.
- Check that the backend can reach it: look for `event=embedding.requested` in the backend log when you click Approve.

**Issue: Results include chunks from another user**
- This is a data isolation bug. Check that `scope_collections` in Phase 5 returns only the requesting user's collection and core_kb.
- Run the isolation test (Test 4) to verify.
