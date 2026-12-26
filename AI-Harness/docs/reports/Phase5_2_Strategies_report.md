# Phase 5.2 — Dense and Sparse Search (Implementation Report)

## Introduction

This report covers the two search lanes of Phase 5. Both take the same inputs (the scoped collections from 5.1, a question, `k` and an optional filter) and return a list of `RetrievedChunk`. They live in separate files and share no state, so they were written in parallel.

**Tasks Covered:**
- **TASK-M1-P5-03** — `dense_search`: Chroma vector search over the user's collection and `core_kb` ([dense.py](../../AI/ai_service/retrieval/dense.py))
- **TASK-M1-P5-04** — `sparse_search`: BM25 keyword search over the same two collections ([sparse.py](../../AI/ai_service/retrieval/sparse.py))

**Key Implementation Details:**
- Dense asks Chroma for the `k` nearest vectors **in each collection**, turns the cosine distance into a score (`1 - distance`), merges the two lists and keeps the best `k`
- Sparse reads every in-scope chunk, builds **one** BM25 index over user + core together, and keeps only chunks that share a word with the question
- Both tag each hit with `owner_type` and `owner_id` from the collection it came from
- Dense tests assert **ranks**; sparse tests assert **exact BM25 scores**

## High-Level Architecture

The strategy concepts (what dense and BM25 mean, how to choose, score meaning) and the three HLD diagrams are in [Phase5_Overall_report.md](Phase5_Overall_report.md). This report only details the two lanes.

![Phase 5 retrieval strategies](../assets/phase-5-report-strategies.svg)

| | `dense_search` | `sparse_search` |
|---|---|---|
| Chroma call | `collection.query(query_texts=[q], n_results=min(k, count), where=..., include=[documents, metadatas, distances])` | `collection.get(where=..., include=[documents, metadatas])` |
| Per collection | Once, returns at most `k` hits | Once, returns **all** matching chunks |
| Scoring | Chroma computes the cosine distance; `score = round(1 - distance, 4)` | `BM25Okapi` (inside `BM25Retriever`) scores every chunk; `score = round(bm25, 4)` |
| Merge | Up to `2k` hits, `sort_top_k(hits, k)` | One index already covers both collections; `sort_top_k(hits, k)` |
| Result for no match | Still `k` neighbours | `[]` |
| Needs the embedding function | Yes (to embed the question) | No (the collection handle is built with it, but it is never called) |

**Merge rule** ([models.py](../../AI/ai_service/retrieval/models.py)): `sorted(hits, key=lambda h: (-h.score, h.metadata["chunk_id"]))[:k]`. Best score first; equal scores are ordered by `chunk_id`, so a run is repeatable.

## Expected Output

All results below are real runs of the two test files (`-s -v`, warnings trimmed). The test corpus has three collections: `user_alice` (4 chunks), `user_bob` (3) and `core_kb` (4), embedded with the offline fake embedding function.

**test_retrieval_dense.py** — 10 passed

```
[D1] user=alice strategy=dense query='how many minutes does the lamp warm up'
    1.   0.600  user  a11ce0000001:v1:1    The spectrometer lamp must warm up for twenty minutes be
    2.   0.289  core  c0de00000001:v1:1    Expense reports are submitted within thirty days of the
    3.   0.265  user  a11ce0000002:v1:0    Packing list for the Lisbon conference: laptop charger,
[D2] user=bob strategy=dense query='how many paid vacation days per year'
    1.   0.550  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    2.   0.283  user  b0b000000002:v1:0    Private note: my vacation cabin near Bergen is booked fr
    3.   0.218  user  b0b000000001:v1:1    Drone batteries are charged at room temperature and neve
[D4] user=bob strategy=dense query='drone batteries and cold temperature'
    1.   0.516  user  b0b000000001:v1:1    Drone batteries are charged at room temperature and neve
    2.   0.217  core  c0de00000001:v1:0    Holiday policy: every employee receives twenty-five paid
    3.   0.183  user  b0b000000001:v1:0    Purchase order QV-9032 covers the replacement drone batt
[F1] user=alice strategy=dense query='pipette tips and nitrile gloves'
    1.   0.596  user  a11ce0000001:v1:2    | item | quantity | | pipette tips | 400 | | nitrile glo
[F3] user=alice strategy=dense query='drone batteries'
    (no results)
[D-iso] user=alice strategy=dense query='QV-9032'
    1.   0.177  core  c0de00000002:v1:1    Maintenance standard SM-12: clean the spectrometer optic
    2.   0.172  user  a11ce0000001:v1:1    The spectrometer lamp must warm up for twenty minutes be
    3.   0.000  user  a11ce0000001:v1:0    Calibration log for the Brightwater spectrometer: firmwa
```

(D3 and F2 also pass; they are omitted here for length.) Read the output like this:
- **D1:** the lamp chunk is first, and it is the user's own chunk (`user`). Two other chunks follow with low scores. This is dense: it always fills the list up to `k`
- **D2:** bob's question about vacation days finds the **core** holiday policy first, then his own private note. Both collections contribute
- **F1, F3:** the filter narrows the list. In F3 alice asks for `owner_id = bob`; nothing is returned, because bob's collection is not in her scope
- **D-iso:** alice searches for bob's order code. Dense still returns 3 chunks, but all are alice's or core. Their scores are weak (0.177 at best)

The scores are **illustrative of the order only**. The fake embedding is a hash of the words into 64 buckets, so it measures word overlap, not meaning.

**test_retrieval_sparse.py** — 10 passed

```
[S1] user=alice strategy=sparse query='ZX-4471'
    1.   1.472  user  a11ce0000001:v1:0    Calibration log for the Brightwater spectrometer: firmwa
[S2] user=bob strategy=sparse query='ZX-4471'
    (no results)
[S3] user=alice strategy=sparse query='QV-9032'
    (no results)
[S4] user=bob strategy=sparse query='QV-9032'
    1.   1.481  user  b0b000000001:v1:0    Purchase order QV-9032 covers the replacement drone batt
[S5] user=alice strategy=sparse query='SM-12 optical window'
    1.   5.042  core  c0de00000002:v1:1    Maintenance standard SM-12: clean the spectrometer optic
[P1] user=alice strategy=sparse query='How soon after shopping should I claim reimbursement?'
    (no results)
```

- **S1 / S4:** a rare code is found, and it is the only hit
- **S2 / S3:** the same code asked by the other user returns nothing: isolation
- **S5:** a core chunk is in every user's sparse scope. All three question words (`sm-12`, `optical`, `window`) are in the chunk, and `sm-12` is rare, so the score is high: 5.042
- **P1:** a paraphrase with no shared word returns `[]`. This is the offline proof that sparse misses paraphrases. The dense half of the proof needs real embeddings and is in the live test of [5.3](Phase5_3_Service_API_report.md)

**The same question with real embeddings** (from the live run and the real service call, store with `text-embedding-3-small`):

| Case | dense | sparse |
|---|---|---|
| P: `How soon after shopping should I claim reimbursement?` (alice) | core `c0de00000001:v1:1` first, **0.560**; next 0.167 and 0.161 | `[]` |
| S: `ZX-4471` (alice) | `a11ce0000001:v1:0` first but weak, **0.345**; next 0.195 and 0.170 | `a11ce0000001:v1:0`, **1.472**, only hit |

The two strategies are complementary: each wins one row.

## Limitations

These are verified against the code and the tests.

- **Dense has no threshold.** It returns up to `k` hits whatever their score. With a scope of 8 chunks and `k=3`, an unrelated question returns 3 chunks. The caller must judge the score
- **Dense scores of the offline tests mean word overlap only.** The tests therefore never assert a dense score. Real semantic behaviour is only checked in the live test
- **`n_results` is capped at the collection size** (`min(k, count)`) and an **empty collection is skipped**, because Chroma needs `n_results >= 1`. `test_empty_collection_is_skipped` covers it
- **Sparse rebuilds the index on every call.** `BM25Retriever.from_documents` runs each time, over every chunk that `collection.get` returns. There is no cache and no `limit`
- **Sparse is word-exact.** No stemming, no synonyms, no stop-word list. The tokenizer is lower-case plus the pattern `[a-z0-9]+(?:-[a-z0-9]+)*`. Letters with accents (for example the `ö` in a Nordic name) are not matched by `[a-z0-9]`: they split the word. The mock corpus writes `Tromso` without the accent, so the tests do not touch this case
- **A sparse score can be zero or negative on a small scope.** BM25's IDF of a word that is in half of the chunks is 0, and in the only chunk it is negative. For that reason sparse keeps a chunk when it **shares a word** with the question, and does not test `score > 0`. Example from the tests: with the filter `content_type = "table"` only one chunk is left, and `nitrile gloves` scores **-0.5493** on it, still returned
- **A filter changes sparse scores.** `where` is applied before the index is built, so removing chunks changes IDF. The same question can score differently with and without a filter. That is intended (the filtered set is the whole corpus for that call)
- **Dense and sparse scores are not comparable** with each other (a cosine versus an unbounded BM25 value)
- **BM25 internals are used through an undocumented attribute.** `retriever.vectorizer.get_scores(tokens)` and `retriever.docs` are public attributes of `BM25Retriever`, but `BM25Retriever.invoke()` itself returns no scores. If `langchain-community` changes those attributes, `sparse.py` breaks; the exact-score test would catch it. The installed `langchain-community` is 0.4.2 and prints a deprecation notice that the package is being sunset
- **The `where` filter has no allow-list.** A malformed filter raises a Chroma error; 5.3 turns it into a `ValueError` (400 on the route)

## Detailed Design

### 1. Test — commands and expected results

Run from `AI-Harness/AI` in PowerShell:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_retrieval_dense.py -v -s
..\.venv\Scripts\python -m pytest tests\test-scripts\test_retrieval_sparse.py -v -s
```

Both together:

```powershell
..\.venv\Scripts\python -m pytest tests\test-scripts\test_retrieval_dense.py tests\test-scripts\test_retrieval_sparse.py -q
```

Expected: `20 passed`. The real output is in the Expected Output section.

**Test setup** ([p5_corpus.py](../../AI/tests/test-scripts/p5_corpus.py), from 5.1):
- `p5_client`: a Chroma folder under pytest's temp directory (`PersistentClient`, because `EphemeralClient` shares data across a process), filled by `seed()` with the three JSON files. Each collection is created the way Phase 4 does it, in cosine space
- `p5_ef`: `FakeEmbeddingFunction`, a stable md5 hash of words into 64 dimensions. No network and no key
- `load_queries()`: reads the 14 cases in [queries.json](../../AI/tests/test-assets/p5-retrieval/queries.json). Each case has `user_id`, `strategy`, `k`, `query`, optional `where`, the expected top chunk id, the expected owner tag and a `why` sentence
- `assert_case()`: for an expected top, checks the top chunk id, its `owner_type`, that scores are sorted, that at most `k` hits came back, and that every hit matches the `where` filter; for `expected_top = null` it checks the list is empty

**Test data** (fictional, in [test-assets/p5-retrieval](../../AI/tests/test-assets/p5-retrieval)):

| File | Collection | Chunks | Hooks |
|---|---|---|---|
| `alice.json` | `user_alice` | 4 | rare code `ZX-4471`, Brightwater, Lisbon, the lamp warm-up, one `content_type: table` chunk |
| `bob.json` | `user_bob` | 3 | rare code `QV-9032`, Tromso, a private vacation note |
| `core.json` | `core_kb` | 4 | holiday policy, expense deadline, laser safety, standard `SM-12` |

Alice's scope is 8 chunks (4 + 4). The corpus keeps at least 7 chunks in every scope, because BM25 gives IDF 0 to a word found in half of the documents: with 2 chunks a rare-code match would score 0.

**What each dense test proves:**

| Test | Proves |
|---|---|
| `test_dense_cases[D1]` | A paraphrase that still shares words ranks the lamp chunk first, owner `user` |
| `[D2]`, `[D3]` | The same core holiday chunk is first for bob and for alice, owner `core` |
| `[D4]` | Bob's charging rule ranks above his purchase order |
| `[F1]` | `where content_type = table` leaves one chunk |
| `[F2]` | `where doc_id = a11ce0000001` excludes the core `SM-12` chunk although it mentions the spectrometer |
| `[F3]` | `where owner_id = bob` as alice returns `[]`: a filter cannot widen the scope |
| `test_dense_score_is_cosine_similarity` | The top score equals the cosine similarity computed with numpy from the same vectors (tolerance 0.001) |
| `test_dense_always_returns_neighbours_but_never_other_users` | A query for bob's code still returns 3 hits for alice, and none is bob's |
| `test_empty_collection_is_skipped` | An empty collection gives `[]` without a Chroma error |

**What each sparse test proves:**

| Test | Proves |
|---|---|
| `test_sparse_cases[S1]` to `[S5]` | Rare codes found by their owner; nothing for the other user; core found by everyone |
| `[P1]` | A zero-overlap paraphrase returns `[]` |
| `test_tokenize_keeps_codes_and_drops_punctuation` | `"Order QV-9032, firmware ZX-4471."` becomes `['order', 'qv-9032', 'firmware', 'zx-4471']` |
| `test_rare_code_score_is_exact_bm25` | `ZX-4471` scores `1.4720` (tolerance 0.0001) over the 8 chunks in alice's scope |
| `test_where_is_applied_before_bm25` | `content_type = table` returns the one table chunk with score `-0.5493`; `content_type = text` returns `[]` |
| `test_empty_query_or_empty_scope_returns_nothing` | A query of only punctuation (`?!`), and a filter that matches nothing, both return `[]` |

**Why the sparse numbers are exact and the dense ones are not.** BM25 is plain arithmetic over word counts, so the score of `ZX-4471` is fixed by the corpus: IDF = ln((8 - 1 + 0.5) / (1 + 0.5)) = 1.6094, times a term and length factor, giving 1.472. The dense score depends on the embedding. The fake hashes words into 64 buckets, so a different hash would shift the values. The plan checked 12 plausible fakes; the expected top chunk was the same in all, with a smallest winning margin of 0.058. The tests therefore assert the order.

### 2. Implementation steps

#### P5-03 — Dense search

`dense_search(scoped, query, k, where)` loops over the scoped collections. For each one it reads `count()`, skips an empty collection, and calls `query` for `min(k, count)` neighbours. It then turns each distance into a score, tags the hit and collects everything. At the end `sort_top_k` keeps the best `k` of the (at most `2k`) hits.

Key Chroma call in [dense.py](../../AI/ai_service/retrieval/dense.py):

```python
res = sc.collection.query(query_texts=[query], n_results=min(k, size), where=where or None, include=["documents", "metadatas", "distances"])
hits.append(RetrievedChunk(doc, tag(meta, sc, cid), round(1.0 - float(dist), 4)))
```

Three details:
- `query_texts` is a **list**, even for one question. Results are nested the same way, so the code reads `res["ids"][0]`
- `where or None`: an empty dictionary `{}` is not a valid Chroma filter, so it is turned into `None`
- The score is `1 - distance`. This is correct because Phase 4 created every collection with `{"hnsw": {"space": "cosine"}}`. On an `l2` collection the number would not be a cosine

The question is embedded **inside Chroma**: the collection handle was opened with the embedding function (see `scope_collections` in 5.1), so `query_texts` is turned into a vector there. There is one embedding call per collection that is searched. Proved by the D, F and D-iso tests and `test_dense_score_is_cosine_similarity`.

#### P5-04 — Sparse search

`sparse_search` has three steps.

1. **Load.** `load_documents` calls `collection.get(where=..., include=["documents", "metadatas"])` on each scoped collection and wraps every chunk as a LangChain `Document`, tagged with owner and `chunk_id`
2. **Index.** One `BM25Retriever` is built over **all** the loaded documents, user and core together, with `preprocess_func=tokenize`. One index means one IDF table, so a core chunk and a user chunk are scored on the same scale
3. **Score and filter.** `retriever.invoke(query)` returns the top-`k` documents without scores. The scores are read from `retriever.vectorizer.get_scores(tokens)`, which holds one BM25 score per document in the same order. A document is kept only if it shares a token with the question

Key calls in [sparse.py](../../AI/ai_service/retrieval/sparse.py):

```python
retriever = BM25Retriever.from_documents(docs, k=k, preprocess_func=tokenize)
raw = retriever.vectorizer.get_scores(tokens)
```

Why `from_documents(..., preprocess_func=tokenize)`: the default tokenizer splits on spaces, so `"ZX-4471."` (with the dot) would not match `zx-4471`, and `ZX-4471` would not match `zx-4471` because of case. The custom `tokenize` lower-cases and keeps a hyphenated code whole.

Why "shares a word" and not "score > 0": see Limitations. The overlap rule keeps a real match whose BM25 score is 0 or negative on a tiny scope, and drops chunks with no word in common (case P1).

The question is tokenized with the same function. If it has no token (for example `?!`) or there is nothing to index, the function returns `[]` at once, because `BM25Okapi` cannot be built on an empty corpus. Proved by all the S cases, P1, `test_rare_code_score_is_exact_bm25`, `test_where_is_applied_before_bm25` and `test_empty_query_or_empty_scope_returns_nothing`.

## Code Breakdown

| Function | Purpose |
|---|---|
| `dense_search(scoped, query, k, where)` | Nearest vectors from each scoped collection, score `1 - distance`, merged to the top `k` |
| `TOKEN`, `tokenize(text)` | Lower-case, split on `[a-z0-9]+(-[a-z0-9]+)*`; keeps `zx-4471` as one token |
| `load_documents(scoped, where)` | Every in-scope chunk (after the filter) as a `Document` with owner tags |
| `sparse_search(scoped, query, k, where)` | One BM25 index over user + core; scored, overlap-filtered, merged to the top `k` |
| `sort_top_k(hits, k)` (5.1) | Best score first, `chunk_id` breaks ties, cut to `k` |
| `tag(metadata, scoped, chunk_id)` (5.1) | Adds `chunk_id`; sets owner from the collection |

## Test Coverage

| Test file | Tests | Result |
|---|---|---|
| `test_retrieval_dense.py` | 10 (7 cases D1 to D4 and F1 to F3, plus 3) | 10 passed |
| `test_retrieval_sparse.py` | 10 (6 cases S1 to S5 and P1, plus 4) | 10 passed |
| **Total** | **20** | **20 passed** |

The case P2 (dense paraphrase) is `live_only` and excluded here. All tests above use the fake embedding function and a temporary on-disk Chroma. No network is needed.

## Integration with Other Phases

- **Phase 5.1:** both lanes take `ScopedCollection` objects and use `tag` and `sort_top_k` from [scope.py](../../AI/ai_service/retrieval/scope.py) and [models.py](../../AI/ai_service/retrieval/models.py)
- **Phase 4 (vector store):** the lanes read the collections Phase 4 writes. They rely on the cosine space, on the metadata keys (`content_type`, `doc_id`, ...) used in filters, and on the chunk id format
- **Phase 1B (embeddings):** the dense lane embeds the question with the same embedding function that embedded the chunks. The sparse lane does not need it
- **Phase 5.3:** `retrieve()` chooses between the two functions with a dispatch table and adds validation and logging. See [Phase5_3_Service_API_report.md](Phase5_3_Service_API_report.md)
- **Phase 6 (answers):** receives the merged list. A later hybrid mode would call both functions and fuse their ranks

## Commits

| Hash | Subject |
|---|---|
| `33e4a8e` | feat(retrieval): add dense search over user and core [TASK-M1-P5-03] |
| `b43f0e0` | feat(retrieval): add sparse BM25 search over user+core [TASK-M1-P5-04] |

## Objectives Achieved

- Dense search returns the nearest chunks of the user and of the core KB, with cosine similarity as the score (proved against numpy)
- Sparse search returns exact rare-code matches with exact BM25 scores
- Both respect the scope: a filter or a question can never reach another user's chunks
- The strategies differ as expected: sparse returns `[]` for a paraphrase (offline), dense returns something for every question

## Summary

Phase 5.2 adds the two search lanes. Dense asks Chroma for the nearest vectors in the user's collection and in `core_kb`, scores them `1 - cosine distance`, and keeps the best `k`. Sparse builds one BM25 index over both collections after the filter, scores with the `rank_bm25` defaults, and keeps chunks that share a word with the question. Both tag hits by the collection they came from. 20 tests pass. The known weak points are: dense has no relevance threshold, the sparse index is rebuilt on every call, sparse is word-exact only, and sparse scores can be zero or negative on a very small scope.
