# Phase 5 — Manual Retrieval Tests

Milestone 1 · Plan: [phase-5-retrieval-dense-sparse.md](phase-5-retrieval-dense-sparse.md)

Five tests that confirm a question asked in the web app retrieves the right chunks. You read what was retrieved in the AI log. Time: about 15 minutes. Run them **in order**.

| # | Test | Req |
|---|---|---|
| 1 | Index the test documents | M1-R14 |
| 2 | Search by meaning finds the right chunk | M1-R17 |
| 3 | A user's results mix own and Core-KB chunks | M1-R17 |
| 4 | Core-KB content ranks first for a Core-KB question | M1-R17 |
| 5 | A user never retrieves another user's chunks | AI-23.6 |

**Not tested here:** the web app always uses dense search with the default number of results and no filter. Sparse (BM25) search, `k` and metadata filters are covered by the automated tests (`test_retrieval_sparse.py`, `test_retrieval_scope.py`, `test_retrieval_service.py`, `test_api_retrieve.py`).

---

## Setup

Environment, terminals and shells: [AI-Harness README](../../../../README.md#activate-the-virtual-environment).

Follow [Before a manual test](manual-test-setup.md#before-a-manual-test). Then sign in as `admin` → **Admin** → **Users** and add `alice` and `bob`, both **Editor**.

## Test 1 — Index the test documents

| Step | User | Action |
|---|---|---|
| 1 | `alice` | **Profile** → **Materials**: upload `AI-Harness/AI/tests/test-assets/p4-vectorstore/alice/greenhouse-policy-v1.md` and `Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v1.md`; **Approve for embedding** on each |
| 2 | `bob` | upload `AI-Harness/AI/tests/test-assets/p4-vectorstore/bob/harbor-ferry-schedule.md`; **Approve for embedding** |
| 3 | `alice` | upload `Knowledge/Core-KB/tests-docs/brightwater-core-glossary.md`; click **Request review**, version `1.0` |
| 4 | `curator` | **Notifications** → **Core knowledge review** → **View**, then **Accept** |

**Expect** in the AI log, one `event=embedding.chunk` line per chunk:

| Document | Collection | Chunks | `chars` |
|---|---|---|---|
| greenhouse policy | `user_alice` | 1 | 521 |
| falcon policy v1 | `user_alice` | 1 | 979 |
| ferry schedule | `user_bob` | 1 | 371 |
| core glossary | `core_kb` | 1 | 623 |

Note each `doc_id`: the tests below refer to them.

## Test 2 — Search by meaning finds the right chunk

1. As **alice**, ask "When are the tomato plants given water?"

**Expect**

- **Screen**: the answer says **06:30**.
- **AI log**: `event=retrieve.done strategy=dense user=alice ...` where `top=` is the greenhouse chunk id, although the question does not use the document's words "waters the tomato beds".

## Test 3 — A user's results mix own and Core-KB chunks

Look at the same `event=retrieve.done` line.

**Expect** `results=3 user_hits=2 core_hits=1`. The `event=rag.context` line that follows lists the three chunk ids with their tags: `D` for Alice's documents, `K` for Core-KB.

## Test 4 — Core-KB content ranks first for a Core-KB question

1. As **alice**, ask "What is a Quiet Hold?"

**Expect**

- **Screen**: the **11-minute cool-down**, tagged `[K...]`.
- **AI log**: `top=` is the glossary chunk id.
- Note: `top_score` may be lower than when retrieving user documents alone, as multiple collections are now being searched.

## Test 5 — A user never retrieves another user's chunks

1. As **alice**, ask "Who is the captain of the MV Quillon?"
2. Sign out. Sign in as **bob** and ask the same question.

**Expect**

- Alice gets `I don't know based on the provided documents.` Her `event=rag.context` line has no ferry chunk id.
- Bob gets **Ysolde Marrick**; `top=` is the ferry chunk id, and `results=2 user_hits=1 core_hits=1`. The chunk id follows `"{doc_id}:v{version}:{chunk_index}"`

---

## Clean-up

Follow [After a manual test](manual-test-setup.md#after-a-manual-test).

## Results

| # | Test | Pass / Fail | Notes |
|---|---|---|---|
| 1 | Index the documents | | |
| 2 | Search by meaning | | |
| 3 | Own and Core-KB chunks mixed | | |
| 4 | Core-KB ranks first | | |
| 5 | Cross-user isolation | | |

---

## Common Issues

**The counts differ**
- The data folder was not empty. Follow [After a manual test](manual-test-setup.md#after-a-manual-test), then start again.

**Results include another user's chunk id**
- This is a data isolation bug. File an issue.
