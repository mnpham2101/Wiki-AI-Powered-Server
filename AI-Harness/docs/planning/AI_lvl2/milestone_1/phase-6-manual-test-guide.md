# Phase 6 — Manual End-to-End Use-Case Tests

Milestone 1 · Plan: [phase-6-integration-use-cases.md](phase-6-integration-use-cases.md)

Six tests that confirm the two Milestone 1 use cases work end to end: UC-1 (upload, embed, ask, answer) and UC-2 (replace, re-embed, ask, different answer), plus core-KB embedding on curator accept and cross-user isolation. All of them use the real LLM gateway, so answer wording varies; check the facts and the tags. Time: about 45 minutes. Run the tests **in order**.

| # | Test | Req |
|---|---|---|
| 1 | UC-1: Upload, approve for embedding, ask, get the v1 facts | M1-R18 |
| 2 | UC-2: Replace with v2, approve, ask again, get the v2 facts | M1-R19 |
| 3 | Verify v1 is archived and Chroma holds only v2 chunks | M1-R19 |
| 4 | Core-KB embedding: curator accepts, all users can ask | M1-R03, M1-R18 |
| 5 | Cross-user isolation | AI-23.6 |
| 6 | Answer with sources | M1-R18 |

---

## Setup

Environment, terminals and shells: [AI-Harness README](../../../../README.md#activate-the-virtual-environment).

Follow [Before a manual test](manual-test-setup.md#before-a-manual-test). Then sign in as `admin` → **Admin** → **Users** and add `alice` and `bob`, both **Editor**. The curator is the seeded `curator` account.

Test files are picked straight from the repository in the upload dialog:

| File | Folder |
|---|---|
| `falcon-maintenance-policy-v1.md`, `falcon-maintenance-policy-v2.md` | `Knowledge/User-Workspace/test-docs/usecase/` |
| `brightwater-core-glossary.md` | `Knowledge/Core-KB/tests-docs/` |
| `harbor-ferry-schedule.md` | `AI-Harness/AI/tests/test-assets/p4-vectorstore/bob/` |

Questions used below:
- **Q1:** "How often must a Falcon X2 drone receive a routine inspection?" (v1: every 30 days, v2: every 45 days)
- **Q2:** "What torque must be applied to the Falcon X2 rotor bolts?" (v1: 42 Nm, v2: 57 Nm)
- **C1:** "What is a Quiet Hold?" (core_kb: 11-minute cool-down)

---

## Test 1 — UC-1: Upload, embed, ask, get the v1 facts

1. Sign in as **alice** → **Profile** → **Materials**.
2. Upload `falcon-maintenance-policy-v1.md` and click **View** to preview it.
3. Click **Approve for embedding**.

**Expect**
- **Screen**: status goes from `pending` to `indexed`.
- **Backend log**: `event=file.embedded user=alice doc_id=<doc_id> version=1 chunks=...`
- **AI log**: `event=embedding.added collection=user_alice ... version=1 chunks=1` and `event=embedding.chunk id=<doc_id>:v1:0 chars=979 ...`

4. Type **Q1** in the **Ask a question...** box and send it.

**Expect**
- **Screen**: the answer says **every 30 days** and carries a tag such as `[D1]`, with a source naming `falcon-maintenance-policy-v1.md (v1)`.
- **Backend log**:
  ```
  event=ask.received user=alice strategy=dense k=4 ...
  event=ai.rag_query.sent user=alice strategy=dense k=4
  event=ask.answered user=alice sources=...
  ```
- **AI log**: `event=rag.query`, `event=retrieve.done strategy=dense user=alice ...`, `event=rag.context`, `event=rag.answer`.

---

## Test 2 — UC-2: Replace, re-embed, ask again, get the v2 facts

1. In Materials, click **Replace** on `falcon-maintenance-policy-v1.md`, pick `falcon-maintenance-policy-v2.md`, then click **View**.

**Expect**
- **Screen**: the row keeps the name `falcon-maintenance-policy-v1.md`, shows `v2`, and status is back to `pending`. The preview shows the new facts.
- **Backend log**: `event=file.replaced user=alice ... version=2 ... archived=...`

2. Ask **Q1** again, before approving.

**Expect** the answer still says **every 30 days**: Chroma holds the v1 chunks until you approve v2.

3. Click **Approve for embedding**.

**Expect**
- **Screen**: status is `indexed`.
- **AI log**: `event=embedding.deleted collection=user_alice ... removed=1`, then `event=embedding.added ... version=2 chunks=2` and two `event=embedding.chunk` lines (`chars=880` and `chars=124`)

4. Ask **Q1** again.

**Expect** the answer says **every 45 days**, with a source marked `(v2)`.

---

## Test 3 — Verify v1 is archived and Chroma holds only v2 chunks

1. In your file manager or the VS Code Explorer, open `AI-Harness/manual-test-data/Knowledge/User-Workspace/alice/archive/v1/`.
2. In the browser, open `http://127.0.0.1:8002/ai/collections/user_alice/items`.

**Expect**
- The folder holds `falcon-maintenance-policy-v1.md` with the old content.
- The page lists two chunk ids, both containing `:v2:`.

---

## Test 4 — Core-KB embedding: curator accepts, all users can ask

1. As **alice**, upload `brightwater-core-glossary.md`, click **Request review** and enter Core-KB version `1.0`.

**Expect** the notice `brightwater-core-glossary.md v1 sent to knowledge curators as brightwater-core-glossary_v1.0.md`, and `event=curation.requested user=alice ... core_version=1.0` in the backend log.

2. Sign out. Sign in as **curator** → **Notifications**. On the **Core knowledge review** panel click **View**, then **Accept**.

**Expect**
- **Screen**: `brightwater-core-glossary.md accepted → Knowledge/Core-KB/brightwater-core-glossary_v1.0.md`
- **Backend log**: `event=curation.accepted reviewer=curator ...`, `event=embedding.requested user=alice ... owner_type=core`, `event=curation.core_embedded ... collection=core_kb ...`
- **AI log**: `event=embedding.added collection=core_kb ...`
- `http://127.0.0.1:8002/ai/collections` now lists `core_kb`.

3. Sign out. Sign in as **alice** and ask **C1**.

**Expect** an answer mentioning the **11-minute cool-down**, tagged `[K1]`.

4. Sign out. Sign in as **bob** and ask **C1**.

**Expect** the same fact with a `[K...]` tag: Core-KB is shared by all users.

---

## Test 5 — Cross-user isolation

1. As **bob**, upload `harbor-ferry-schedule.md` and approve it.
2. Ask "Who is the captain of the MV Quillon?" **Expect** `Ysolde Marrick`, tagged `[D1]`.
3. Sign out. Sign in as **alice** and ask the same question.

**Expect**
- The answer is `I don't know based on the provided documents.` and never names the captain.
- No source mentions `harbor-ferry-schedule.md`.
- **AI log**: the `event=retrieve.done` line shows `user=alice`, and the `event=rag.context` labels contain no chunk of Bob's document.

---

## Test 6 — Answer with sources

1. As **alice**, open the browser DevTools (F12) → **Network** tab.
2. Ask **Q2** and click the `ask` request → **Response**.

**Expect**
- **Screen**: **57 Nm** with a `[D...]` tag.
- **Response**:
  ```json
  {
    "answer": "... 57 Nm [D1] ...",
    "sources": [
      {"label": "D1", "doc_id": "...", "version": 2, "source": "falcon-maintenance-policy-v1.md", "chunk_index": 0}
    ]
  }
  ```
- User documents are tagged `[D...]`, Core-KB chunks `[K...]`. The list holds every retrieved chunk, so there may be several entries.

---

## Clean-up

Follow [After a manual test](manual-test-setup.md#after-a-manual-test).

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | UC-1: Upload, embed, ask (v1) | | |
| 2 | UC-2: Replace, re-embed, ask (v2) | | |
| 3 | v1 archived, Chroma holds v2 | | |
| 4 | Core-KB embedding on curator accept | | |
| 5 | Cross-user isolation | | |
| 6 | Answer with sources | | |

---

## Common Issues

**Answer is "I don't know" when you expect facts**
- The document must be **approved for embedding**, not just uploaded: its status is `indexed`.
- Check the AI log for `event=embedding.added`.

**Old v1 facts still appear after Replace**
- v2 is not approved yet. Click **Approve for embedding**.

**"The AI service is unavailable"**
- Check the AI log for the error. An empty key shows as `... is empty; set it in AI-Harness/.env`.

**Core-KB document is not searchable after Accept**
- Look for `event=curation.core_embed_failed` or `event=curation.core_embed_skipped` in the backend log. The accept is kept even if embedding fails.

**Sources include another user's document**
- This is a data isolation bug. File an issue.

The scripted version of UC-1 and UC-2 is an automated integration test: [demo_use_cases.py](../../../../integration_tests/demo_use_cases.py).
