# Phase 3.2 — Token Chunking Implementation Report

## Introduction

This report covers the strategy that cuts text into windows of a fixed number of **tokens**:

**Tasks Covered:**
- **TASK-M1-P3-07** — Token chunking: `chunk_by_tokens` (`ai_service/chunking/tokens.py`)
- **TASK-M1-P3-13** (later change) — optional `encoding_name` argument on `chunk_by_tokens`

**Key Implementation Details:**
- Every chunk holds at most `chunk_size` tokens (default **100**). The next chunk starts `chunk_overlap` tokens (default **20**) before the previous one ended
- The cut points are **blind to meaning**. A chunk can start or end in the middle of a sentence, and even in the middle of a word piece. That is the price of an exact size
- The main tool is **`TokenTextSplitter`** from `langchain_text_splitters` (course source: *graph-rag-with-langchain.md §1.2*). It uses **`tiktoken`** to turn text into tokens (course source: *rag-with-langchain.md "By tokens … requires a tokenizer (e.g. tiktoken)"*)
- The default tokenizer is **`gpt2`**, which is what `TokenTextSplitter()` uses when no encoding is given. A caller can switch to another encoding such as **`cl100k_base`** with `encoding_name=` (added by TASK-M1-P3-13)
- Each chunk gets a `token_count` in metadata, counted with the **same** encoding as the splitter, so the number matches the window
- The tiktoken vocabulary file is cached in a folder set in `ai_service/config.py`, so the strategy works offline after the first download
- No key is needed. This strategy never calls an LLM or an embedding model

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This is one box in the "chunking strategies" layer described in [Phase3_Overall_report.md](Phase3_Overall_report.md). The dispatcher (`chunk_text`) can route `"token"` to `chunk_by_tokens`. This strategy imports only `make_chunk` and `log_done` from `base.py`. It does **not** use `patterns.py`, `split_plain_text` or `split_segments`, because it does not look at headings, tables or code. It is the right choice when the embedding model has a hard token limit and the text has no useful structure.

### What the strategy does to a document

```
 one Document (prose_lighthouse.md, 2 288 chars)
        |
        |  TokenTextSplitter(chunk_size=100, chunk_overlap=20)
        |  tiktoken encodes the text -> window of 100 tokens -> decode back to text
        v
 [ tokens   0 .. 99 ]            -> chunk 0
          [ tokens  80 .. 179 ]  -> chunk 1      (80 = 100 - 20 overlap)
                   [ tokens 160 .. 259 ] -> chunk 2
                            ...
                                    [ last, shorter window ] -> chunk 6 (38 tokens)
        |
        v
 make_chunk(parent, piece, "token", i, token_count=...)   one Document per window
```

---

## Expected Output

For `prose_lighthouse.md` (six paragraphs about a fictional lighthouse) with `chunk_size=100`, `chunk_overlap=20`, the strategy returns **7 chunks**. All numbers below come from a real run of the tests.

**Metadata of every chunk.** Only `chunk_index` and `token_count` change from chunk to chunk.

| Key | Value (chunk 0) | Type | Where it comes from |
|-----|-----------------|------|---------------------|
| `source` | `prose_lighthouse.md` | str | copied from the parent Document |
| `file_type` | `md` | str | copied from the parent Document |
| `content_type` | `text` | str | `make_chunk` default |
| `strategy` | `token` | str | `STRATEGY` constant |
| `chunk_index` | `0` … `6` | int | position of the window |
| `section` | `""` | str | `make_chunk` default (this strategy does not know sections) |
| `language` | `""` | str | `make_chunk` default |
| `token_count` | `100` (the last chunk: `38`) | int | `len(encoding.encode(piece))` |

All values are `str` or `int`, so `is_chroma_safe(metadata)` is true.

**The chunks (default `gpt2` encoding).**

| chunk | chars | `token_count` | starts with | ends with |
|-------|-------|---------------|-------------|-----------|
| 0 | 417 | 100 | `# The Keeper's Log of Saltmarrow Lighthouse` | `…The original lamp burned colza` |
| 1 | 449 | 100 | ` can recognise it in daylight…` | `…producing the light's signature` |
| 2 | 475 | 100 | ` still turns on a bath of mercury…` | `…The keeper` |
| 3 | 442 | 100 | ` a gale so strong that the spray…` | `…his daughter Lene` |
| 4 | 452 | 100 | ` the fog cannon every five minutes…` | `…left the island in May` |
| 5 | 446 | 100 | ` seventy-two hours. The last resident keeper…` | `…when guides lead` |
| 6 | 183 | 38 | ` countries. The tower itself opens…` | `…to the lantern gallery.` |

**Chunk 0, verbatim** (stops in the middle of a sentence):

```
# The Keeper's Log of Saltmarrow Lighthouse

Saltmarrow Lighthouse stands on a basalt shelf at the northern tip of Wrenhold Isle. It was first lit on 9 October 1871 by keeper Agnes Thorvald, who kept the lamp burning for thirty-one winters. The tower is forty-two metres tall and painted in three red bands so that fishing crews can recognise it in daylight from the Cormorant channel.

The original lamp burned colza
```

```json
{"chunk_index": 0, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 100}
```

**Chunk 1, verbatim** (starts mid-sentence, with a leading space, and repeats the last 20 tokens of chunk 0):

```
 can recognise it in daylight from the Cormorant channel.

The original lamp burned colza oil and needed trimming every four hours. In 1912 it was replaced by a pressurised paraffin burner, and in 1958 by an electric lamp of 2,000 watts. The great Fresnel lens, ground in Paris by the workshop of Henri Lepaute, was never replaced. It still turns on a bath of mercury, completing one rotation every twenty seconds and producing the light's signature
```

```json
{"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 100}
```

The text ` can recognise it in daylight from the Cormorant channel.\n\nThe original lamp burned colza` is the overlap. It is the end of chunk 0 and the start of chunk 1.

**Chunk 2** (475 chars) starts ` still turns on a bath of mercury, completing one rotation…` and ends `…the glass. The keeper`. Chunks 3, 4 and 5 follow the same pattern: each begins with the last 20 tokens of the one before and ends mid-sentence (`…his daughter Lene`, `…left the island in May`, `…when guides lead`).

**Chunk 6, verbatim** (the last window is shorter, so it ends at the end of the text):

```
 countries. The tower itself opens to the public on the first Sunday of every month, when guides lead groups of twelve up the one hundred and sixty-four steps to the lantern gallery.
```

```json
{"chunk_index": 6, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "prose_lighthouse.md", "strategy": "token", "token_count": 38}
```

### gpt2 (default) compared with cl100k_base

Same file, same `chunk_size=100`, `chunk_overlap=20`. Only the tokenizer changes.

| Encoding | chunks | `token_count` list | where chunk 0 stops | where chunk 1 starts |
|----------|--------|--------------------|---------------------|----------------------|
| `gpt2` (default) | 7 | `[100, 100, 100, 100, 100, 100, 38]` | `…The original lamp burned colza` | ` can recognise it in daylight…` |
| `cl100k_base` | 7 | `[100, 100, 100, 100, 100, 100, 36]` | `…The original lamp burned colza oil and needed` | ` recognise it in daylight…` |

What this tells us:

- The two encodings count the same text differently. The **last chunk has 38 tokens in `gpt2` and 36 in `cl100k_base`**. `cl100k_base` packs the same words into slightly fewer tokens, so each of its 100-token windows reaches a few characters further (chunk 0 is 432 chars, against 417)
- With only 518 `gpt2` tokens in the file, the difference shows up as 2 tokens. On a long document the gap grows to roughly 10 percent
- `cl100k_base` is the tokenizer family of OpenAI-style embedding models such as `text-embedding-3-small`. If the limit that matters is the embedding model's, `cl100k_base` gives a more faithful count. `gpt2` is the course default and the default here

**Log line** (emitted by `log_done`):

```
INFO ai.chunking event=chunk.done strategy=token input_docs=1 chunks=7
```

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of `Document` objects to cut |
| `chunk_size` | `100` | maximum tokens in one chunk |
| `chunk_overlap` | `20` | tokens repeated between two neighbours |
| `encoding_name` | `None` | `None` means `gpt2`. A name such as `"cl100k_base"` selects another tiktoken encoding |

**Edge cases:**

| Input | Output |
|-------|--------|
| Text shorter than `chunk_size` | one chunk, `token_count` equal to the real length (`"hello world"` gives one chunk of 2 tokens) |
| Empty `page_content` | no chunks for that Document |
| `encoding_name="no_such_encoding"` | `ValueError` (raised by the splitter before any chunk is made) |
| Several input Documents | each is cut on its own. `chunk_index` restarts at 0 for each parent |
| Parent metadata with extra keys | copied into every chunk |

---

## Limitations

- **Cuts ignore meaning.** Chunks begin and end mid-sentence (see the table above). A reader of one chunk may miss the subject of a sentence. The 20-token overlap softens this but does not remove it
- **Cuts ignore structure.** Headings, tables and code fences are split like plain text. For structured files use the [section](Phase3_2_Section_report.md), [table](Phase3_2_Table_Text_report.md) or [code](Phase3_2_Code_Language_report.md) strategies
- **A token is not a word.** A chunk can end inside a word, because a rare word is several tokens. The decode step handles this, but the cut can fall between pieces
- **Leading spaces.** A chunk often starts with a space (` can recognise…`). The text is not trimmed, so `page_content` is exactly what the decoder returned
- **`section` and `language` are empty.** The strategy does not know them
- **Counts depend on the encoding.** A `token_count` of 100 under `gpt2` is not 100 under another model. Choose `encoding_name` to match the model that will read the chunk
- **Only tiktoken encodings.** `model_name=` on the splitter is not used; the course does not teach it
- **First run needs the network.** tiktoken downloads the vocabulary file once. After that the cache folder serves it (see Implementation, step 1)
- **Windows CRLF.** The test helper reads the asset with `read_text(encoding="utf-8")`, which turns `\r\n` into `\n`. A file with CRLF line endings would show different character counts if read as bytes

---

## Detailed Design

### 1. Test

#### Testing strategy

* The tests use one mock file, `AI/tests/test-assets/p3-chunking/prose_lighthouse.md`. It is plain prose with no table or code, so only the token window decides where the cuts fall.
* No fake is needed. The strategy has no network call once the tiktoken cache exists.
* The overlap is proved with tiktoken itself. The test encodes two neighbouring chunks and checks that the last 20 tokens of the first equal the first 20 tokens of the second.
* The exact `token_count` lists are asserted, so a change of tokenizer is caught at once.

#### What the tests exercise

`AI/tests/test-scripts/test_chunk_tokens.py` has **4 tests**.

| Test | Behaviour exercised |
|------|---------------------|
| `test_token_chunks_have_fixed_token_size_and_overlap` | default `gpt2`: 7 chunks, counts `[100,100,100,100,100,100,38]`, 20-token overlap between neighbours, `strategy == "token"`, metadata is Chroma-safe, the `chunk.done` log line |
| `test_token_chunks_with_cl100k_base_encoding` | `encoding_name="cl100k_base"`: 7 chunks, counts `[100,100,100,100,100,100,36]`, same overlap proof with the `cl100k_base` encoding |
| `test_token_chunks_invalid_encoding_name_raises` | an unknown encoding name raises `ValueError` |
| `test_dispatcher_passes_encoding_name` | `chunk_text(text, "token", chunk_size=100, encoding_name="cl100k_base")` reaches `chunk_by_tokens` and returns chunks |

#### How to run

Run from the `AI-Harness` folder in PowerShell:

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_tokens.py -s -v
```

- `-v` prints one line per test with PASSED or FAILED
- `-s` switches off output capture, so the `print(format_chunks(chunks))` calls show every chunk: a header line `--- chunk N | text | <chars> chars`, the chunk text, and a `metadata:` line with the JSON metadata. The cl100k test also prints `cl100k chunks: 7 [100, 100, 100, 100, 100, 100, 36]`, and the dispatcher test prints `7`

To run the token tests together with the semantic tests, add the second file:

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_tokens.py AI/tests/test-scripts/test_chunk_semantic.py -s -v
```

**Real result:** the four token tests pass. Run together with the semantic file, the output ends `6 passed, 1 deselected, 2 warnings`. The one deselected test is the live semantic test (see [Phase3_2_Semantic_report.md](Phase3_2_Semantic_report.md)). The two warnings are library deprecation notices, not failures.

### 2. Implementation

The whole strategy is one function in `AI/ai_service/chunking/tokens.py`.

```python
STRATEGY = "token"
TOKENIZER_MODEL = "gpt2"   # TokenTextSplitter's default tiktoken encoding

def chunk_by_tokens(documents, chunk_size=100, chunk_overlap=20, encoding_name=None):
```

**Step 1 — The tiktoken cache folder is set before the first use.**
`tokens.py` does not set it. `ai_service/config.py` does, when it is imported:

```python
os.environ["TIKTOKEN_CACHE_DIR"] = str(_path("TIKTOKEN_CACHE_DIR", "AI/data/tiktoken"))
```

tiktoken downloads each encoding's vocabulary file the first time it is used, and stores it in the folder named by `TIKTOKEN_CACHE_DIR`. By default it would use a temp folder. The project points it at `AI/data/tiktoken` (git-ignored, see `.env.example`). Once the file is there, no network is needed.

`_path` turns a relative value into an absolute one under `AI-Harness/`. This matters because tiktoken reads the variable itself and would resolve a relative path against the current working directory, which changes between a test run and a server run.

**Step 2 — Choose the splitter and the matching encoding.**

```python
if encoding_name is None:
    splitter = TokenTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    encoding = tiktoken.encoding_for_model(TOKENIZER_MODEL)
else:
    splitter = TokenTextSplitter(encoding_name=encoding_name, chunk_size=chunk_size,
                                 chunk_overlap=chunk_overlap)
    encoding = tiktoken.get_encoding(encoding_name)
```

> **Main API call — `TokenTextSplitter(chunk_size, chunk_overlap, encoding_name=...)`**
> - **Arguments:** `chunk_size` (max tokens), `chunk_overlap` (shared tokens), and optionally `encoding_name`. Without `encoding_name` it loads the `gpt2` encoding.
> - **Returns:** a splitter object. Its `split_text(str)` returns a `list[str]`.
> - **Course source:** *graph-rag-with-langchain.md §1.2* (`TokenTextSplitter(chunk_size=100, chunk_overlap=20)`). `encoding_name` is the one untaught argument, added by TASK-M1-P3-13 and used only when the caller asks for it.

> **Main API call — `tiktoken.encoding_for_model("gpt2")` / `tiktoken.get_encoding(name)`**
> - **Arguments:** a model name, or an encoding name.
> - **Returns:** an `Encoding` object with `.encode(text) -> list[int]`.
> - **Course source:** *curriculum-reference §2* (`tiktoken.encoding_for_model()`).

Why two branches: the counter must use the **same** encoding as the splitter. For the default path, `encoding_for_model("gpt2")` is the same encoding `TokenTextSplitter()` loads. For a named encoding, `get_encoding(name)` is used for both. An unknown name makes the splitter raise `ValueError` here.

**Step 3 — Split each document.**

```python
chunks = []
for doc in documents:
    for i, piece in enumerate(splitter.split_text(doc.page_content)):
        chunks.append(make_chunk(doc, piece, STRATEGY, i, token_count=len(encoding.encode(piece))))
```

> **Main API call — `splitter.split_text(doc.page_content)`**
> - **Argument:** the text of one Document.
> - **Returns:** a list of strings. Each is the decoded text of one token window. Windows advance by `chunk_size - chunk_overlap` tokens.
> - **Course source:** *rag-with-langchain.md §1.3* (`split_text`).

Inside, the splitter encodes the whole text once, slides the window over the token list, and decodes each window back to text. That is why a cut can fall in the middle of a word and why a chunk may start with a space.

**Step 4 — Count tokens for the metadata.**
`len(encoding.encode(piece))` counts the tokens of the decoded chunk. It is passed to `make_chunk` as `token_count`, which stores it as an extra metadata key. For most chunks it is exactly `chunk_size` (100). The last chunk is shorter (38 under `gpt2`).

**Step 5 — Build the chunk and log.**
`make_chunk` copies the parent metadata and adds `content_type`, `strategy`, `chunk_index`, `section`, `language` and `token_count`. `log_done` writes `event=chunk.done strategy=token input_docs=… chunks=…` and returns the list.

---

## Code Breakdown

| Symbol | File | Role |
|--------|------|------|
| `STRATEGY` | `tokens.py` | the strategy name written to metadata: `"token"` |
| `TOKENIZER_MODEL` | `tokens.py` | `"gpt2"`, the default encoding; also imported by the test |
| `chunk_by_tokens(documents, chunk_size=100, chunk_overlap=20, encoding_name=None)` | `tokens.py` | cut each Document into token windows |
| `TIKTOKEN_CACHE_DIR` setting | `config.py` | folder for the cached tiktoken vocabulary |
| `make_chunk`, `log_done` | `base.py` | build the chunk Document and log the result (see [overall report](Phase3_Overall_report.md)) |

**Design rules enforced:**

- The splitter and the counter always use the same encoding
- The default path stays the course default (`gpt2`). The new argument is opt-in
- Metadata values are only `str`, `int`, `float` or `bool`
- Parent metadata is copied, never changed
- The function has no network call except tiktoken's one-time download

---

## Test Coverage

| Area | Test |
|------|------|
| Default `gpt2`: size, overlap, metadata, log | `test_token_chunks_have_fixed_token_size_and_overlap` |
| `cl100k_base`: size, overlap, metadata | `test_token_chunks_with_cl100k_base_encoding` |
| Invalid encoding name | `test_token_chunks_invalid_encoding_name_raises` |
| Dispatcher passes `encoding_name` | `test_dispatcher_passes_encoding_name` |

**Total: 4 tests.**

**Not tested:**

- Several Documents in one call
- An empty `page_content`
- Text shorter than `chunk_size`
- Other chunk sizes or overlaps than 100/20
- Running with an empty tiktoken cache (needs the network)

**Run command:**

```powershell
.venv\Scripts\python -m pytest AI/tests/test-scripts/test_chunk_tokens.py -s -v
```

**Result:** 4 passed (6 passed and 1 deselected when run together with the semantic file).

---

## Integration with Other Phases

| Direction | What |
|-----------|------|
| Input | `Document` objects from the Phase 2 parsers ([Phase2_Overall_report.md](Phase2_Overall_report.md)) or a plain string through the dispatcher |
| Uses | `make_chunk`, `log_done` from `base.py` ([Phase3_Overall_report.md](Phase3_Overall_report.md)); `TIKTOKEN_CACHE_DIR` from `config.py` |
| Consumers | the dispatcher (`"token"`), the composite strategy ([Phase3_3_Composite_Code_Mixed_report.md](Phase3_3_Composite_Code_Mixed_report.md)) if configured to use it, and the chunk endpoint ([Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)), where `chunk_size`, `chunk_overlap` and `encoding_name` can be sent in `params` |
| Later phases | the embedding step stores each chunk with its metadata in Chroma. `token_count` is useful to check a chunk against an embedding model's limit |

---

## Commits

| Task | Commit | Files created or changed |
|------|--------|--------------------------|
| TASK-M1-P3-07 | `23c0b30` | `AI/ai_service/chunking/tokens.py`, `AI/tests/test-scripts/test_chunk_tokens.py`, `AI/tests/test-assets/p3-chunking/prose_lighthouse.md` |
| TASK-M1-P3-13 | `44ffad5` | `tokens.py` (optional `encoding_name`), `test_chunk_tokens.py` (cl100k, invalid name and dispatcher tests), dispatcher pass-through |

---

## Objectives Achieved

✅ Chunks have a fixed token size (100) with a 20-token overlap, proved by encoding neighbouring chunks
✅ `token_count` is stored in metadata and uses the same encoding as the splitter
✅ The course default (`gpt2`) is kept; `cl100k_base` is available on request
✅ Real numbers recorded: 7 chunks both ways, last chunk 38 tokens (`gpt2`) against 36 (`cl100k_base`)
✅ Metadata is Chroma-safe
✅ The tiktoken cache folder is fixed in `config.py`, so the strategy can run offline after the first download
✅ No LLM or embedding key is needed

**Key principles:**
- Match the counter to the splitter
- Take the course default first; add options only on request
- Say plainly that token cuts ignore meaning

## Summary

`chunk_by_tokens` wraps `TokenTextSplitter` and tiktoken. It gives chunks of an exact token size with overlap, and it records the token count in metadata. On the lighthouse text it makes 7 chunks under both `gpt2` and `cl100k_base`; only the last chunk differs (38 against 36 tokens). Cuts often land mid-sentence, so this strategy suits unstructured text with a hard model limit. Structured files should use a strategy that respects headings, tables or code. The 4 tests pass and need no network or key once the tiktoken cache is filled.
