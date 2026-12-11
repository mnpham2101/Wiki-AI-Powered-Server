# Phase 5 retrieval corpus (mock data, fictional)

Pre-chunked documents for the dense and sparse retrieval tests. Plan: `docs/planning/AI_lvl2/milestone_1/phase-5-retrieval-dense-sparse.md`.

| File | Chroma collection | Chunks | Hooks |
|---|---|---|---|
| `alice.json` | `user_alice` | 4 | rare code `ZX-4471`, Brightwater, Lisbon, lamp warm-up, one table chunk |
| `bob.json` | `user_bob` | 3 | rare code `QV-9032`, Tromso, private vacation note |
| `core.json` | `core_kb` | 4 | holiday policy, expense deadline, laser safety, standard `SM-12` |
| `queries.json` | — | 14 cases | `expected_top` = chunk id ranked first; `null` = result list must be empty; `live_only` = real embeddings only |

Rules the data follows:

- Chunk id = `{doc_id}:v{version}:{chunk_index}`; metadata = Phase 0 §3.7, values are `str` or `int` only.
- Each rare code appears in exactly one chunk, so BM25 ranks it first for its owner and returns nothing for anyone else.
- Dense cases (D*, F*) share several words with their target, because the offline `FakeEmbeddingFunction` is a bag-of-words hash. The expected rank was checked against 12 hash/tokenizer variants of such a fake.
- P1/P2 query shares no word with any chunk in alice's scope: sparse must return nothing; dense finds the expense chunk only with real embeddings.

Keep every scope at 7 or more chunks: BM25 gives IDF 0 to a word found in half of the documents, so a 2-document scope would score a rare-code match 0.
