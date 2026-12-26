# Phase 3.2 — Semantic Chunking Implementation Report

## Introduction

This report covers the strategy that cuts text where the **topic changes**, found by comparing sentence embeddings:

**Tasks Covered:**
- **TASK-M1-P3-10** — Semantic chunking: `chunk_semantic` (`ai_service/chunking/semantic.py`)

**Key Implementation Details:**
- The text is split into sentences. Each sentence is turned into an embedding vector. The strategy measures how far each sentence is from the next one, and cuts where the distance is unusually large
- The main tool is **`SemanticChunker`** from `langchain_experimental.text_splitter` (course source: *rag-with-langchain.md "Semantic splitting — `SemanticChunker` … embeds sentences … splits where the embedding similarity drops sharply"*)
- It is the **only chunking strategy that needs an embedding model**. Online, the vectors come from `get_embeddings()` and need `EMBEDDING_API_KEY`. In tests, `FakeEmbeddings` replaces it, so the offline tests need no key and no network
- Chunk sizes are **not fixed**. A chunk is as long as its topic
- The knobs are `buffer_size` (default 1), `breakpoint_threshold_type` (default `"percentile"`) and `breakpoint_threshold_amount` (default `None`, which means the library default, 95 for percentile)
- Chunks carry the parent metadata plus `strategy="semantic"`. There is no `token_count`

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This is one box in the "chunking strategies" layer described in [Phase3_Overall_report.md](Phase3_Overall_report.md). The dispatcher (`chunk_text`) can route `"semantic"` to `chunk_semantic`. It imports `make_chunk` and `log_done` from `base.py`, and `get_embeddings` from `ai_service/llm/client.py`. It does **not** use `patterns.py`, `split_plain_text` or `split_segments`. It is the one strategy in the layer that depends on the LLM layer (Phase 1B), as described in the [LLM connection report](Phase1B1_LLM_Connection_report.md).

### What the strategy does to a document

```
 one Document (semantic_topics.md: 3 paragraphs, 15 sentences)
        |
        |  1. split into sentences
        |  2. embed each sentence  (buffer_size=1 also mixes in the neighbours)
        |  3. distance between sentence i and i+1  -> 14 distances
        |  4. threshold = percentile of those distances
        |  5. cut after every sentence whose distance is above the threshold
        v
 [ coffee sentences ] | [ volcano sentences ] | [ tax sentences ]
        chunk 0             chunk 1                chunk 2
        |
        v
 make_chunk(parent, piece, "semantic", i)      one Document per chunk
```

---

## Expected Output

All values below come from real runs of the tests on `semantic_topics.md` (three paragraphs of five sentences each: coffee, volcano, tax; 15 sentences in all) with `FakeEmbeddings`.

**Metadata of every chunk.**

| Key | Value | Type | Where it comes from |
|-----|-------|------|---------------------|
| `source` | `semantic_topics.md` | str | copied from the parent Document |
| `file_type` | `md` | str | copied from the parent Document |
| `content_type` | `text` | str | `make_chunk` default |
| `strategy` | `semantic` | str | `STRATEGY` constant |
| `chunk_index` | `0`, `1`, `2` | int | order of the chunk |
| `section` | `""` | str | `make_chunk` default |
| `language` | `""` | str | `make_chunk` default |

All values are `str` or `int`, so `is_chroma_safe(metadata)` is true.

### Run A — tuned: `buffer_size=0`, `breakpoint_threshold_amount=90` (3 chunks)

| chunk | chars | topic | starts with | ends with |
|-------|-------|-------|-------------|-----------|
| 0 | 342 | coffee | `Coffee beans need a coffee grinder…` | `…the coffee drips into the mug.` |
| 1 | 344 | volcano | `Volcano geology studies volcano magma…` | `…predict the next volcano eruption.` |
| 2 | 348 | tax | `Tax filing means sending a yearly tax return…` | `…adds a tax penalty to the salary tax bill.` |

**Chunk 0, verbatim:**

```
Coffee beans need a coffee grinder before any coffee brewing. The coffee grinder turns coffee beans into coffee grounds for brewing. Brewing coffee grounds with kettle water makes fresh filter coffee. Kettle water at 94 degrees pours over coffee grounds in the coffee filter. Filter coffee brewing finishes when the coffee drips into the mug.
```

```json
{"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
```

**Chunk 1, verbatim:**

```
Volcano geology studies volcano magma, volcano lava and volcano craters. Magma rises inside the volcano and leaves the volcano crater as lava. Volcano lava cools into basalt rock around the volcano crater. A volcano eruption throws volcano ash and basalt above the crater. Geologists map volcano lava flows to predict the next volcano eruption.
```

```json
{"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
```

**Chunk 2, verbatim:**

```
Tax filing means sending a yearly tax return about your salary to the tax office. Salary tax receipts and tax deduction receipts support the tax return. A tax deduction reduces the taxable salary on the tax return. Tax filing online sends the tax return and tax receipts to the tax office. Late tax filing adds a tax penalty to the salary tax bill.
```

```json
{"chunk_index": 2, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "semantic_topics.md", "strategy": "semantic"}
```

Each chunk is one whole paragraph. Each paragraph contains only its own topic word (`coffee`, `volcano`, `tax`), which is what the test checks.

### Run B — defaults: `buffer_size=1`, percentile, amount `None` (2 chunks)

| chunk | chars | starts with | ends with |
|-------|-------|-------------|-----------|
| 0 | 615 | `Coffee beans need a coffee grinder…` | `…throws volcano ash and basalt above the crater.` |
| 1 | 420 | `Geologists map volcano lava flows to predict the next volcano eruption. Tax filing means…` | `…adds a tax penalty to the salary tax bill.` |

The metadata of both chunks has the same keys as above, with `chunk_index` `0` and `1`.

The cuts are in the **wrong places**. Chunk 0 mixes the coffee paragraph with most of the volcano paragraph. Chunk 1 starts with the last volcano sentence and then holds the whole tax paragraph. See "Why defaults give 2 chunks" in the Implementation section.

**Log line** (Run A, emitted by `log_done`):

```
INFO ai.chunking event=chunk.done strategy=semantic input_docs=1 chunks=3
```

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of `Document` objects to cut |
| `embeddings` | `None` | an `Embeddings` object. `None` means `get_embeddings()` (real model, needs `EMBEDDING_API_KEY`) |
| `buffer_size` | `1` | how many neighbour sentences are joined to each sentence before embedding. `0` embeds each sentence alone |
| `breakpoint_threshold_type` | `"percentile"` | how the cut-off distance is chosen |
| `breakpoint_threshold_amount` | `None` | the amount for that type. `None` means the library default (95 for percentile) |

**Edge cases:**

| Input | Output |
|-------|--------|
| `embeddings=None` and no `EMBEDDING_API_KEY` | `LLMNotConfiguredError: EMBEDDING_API_KEY is empty; set it in AI-Harness/.env`; no chunks |
| Text with one sentence | one chunk (nothing to compare) |
| Whitespace-only or empty text | one chunk with empty `page_content` (the library returns the empty string as one piece; filter these out if needed) |
| Several input Documents | each is cut on its own. `chunk_index` restarts at 0 for each parent |
| A text with one topic | the cut still falls at the largest distances, so a single-topic text can be cut in the wrong place |

---

## Limitations

- **The result depends on the embedding model.** `FakeEmbeddings` counts shared words, so it is not a real meaning model. Real embeddings from the course gateway can give 2 to 4 chunks for the same file, which is why the live test accepts a range
- **Cuts happen between sentences only.** A very long sentence is never split
- **Chunk sizes are uneven.** A chunk can be very long or one sentence. There is no `chunk_size`. If the embedding model has a token limit, check it afterwards (see the [token strategy](Phase3_2_Token_report.md))
- **The defaults suit long texts.** The 95th percentile is built for a document with many sentences, where only the top few jumps are cuts. On a short text of 15 sentences it can cut at a small bump (Run B)
- **The sentence splitter is simple.** `SemanticChunker` splits on `.`, `?` and `!` followed by a space. Abbreviations such as `Dr.` or decimals can cause extra splits
- **It costs a model call.** The real path sends every sentence (or sentence group) to the embedding endpoint. The fake path costs nothing
- **Structure is ignored.** Headings, tables and code are treated as sentences. Use another strategy for structured files
- **`section` and `language` are empty.** The strategy does not know them
- **Extra dependency.** `langchain_experimental` prints a `DeprecationWarning` about `langchain-community` on import. It is a warning, not a failure

---

## Detailed Design

### 1. Test

#### Testing strategy

* The offline tests use one mock file, `AI/tests/test-assets/p3-chunking/semantic_topics.md`. It has three paragraphs with three unrelated topics. Each paragraph repeats its own topic word, so a word-hashing fake can tell the topics apart.
* The fake is `FakeEmbeddings` from `ai_service/llm/fakes.py`. It needs no key and no network.
* The topic tests check **content**, not just a count. Each chunk must contain its own topic word and none of the other two.
* One test is marked `live`. It runs the real embedding model and is skipped unless the key is set. The default `pytest.ini` has `addopts = -m "not live"`, so it is not collected in a normal run.

**Why the offline test is deterministic.**

- `fake_embed(text)` splits the text into lower-case words and puts each word into one of 64 buckets. The bucket is chosen with **`md5`** of the word, not Python's `hash()`. `hash()` is salted differently in every process, so it would give different vectors on each run. `md5` always gives the same bucket. The vector is then scaled to length 1
- Two sentences that share words land in the same buckets, so their vectors are close. Two sentences from different topics share almost no words, so they are far apart
- The test sets **`buffer_size=0`**, so each sentence is embedded alone. With the default of 1, each sentence is mixed with its neighbours, which blurs the topic edge
- The test sets **`breakpoint_threshold_amount=90`** with the default **percentile** type. The threshold becomes the 90th percentile of the 14 distances

Real numbers from the run (distances rounded to 2 places, one per pair of neighbouring sentences):

| Setting | Threshold | Distances | Distances above the threshold | Chunks |
|---------|-----------|-----------|-------------------------------|--------|
| `buffer_size=0`, percentile 90 | 0.735 | `0.25, 0.40, 0.37, 0.53, 1.00, 0.40, 0.39, 0.48, 0.60, 0.79, 0.20, 0.20, 0.26, 0.17` | 5th (1.00) and 10th (0.79) | 3 |
| `buffer_size=1`, percentile 95 (defaults) | 0.188 | `0.03, 0.07, 0.05, 0.18, 0.16, 0.11, 0.07, 0.10, 0.20, 0.17, 0.09, 0.02, 0.03, 0.03` | 9th (0.20) only | 2 |

The two large distances in the tuned run, 1.00 and 0.79, fall exactly between sentence 5 and 6 (coffee to volcano) and between sentence 10 and 11 (volcano to tax). So the cuts land on the paragraph borders, and the result is the same on every run.

**Why defaults give 2 chunks.**

- With `buffer_size=1`, every sentence is embedded together with the sentence before and after it. At a topic border, the sentences on both sides share a neighbour, so their vectors look alike. The jump at the border gets small (all distances shrink to 0.02 to 0.20)
- With the default 95th percentile, only the one largest distance, 0.20, is above the threshold of 0.188. That distance is between sentence 9 and 10, in the **middle of the volcano paragraph**, not at a topic border
- One cut gives 2 chunks. The coffee-to-volcano and volcano-to-tax borders are not cut. The test `test_default_settings_blur_the_boundary_with_fake_embeddings` records this on purpose: it shows why the knobs matter

#### What the tests exercise

`AI/tests/test-scripts/test_chunk_semantic.py` has **3 tests** (2 offline, 1 live).

| Test | Behaviour exercised |
|------|---------------------|
| `test_semantic_chunks_follow_topic_changes` | `buffer_size=0`, amount 90: exactly 3 chunks; each holds its topic word and none of the others; `strategy == "semantic"`; metadata is Chroma-safe; the `chunk.done` log line |
| `test_default_settings_blur_the_boundary_with_fake_embeddings` | default knobs with the fake: exactly 2 chunks |
| `test_semantic_with_real_embeddings` (marked `live`) | real embeddings from `get_embeddings()`: 2 to 4 chunks, and the first chunk starts with `Coffee beans` |

#### How to run

Run from the `AI-Harness` folder in PowerShell. The offline tests:

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_semantic.py -s -v
```

- `-v` prints one line per test with PASSED or FAILED
- `-s` switches off output capture, so `print(format_chunks(chunks))` shows every chunk: a header line `--- chunk N | text | <chars> chars`, the text, and a `metadata:` JSON line. You see 3 chunks for the first test and 2 for the second

**Real result:** both offline tests pass. The live test is deselected (`1 deselected`), so the run ends `2 passed, 1 deselected`.

**The live test.** It needs two environment variables, `LLM_BASE_URL` and `EMBEDDING_API_KEY`, set in `AI-Harness/.env`. If either is missing it is skipped with the reason `LLM_BASE_URL or EMBEDDING_API_KEY not set`. To run it on purpose:

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_semantic.py -m live -s -v
```

This calls the real embedding endpoint. It was **not** run while writing this report, so the 2 to 4 range is the test's assertion, not a measured result. Never paste a key value into a report, a log or a commit.

**The two-key note.** The project has two separate keys: `LLM_API_KEY` for chat and `EMBEDDING_API_KEY` for embeddings. Of all the chunking strategies, **only this one needs the embedding key** (and `LLM_BASE_URL`). Paragraph, section, text-image, table-text, token, code-language and composite chunking run with no key at all.

### 2. Implementation

The whole strategy is one function in `AI/ai_service/chunking/semantic.py`.

```python
STRATEGY = "semantic"

def chunk_semantic(documents, embeddings=None, buffer_size=1,
                   breakpoint_threshold_type="percentile", breakpoint_threshold_amount=None):
```

**Step 1 — Choose the embedding model.**

```python
embeddings if embeddings is not None else get_embeddings()
```

A caller may pass any `Embeddings` object. Tests pass `FakeEmbeddings()`. If none is passed, `get_embeddings()` builds an `OpenAIEmbeddings` from the settings and raises an error when `EMBEDDING_API_KEY` is empty. This keeps the key out of the strategy and makes the offline test possible.

**Step 2 — Build the splitter.**

```python
splitter = SemanticChunker(
    embeddings_or_default,
    buffer_size=buffer_size,
    breakpoint_threshold_type=breakpoint_threshold_type,
    breakpoint_threshold_amount=breakpoint_threshold_amount,
)
```

> **Main API call — `SemanticChunker(embeddings, buffer_size, breakpoint_threshold_type, breakpoint_threshold_amount)`**
> - **Arguments:** an `Embeddings` object; `buffer_size` (neighbour sentences joined before embedding); the threshold type (`"percentile"` here); the threshold amount (`None` gives 95 for percentile).
> - **Returns:** a splitter object. Its `split_text(str)` returns a `list[str]`.
> - **Course source:** *rag-with-langchain.md "Semantic splitting"* and *curriculum-reference §4* ("advanced use of curriculum tools").

**Step 3 — Split each document.**

```python
chunks = []
for doc in documents:
    for i, piece in enumerate(splitter.split_text(doc.page_content.strip())):
        chunks.append(make_chunk(doc, piece, STRATEGY, i))
```

> **Main API call — `splitter.split_text(text)`**
> - **Argument:** the stripped text of one Document.
> - **Returns:** a list of strings, one per semantic chunk.
> - **What happens inside:** (1) cut into sentences; (2) with `buffer_size`, join each sentence with its neighbours; (3) call `embeddings.embed_documents(...)` once for all of them; (4) compute the distance between each sentence and the next (cosine distance, so 0 is the same and larger is further apart); (5) take the percentile of the distances as the threshold; (6) cut after every sentence whose distance is above it.

`.strip()` removes the blank line at the end of the file. The text is not changed in any other way, so the chunks contain the original sentences.

**Step 4 — Build the chunk.**
`make_chunk` copies the parent metadata and adds `content_type`, `strategy`, `chunk_index`, `section` and `language`. There are no extra keys.

**Step 5 — Log.**
`log_done` writes `event=chunk.done strategy=semantic input_docs=… chunks=…` and returns the list.

**Why the knobs are exposed.** The defaults (`buffer_size=1`, percentile 95) are good for long real documents. For a short text they can blur the border (Run B). `buffer_size` and `breakpoint_threshold_amount` let a caller, or a test, tune the cut.

---

## Code Breakdown

| Symbol | File | Role |
|--------|------|------|
| `STRATEGY` | `semantic.py` | the strategy name written to metadata: `"semantic"` |
| `chunk_semantic(documents, embeddings=None, buffer_size=1, breakpoint_threshold_type="percentile", breakpoint_threshold_amount=None)` | `semantic.py` | cut each Document where the topic changes |
| `get_embeddings(override=None, settings=None)` | `llm/client.py` | builds the real `OpenAIEmbeddings`; needs `EMBEDDING_API_KEY` |
| `FakeEmbeddings`, `fake_embed` | `llm/fakes.py` | offline embeddings: md5 word hashing into 64 buckets, length 1 |
| `make_chunk`, `log_done` | `base.py` | build the chunk Document and log the result (see [overall report](Phase3_Overall_report.md)) |

**Design rules enforced:**

- The embedding model is injectable, so tests never need a key or the network
- The fake is deterministic (md5, not `hash()`)
- The text is stripped, and sentences are never rewritten
- Metadata values are only `str`, `int`, `float` or `bool`
- Parent metadata is copied, never changed
- No key value appears in code, logs or this report

---

## Test Coverage

| Area | Test |
|------|------|
| 3 chunks on topic borders, content check, metadata, log | `test_semantic_chunks_follow_topic_changes` |
| Defaults blur the border (2 chunks) | `test_default_settings_blur_the_boundary_with_fake_embeddings` |
| Real embeddings | `test_semantic_with_real_embeddings` (live, skipped by default) |

**Total: 3 tests (2 offline, 1 live).**

**Not tested:**

- Other threshold types (`standard_deviation`, `interquartile`, `gradient`)
- Several Documents in one call
- Empty or one-sentence text
- The error when `EMBEDDING_API_KEY` is missing
- The live test result (not run for this report)

**Run command:**

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_semantic.py -s -v
```

**Result:** 2 passed, 1 deselected (the live test).

---

## Integration with Other Phases

| Direction | What |
|-----------|------|
| Input | `Document` objects from the Phase 2 parsers ([Phase2_Overall_report.md](Phase2_Overall_report.md)) or a plain string through the dispatcher |
| Uses | `make_chunk`, `log_done` from `base.py` ([Phase3_Overall_report.md](Phase3_Overall_report.md)); `get_embeddings` from `llm/client.py` ([Phase1B1_LLM_Connection_report.md](Phase1B1_LLM_Connection_report.md)); `FakeEmbeddings` in tests |
| Consumers | the dispatcher (`"semantic"`) and the chunk endpoint ([Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)) |
| Later phases | the embedding step stores each chunk with its metadata in Chroma. Chunks that follow a topic keep related sentences together, which helps retrieval |

---

## Commits

| Task | Commit | Files created |
|------|--------|---------------|
| TASK-M1-P3-10 | `08e9239` | `AI/ai_service/chunking/semantic.py`, `AI/tests/test-scripts/test_chunk_semantic.py`, `AI/tests/test-assets/p3-chunking/semantic_topics.md` |

---

## Objectives Achieved

✅ Chunks follow topic changes: 3 chunks on the 3 paragraph borders with `buffer_size=0` and percentile 90
✅ The offline test is deterministic (md5 hashing, no network, no key)
✅ The test checks content (topic words), not only the count
✅ The blur caused by the defaults is recorded in a test (2 chunks)
✅ The embedding model is injectable; the real one is used only when no fake is passed
✅ The live test is skipped cleanly without the key, and no key value appears anywhere
✅ Metadata is Chroma-safe

**Key principles:**
- Inject the dependency so the test needs no key
- Prove behaviour with content, not just counts
- Say plainly that results depend on the embedding model and the knobs

## Summary

`chunk_semantic` wraps `SemanticChunker`. It embeds sentences, measures the distance between neighbours and cuts where the distance is above a percentile threshold. With `FakeEmbeddings`, `buffer_size=0` and percentile 90, the three-topic file gives exactly 3 chunks, one per topic, on every run. With the defaults the same file gives 2 chunks cut in the wrong places, which shows why the knobs are exposed. This is the only chunking strategy that needs the embedding key; the two offline tests need none. The live test was not run for this report.
