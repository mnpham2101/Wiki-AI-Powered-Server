# Phase 3.2 — Paragraph Chunking Implementation Report

## Introduction

This report covers the strategy that cuts text at paragraph boundaries and packs paragraphs up to a size limit.

**Tasks Covered:**
- **TASK-M1-P3-03** — Paragraph chunking: `chunk_by_paragraph` (`ai_service/chunking/paragraph.py`)

**Key Implementation Details:**
- It takes a list of `Document`s and returns a list of chunk `Document`s. Each chunk keeps the parent metadata and adds `strategy`, `chunk_index`, `content_type`, `section` and `language`
- The main tool is `RecursiveCharacterTextSplitter` from `langchain_text_splitters` (course source: the recursive splitting lesson). Its default separator list is `["\n\n", "\n", " ", ""]`: it tries a blank line first, then a line break, then a space, then single characters
- It **packs**: neighbouring paragraphs are glued together while they fit in `chunk_size`. It does not look at headings at all. The heading-aware sibling is the [Section strategy](Phase3_2_Section_report.md)
- Defaults are `chunk_size=1000` and `chunk_overlap=200`. Chunk indexes restart at 0 for each input document
- `section` is always `""` here. Only the section strategy fills it
- It reuses `make_chunk` and `log_done` from the shared base, described in [Phase3_Overall_report.md](Phase3_Overall_report.md)

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This strategy is one box in the "strategies" layer of [Phase3_Overall_report.md](Phase3_Overall_report.md). The dispatcher (see [Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)) sends plain text and markdown here. It imports `make_chunk` and `log_done` from `base.py`. It does not import `patterns.py`, because it never looks for a marker in the text.

What the strategy does to a document:

```
Document.page_content
   │   "# Title\n\nIntro…\n\n## Fees\n\nPara A…\n\nPara B…"
   ▼
RecursiveCharacterTextSplitter(chunk_size, chunk_overlap)
   │   cut at "\n\n"  →  glue neighbours while len ≤ chunk_size
   │   a paragraph longer than chunk_size is cut again at "\n", then " "
   ▼
[piece 0] [piece 1] [piece 2] …
   ▼
make_chunk(doc, piece, "recursive_paragraph", i)   → Document + metadata
```

**Packing vs heading-aware.** This strategy treats a heading as an ordinary short paragraph. With a small `chunk_size` the heading is glued to the paragraph after it, but only because they fit together. With a large `chunk_size` it is glued to whatever comes before it. The [Section strategy](Phase3_2_Section_report.md) uses the same splitter class with markdown separators, so a heading always starts a new chunk when it can.

---

## Expected Output

Input: `sections_handbook.md` (1481 characters, five headings, a few short paragraphs). Called with `chunk_size=200, chunk_overlap=0`, the call used by the test. The result is **9 chunks**.

Every chunk has the same metadata keys. Only `chunk_index` and the content change. The values below come from a real run.

**Metadata of chunk 0 (all nine look the same except `chunk_index`):**

| Key | Value | Type |
|-----|-------|------|
| `source` | `sections_handbook.md` | str (from the parent) |
| `file_type` | `md` | str (from the parent) |
| `content_type` | `text` | str |
| `strategy` | `recursive_paragraph` | str |
| `chunk_index` | `0` … `8` | int |
| `section` | `""` | str |
| `language` | `""` | str |

**Content of every chunk** (verbatim; the number is the length in characters):

| `chunk_index` | Chars | Content |
|---------------|-------|---------|
| 0 | 184 | `# Lumen Bay Ferry Cooperative Handbook` + blank line + `The Lumen Bay Ferry Cooperative runs three island routes from Pier 3 every day. This edition was approved by the member council on 4 March 2026.` |
| 1 | 146 | `## Membership Fees` + blank line + `Adult members pay 48 tidecoins per quarter. Members under 18 or over 70 pay 19 tidecoins per quarter, due on the first Monday.` |
| 2 | 189 | `A member who pays late is charged a flat penalty of 6 tidecoins. After two late quarters in a row the boarding card is paused until the Pier 3 office clears the outstanding balance in full.` |
| 3 | 137 | `## Boarding Rules` + blank line + `Boarding closes exactly 7 minutes before departure. Bicycles board first through the green ramp, then foot passengers.` |
| 4 | 190 | `Dogs are welcome on the open deck if they wear a harness. Cats, parrots and other small animals must travel in a closed carrier inside the warm cabin below deck during every single crossing.` |
| 5 | 148 | `## Lost Property` + blank line + `Found items are logged by the deck officer and kept at the Pier 3 office for 30 days. Unclaimed umbrellas go to Saltmarrow school.` |
| 6 | 181 | `To reclaim an item, show your boarding card and describe the item, the route and the travel date. Phones and wallets are only released to their owner in person at the Pier 3 office.` |
| 7 | 151 | `## Storm Cancellations` + blank line + `When the harbour master raises the amber flag, the Cormorant route to Wrenhold Isle is cancelled first, with 90 minutes notice.` |
| 8 | 138 | `Tickets for cancelled crossings are refunded within 5 working days. Members may instead choose a free seat on the next available crossing.` |

Notice that two paragraphs never share a chunk when together they exceed 200 characters, and that no paragraph is cut in the middle. A heading is glued to the paragraph after it because the pair fits.

**Full metadata of chunk 1 as JSON:**

```json
{"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "", "source": "sections_handbook.md", "strategy": "recursive_paragraph"}
```

**Log line:**

```
event=chunk.done strategy=recursive_paragraph input_docs=1 chunks=9
```

(logger `ai.chunking`, level INFO)

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of `Document` |
| `chunk_size` | `1000` | maximum characters per chunk |
| `chunk_overlap` | `200` | characters repeated at the start of the next chunk when a long paragraph is cut |

**Edge cases (from real runs):**

| Input | Output |
|-------|--------|
| `sections_handbook.md` with the defaults (1000 / 200) | 2 chunks of 872 and 624 characters, both with `section == ""` |
| `sections_handbook.md`, `chunk_size=200, chunk_overlap=50` | 9 chunks (no overlap seen, because no single paragraph is longer than 200) |
| Empty `page_content` | 0 chunks (and the log line shows `chunks=0`) |
| Two documents `a.md` (2 paragraphs) and `b.md` (1 paragraph), `chunk_size=12` | indexes `a.md` 0, `a.md` 1, `b.md` 0: the counter restarts per document |
| A paragraph longer than `chunk_size` | cut at `"\n"`, then at spaces, then at single characters |

---

## Limitations

- **Headings do not guide the cut.** A heading can end up at the tail of a chunk, away from the body it introduces, when `chunk_size` is large. With the defaults on the handbook, only two chunks are made and the "Membership Fees" heading sits in the middle of the first one
- **`section` stays empty.** A retriever cannot tell from metadata which part of the document a chunk came from. Use the [Section strategy](Phase3_2_Section_report.md) for that
- **Size is counted in characters, not tokens.** 1000 characters is a rough guide to the embedding model's limit. For a token budget use the [Token strategy](Phase3_2_Token_report.md)
- **Overlap only appears when a long block is cut.** Whole paragraphs that fit are packed without repeating text, even with `chunk_overlap=200`
- **Code fences, tables and images are not special.** A blank line inside a fenced code block is treated as a paragraph break. Use the [Text/Image](Phase3_2_Text_Image_report.md), [Table/Text](Phase3_2_Table_Text_report.md) or [Code Language](Phase3_2_Code_Language_report.md) strategies for those
- **Windows line endings.** A file read with raw bytes can hold `\r\n`, so `"\n\n"` would not match. The tests read with `Path.read_text(encoding="utf-8")`, which turns `\r\n` into `\n`

---

## Detailed Design

### 1. Test

#### Testing strategy

* The tests use the real mock file `sections_handbook.md` from `AI/tests/test-assets/p3-chunking/`. The `Document` is built directly with `Path.read_text`, so no parser and no fake are needed
* `chunk_size=200` is small on purpose: it makes the handbook split into nine chunks, so we can check where each paragraph lands
* The test checks that **every paragraph appears in exactly one chunk**, which proves nothing is cut in the middle and nothing is repeated
* It also checks facts: chunk 1 starts with the "Membership Fees" heading and its first sentence, chunk 2 starts with the late-payment sentence

#### What the tests exercise

| Test | Behaviour exercised |
|------|---------------------|
| `test_paragraph_chunks_keep_every_paragraph_whole` | 9 chunks; each non-heading paragraph is in exactly one chunk; content of chunks 1 and 2; `chunk_index` is `0..8`; `strategy`, `content_type`, `source` values; length ≤ 200; metadata is Chroma-safe; the `chunk.done` log line |
| `test_chunk_index_restarts_for_each_document` | two documents; `chunk_index` restarts at 0 for the second one; `source` is kept per document |

#### How to run

From the `AI-Harness` folder in PowerShell:

```powershell
.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_paragraph.py -s -v
```

- `-v` prints one `PASSED` or `FAILED` line per test
- `-s` lets the test's `print(format_chunks(chunks))` show. For each chunk it prints a line `--- chunk <n> | text | <chars> chars`, then the content, then a `metadata:` line with the sorted JSON. This is how the Expected Output above was checked

Real result: `2 passed`. Run together with the section tests the line is `5 passed in 0.20s`.

---

### 2. Implementation

The whole strategy is one function in `ai_service/chunking/paragraph.py`.

#### Step 1. Build the splitter

```python
splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
```

> **Main API call.** `RecursiveCharacterTextSplitter(chunk_size, chunk_overlap)`
> - **Arguments:** `chunk_size` is the maximum length of a piece. `chunk_overlap` is how many characters are repeated between neighbours when a block is cut. The separator list is left at the default `["\n\n", "\n", " ", ""]`
> - **Why the default:** the first separator is a blank line, which is exactly a paragraph boundary
> - **Returns:** a splitter object. It is built once and reused for every document
> - **Course source:** the recursive character splitting lesson

#### Step 2. Walk the documents

```python
for doc in documents:
    for i, piece in enumerate(splitter.split_text(doc.page_content)):
```

> **Main API call.** `splitter.split_text(text)`
> - **Arguments:** one string
> - **Returns:** a list of strings. The splitter cuts at `"\n\n"`, then glues neighbours while they fit in `chunk_size`. A piece that is still too long is cut again with the next separator
> - **Why `enumerate`:** `i` becomes `chunk_index`. It starts at 0 for each document, because the `enumerate` is inside the document loop

#### Step 3. Wrap each piece as a chunk

```python
chunks.append(make_chunk(doc, piece, STRATEGY, i))
```

`make_chunk` (in `base.py`) copies the parent metadata, then adds `content_type="text"`, `strategy="recursive_paragraph"`, `chunk_index=i`, `section=""` and `language=""`. The parent `Document` is not changed.

#### Step 4. Log and return

```python
return log_done(STRATEGY, documents, chunks)
```

`log_done` writes one `event=chunk.done` line and returns the list unchanged.

---

## Code Breakdown

| Symbol | File | Role |
|--------|------|------|
| `STRATEGY` | `paragraph.py` | the string `"recursive_paragraph"` stored in `metadata["strategy"]` |
| `chunk_by_paragraph(documents, chunk_size=1000, chunk_overlap=200)` | `paragraph.py` | splits every document and returns the chunk list |
| `make_chunk` | `base.py` | builds the chunk `Document` with the shared metadata |
| `log_done` | `base.py` | writes the `chunk.done` log line |

**Design rules enforced:**
- One input document gives zero or more chunks, never more than `chunk_size` characters each (shown by the test)
- The parent `Document` is never changed
- Metadata holds only `str`, `int`, `float` or `bool`, so Chroma accepts it
- No file is read and no parser is called: the function only receives `Document`s

## Test Coverage

| Test file | Tests |
|-----------|-------|
| `test_chunk_paragraph.py` | 2 |
| **Total** | **2** |

**Not tested:**
- Default `chunk_size=1000` and `chunk_overlap=200` (only seen in a manual run: 2 chunks)
- A paragraph longer than `chunk_size`, so the overlap is not asserted
- Empty `page_content`
- CRLF input

```powershell
.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_paragraph.py -s -v
```

Result: `2 passed`.

## Integration with Other Phases

| Direction | Detail |
|-----------|--------|
| Input | `Document`s from Phase 2 parsers (`page_content` text, `source` and `file_type` metadata) |
| Output | chunk `Document`s with the Phase 3 metadata. Phase 4 embeds them into Chroma |
| Called by | the dispatcher ([Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)) and the `POST /ai/chunk` endpoint |
| Related | [Phase3_2_Section_report.md](Phase3_2_Section_report.md) (heading-aware); [Phase3_2_Token_report.md](Phase3_2_Token_report.md) (size in tokens); [Phase3_Overall_report.md](Phase3_Overall_report.md) |

## Commits

| Task | Commit | Files created |
|------|--------|---------------|
| TASK-M1-P3-03 | `4af1a5d` | `AI/ai_service/chunking/paragraph.py`, `AI/tests/test-scripts/test_chunk_paragraph.py` (uses the asset `AI/tests/test-assets/p3-chunking/sections_handbook.md`) |

## Objectives Achieved

✅ Paragraphs are packed up to `chunk_size` and never cut in the middle (when they fit)
✅ Every chunk carries the shared metadata, Chroma-safe
✅ `chunk_index` restarts for every document
✅ One `chunk.done` log line per call
✅ Tests run against a real mock file with `-s` output that shows the chunks

**Key principles:**
- Use one well-known splitter and keep the wrapper thin
- Put shared work in the base module, not in each strategy
- Show real output in the tests so a reader can see what a chunk looks like

## Summary

`chunk_by_paragraph` is the plain packing strategy. It lets `RecursiveCharacterTextSplitter` cut at blank lines and glue neighbours up to `chunk_size`. It is simple and fast, but it ignores headings, so `section` is empty. Choose it for flat prose. Choose the [Section strategy](Phase3_2_Section_report.md) when the document has headings and the reader needs to know where a chunk came from.
