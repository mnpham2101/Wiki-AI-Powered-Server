# Phase 4 — Manual System Test

Milestone 1 · Plan: [phase-4-chroma-vector-store.md](phase-4-chroma-vector-store.md)

Four tests that confirm documents are uploaded, chunked, indexed and kept apart per user. You work in the web app and check the console logs. Time: about 15 minutes. Run them **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Upload, approve for embedding, check the chunks (UC-1) | M1-R14, M1-R16, AI-20 |
| 2 | Replace the document and index the new version (UC-2) | M1-R15, M1-R16 |
| 3 | Each user has a separate collection | AI-23.6 |
| 4 | Read the stored chunks in the browser | AI-20 |

---

## Setup

Environment, terminals and shells: [AI-Harness README](../../../../README.md#activate-the-virtual-environment).

Follow [Before a manual test](manual-test-setup.md#before-a-manual-test). Then sign in as `admin` → **Admin** → **Users** and add `alice` and `bob`, both **Editor**.

Test files are picked straight from the repository in the upload dialog: `AI-Harness/AI/tests/test-assets/p4-vectorstore/`.

---

## Test 1 — Upload, approve for embedding, check the chunks (UC-1)

1. Sign in as **alice** → **Profile** → **Materials**.
2. Upload `alice/greenhouse-policy-v1.md` and click **View**.
3. Click **Approve for embedding**.

**Expect**

- **Screen**: the row shows `v1`; status goes from `pending` to `indexed`.
- **Backend log**: `event=file.uploaded`, `event=file.embedding_approved`, `event=embedding.requested`, `event=file.embedded user=alice ... chunks=1`.
- **AI log**:

  | Line | What to check |
  |---|---|
  | `event=collection.opened name=user_alice count=0` | Alice's own collection |
  | `event=embedding.chunked ... strategy=recursive_section chunks=1` | strategy and chunk count |
  | `event=embedding.added collection=user_alice ... chunks=1` | chunks stored |
  | `event=embedding.chunk id=<doc_id>:v1:0 chars=521 preview="# Lumen Greenhouse Irrigation Policy (version 1) ..."` | one line per chunk: size and first 80 characters |
  | `event=embedding.verified ... count=1 versions=[1]` | read back from the store |

- **Explorer** (file manager or VS Code): `AI-Harness/manual-test-data/chroma/` now exists, with `chroma.sqlite3`. It is created by the first approval, not at startup.

## Test 2 — Replace the document and index the new version (UC-2)

1. Click **Replace** on the row and pick `alice/greenhouse-policy-v2.md`, then **View**.
2. Click **Approve for embedding**.

**Expect**

- **Screen**: the row keeps its name and shows `v2`; status is `pending` after Replace and `indexed` after approval.
- **Backend log**: `event=file.replaced ... version=2`, then `event=file.embedded ... version=2 chunks=1`.
- **AI log**: `event=embedding.deleted collection=user_alice ... removed=1`, `event=embedding.added ... version=2 chunks=1`, `event=embedding.chunk id=<doc_id>:v2:0 chars=534 preview="# Lumen Greenhouse Irrigation Policy (version 2) ..."`, `event=embedding.verified ... versions=[2]`.

## Test 3 — Each user has a separate collection

1. Sign out. Sign in as **bob**, upload `bob/harbor-ferry-schedule.md` and click **Approve for embedding**.
2. Ask "Who is the captain of the MV Quillon?"
3. Sign out. Sign in as **alice** and ask the same question.

**Expect**

- **AI log** for step 1: `event=embedding.added collection=user_bob ... chunks=1` and `event=embedding.chunk ... chars=371`.
- Bob's answer names **Ysolde Marrick**.
- Alice gets `I don't know based on the provided documents.` Her `event=rag.context` line lists only her own chunk id (`...:v2:0`), never Bob's.

## Test 4 — Read the stored chunks in the browser

The log shows the first 80 characters of each chunk. These pages show the full content and metadata.

1. Open `http://127.0.0.1:8002/ai/collections`
2. Open `http://127.0.0.1:8002/ai/collections/user_alice/items`

**Expect**

- Two collections, `user_alice` and `user_bob`, with count 1 each.
- Alice's item: id ending in `:v2:0`, metadata `"owner_id": "alice"` and `"version": 2`, and a text containing `05:15` and `Petra Vlasic`.

---

## Clean-up

Follow [After a manual test](manual-test-setup.md#after-a-manual-test).

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | Upload, approve, chunks (UC-1) | | |
| 2 | Replace and index v2 (UC-2) | | |
| 3 | Separate collections | | |
| 4 | Stored chunks in the browser | | |

---

## Common Issues

**Approve fails with `502 embedding failed`**
- Run [Check the LLM keys](../../../../README.md#check-the-llm-keys), then restart the AI service.

**Backend log shows `event=ai.unreachable`**
- The AI service is not running or has not finished starting.
