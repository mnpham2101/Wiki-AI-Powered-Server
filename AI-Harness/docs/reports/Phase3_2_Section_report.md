# Phase 3.2 — Section Chunking Implementation Report

## Introduction

This report covers the strategy that cuts a markdown document at its headings and records the heading of each chunk in metadata.

**Tasks Covered:**
- **TASK-M1-P3-04** — Section chunking: `chunk_by_section` (`ai_service/chunking/section.py`)

**Key Implementation Details:**
- The main tool is `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN, …)` from `langchain_text_splitters` (course source: the recursive splitting lesson, language-aware variant). It uses a separator list built for markdown: heading lines first (`\n#{1,6} `), then code fences, rules, blank lines, line breaks and spaces
- A heading starts a new chunk whenever the size limit allows. This is the opposite of the [Paragraph strategy](Phase3_2_Paragraph_report.md), which packs text and ignores headings
- It adds the **`section` metadata**: the heading line the chunk starts with, as found by `HEADING_RE` from `patterns.py`. When a chunk starts in the middle of a section, it inherits the last heading seen in the previous chunk
- Defaults are `chunk_size=1000` and `chunk_overlap=0`. Overlap is 0 so a heading is never repeated at the start of the next chunk
- It reuses `make_chunk` and `log_done` from the shared base, described in [Phase3_Overall_report.md](Phase3_Overall_report.md)

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This strategy is one box in the "strategies" layer of [Phase3_Overall_report.md](Phase3_Overall_report.md). The dispatcher (see [Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)) sends markdown here. It imports `make_chunk` and `log_done` from `base.py` and `HEADING_RE` from `patterns.py`.

What the strategy does to a document:

```
Document.page_content
   │   "# Title\n\nIntro…\n\n## Fees\n\nPara A…\n\n## Rules\n\nPara B…"
   ▼
RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN)
   │   try to cut at a heading line first, then deeper separators
   ▼
[piece 0] [piece 1] [piece 2] …
   ▼
for each piece:  HEADING_RE.match(piece)  → section = the heading it starts with
                 else section = last heading of the previous piece
   ▼
make_chunk(doc, piece, "recursive_section", i, section=section)
```

**Packing vs heading-aware.** The [Paragraph strategy](Phase3_2_Paragraph_report.md) cuts at blank lines only, so a heading is just a short paragraph. Here the heading line is the strongest cut point. Each section becomes its own chunk if it fits, and a long section is cut inside, with each part labelled by the same heading.

---

## Expected Output

Input: `sections_handbook.md` (1481 characters, five headings). Two sizes are shown, both real runs.

### A. `chunk_size=400` (default overlap 0): one chunk per section, **5 chunks**

Metadata of chunk 1 (all chunks have the same keys):

| Key | Value | Type |
|-----|-------|------|
| `source` | `sections_handbook.md` | str (from the parent) |
| `file_type` | `md` | str (from the parent) |
| `content_type` | `text` | str |
| `strategy` | `recursive_section` | str |
| `chunk_index` | `1` | int |
| `section` | `## Membership Fees` | str |
| `language` | `""` | str |

| `chunk_index` | `section` | Chars | Content |
|---------------|-----------|-------|---------|
| 0 | `# Lumen Bay Ferry Cooperative Handbook` | 184 | `# Lumen Bay Ferry Cooperative Handbook` + blank line + `The Lumen Bay Ferry Cooperative runs three island routes from Pier 3 every day. This edition was approved by the member council on 4 March 2026.` |
| 1 | `## Membership Fees` | 337 | `## Membership Fees` + `Adult members pay 48 tidecoins per quarter. Members under 18 or over 70 pay 19 tidecoins per quarter, due on the first Monday.` + blank line + `A member who pays late is charged a flat penalty of 6 tidecoins. After two late quarters in a row the boarding card is paused until the Pier 3 office clears the outstanding balance in full.` |
| 2 | `## Boarding Rules` | 329 | `## Boarding Rules` + `Boarding closes exactly 7 minutes before departure. Bicycles board first through the green ramp, then foot passengers.` + `Dogs are welcome on the open deck if they wear a harness. Cats, parrots and other small animals must travel in a closed carrier inside the warm cabin below deck during every single crossing.` |
| 3 | `## Lost Property` | 331 | `## Lost Property` + `Found items are logged by the deck officer and kept at the Pier 3 office for 30 days. Unclaimed umbrellas go to Saltmarrow school.` + `To reclaim an item, show your boarding card and describe the item, the route and the travel date. Phones and wallets are only released to their owner in person at the Pier 3 office.` |
| 4 | `## Storm Cancellations` | 291 | `## Storm Cancellations` + `When the harbour master raises the amber flag, the Cormorant route to Wrenhold Isle is cancelled first, with 90 minutes notice.` + `Tickets for cancelled crossings are refunded within 5 working days. Members may instead choose a free seat on the next available crossing.` |

Every chunk starts with its own heading, and that heading is its `section`. Metadata of chunk 1 as JSON:

```json
{"chunk_index": 1, "content_type": "text", "file_type": "md", "language": "", "section": "## Membership Fees", "source": "sections_handbook.md", "strategy": "recursive_section"}
```

### B. `chunk_size=200`: long sections are split, **9 chunks**

The same text, but a section no longer fits in one chunk. The second part of each section starts with body text, so it **inherits** the heading:

| `chunk_index` | `section` | Starts with |
|---------------|-----------|-------------|
| 0 | `# Lumen Bay Ferry Cooperative Handbook` | `# Lumen Bay Ferry Cooperative Handbook` |
| 1 | `## Membership Fees` | `## Membership Fees` |
| 2 | `## Membership Fees` (inherited) | `A member who pays late is charged…` |
| 3 | `## Boarding Rules` | `## Boarding Rules` |
| 4 | `## Boarding Rules` (inherited) | `Dogs are welcome on the open deck…` |
| 5 | `## Lost Property` | `## Lost Property` |
| 6 | `## Lost Property` (inherited) | `To reclaim an item, show your boarding card…` |
| 7 | `## Storm Cancellations` | `## Storm Cancellations` |
| 8 | `## Storm Cancellations` (inherited) | `Tickets for cancelled crossings are refunded…` |

The chunk texts are the same as in the [Paragraph report](Phase3_2_Paragraph_report.md) at this size. The difference is the `section` value, which is empty there.

### C. `chunk_size=600`: small sections merge, **4 chunks**

Chunk 0 (523 characters) holds the title, the intro and the whole "Membership Fees" section. Its `section` is `# Lumen Bay Ferry Cooperative Handbook`, the heading it **starts** with. The other three chunks are "Boarding Rules" (329), "Lost Property" (331) and "Storm Cancellations" (291).

**Log line:**

```
event=chunk.done strategy=recursive_section input_docs=1 chunks=5
```

(logger `ai.chunking`, level INFO; the count follows the run)

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of `Document` |
| `chunk_size` | `1000` | maximum characters per chunk |
| `chunk_overlap` | `0` | characters repeated between neighbours when a block is cut |

**Edge cases (from real runs):**

| Input | Output |
|-------|--------|
| Handbook with the defaults (1000 / 0) | 2 chunks of 854 and 624 characters, with `section` `# Lumen Bay Ferry Cooperative Handbook` and `## Lost Property` |
| Text before the first heading: `"Intro line without heading.\n\n## A\n\nBody a.\n\n## B…"`, `chunk_size=30` | the intro chunk has `section == ""`; the next chunk has `## A` |
| One long section under `## A` (about 800 characters, `chunk_size=200`) | 5 chunks, all with `section == "## A"` |
| Empty `page_content` | 0 chunks |
| A `# comment` line inside a code fence | taken as a heading (see Limitations) |

---

## Limitations

- **`section` is the heading the chunk starts with.** When small sections merge into one chunk (case C), the chunk holds several headings but is labelled with the first one. A retriever sees `# Lumen Bay Ferry Cooperative Handbook` for text that also covers "Membership Fees". Make `chunk_size` smaller if that matters
- **Inherited heading may be wrong.** A chunk that starts with body text gets the last heading of the **previous** chunk. This is right for a long section. It is only a guess if the splitter cut at an unusual place
- **No heading path.** `section` holds one line, for example `## Membership Fees`. It does not hold the parent `# …` title, so nested headings lose their trail
- **`HEADING_RE` is a text search.** It is `^#{1,6} [^\n]+` with the multiline flag. A `# comment` inside a fenced code block matches too. In a real run, for the text `` ```\n# not a heading\n```\n\ntext `` with `chunk_size=20`, the second chunk got `section="# not a heading"`
- **Markdown only.** A file with no `#` headings behaves like the paragraph strategy and every `section` is `""`. HTML and PDF text need their headings as markdown first
- **Size is counted in characters**, and `chunk_overlap=0` means a cut inside a long section does not repeat any text
- **Windows line endings.** Heading separators need `\n`. The tests read with `Path.read_text(encoding="utf-8")`, which turns `\r\n` into `\n`

---

## Detailed Design

### 1. Test

#### Testing strategy

* The tests use the real mock file `sections_handbook.md` from `AI/tests/test-assets/p3-chunking/`. The `Document` is built with `Path.read_text`. No parser and no fake are needed
* The same file is chunked at three sizes (400, 200, 600), so one asset proves three behaviours: one chunk per section, a long section split, and small sections merged
* The test names facts (`48 tidecoins`, `7 minutes`) and exact headings, so a wrong cut fails on content

#### What the tests exercise

| Test | Behaviour exercised |
|------|---------------------|
| `test_one_chunk_per_section` | `chunk_size=400` gives 5 chunks; `section` equals the five headings in order; each chunk starts with its section; `strategy` value; metadata is Chroma-safe; content facts; the `chunk.done` log line |
| `test_long_section_is_split_and_keeps_its_heading_in_metadata` | `chunk_size=200` gives 9 chunks; the second part of each section inherits the heading; chunk 2 starts with `A member who pays late` and has section `## Membership Fees` |
| `test_small_sections_merge_when_chunk_size_allows` | `chunk_size=600` gives 4 chunks; chunk 0 has the title as `section` and also contains `## Membership Fees` |

#### How to run

From the `AI-Harness` folder in PowerShell:

```powershell
.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_section.py -s -v
```

- `-v` prints one `PASSED` or `FAILED` line per test
- `-s` shows the printed chunks. For each chunk: `--- chunk <n> | text | <chars> chars`, the content, then a `metadata:` line with sorted JSON, so the `section` value is visible next to its text

Real result: `3 passed`. Run together with the paragraph tests the line is `5 passed in 0.20s`.

---

### 2. Implementation

The whole strategy is one function in `ai_service/chunking/section.py`.

#### Step 1. Build a markdown-aware splitter

```python
splitter = RecursiveCharacterTextSplitter.from_language(
    Language.MARKDOWN, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
```

> **Main API call.** `RecursiveCharacterTextSplitter.from_language(Language.MARKDOWN, chunk_size, chunk_overlap)`
> - **Arguments:** a `Language` enum value, the size limit and the overlap
> - **What it does:** loads a separator list made for markdown. The first separators are heading lines (`\n#{1,6} `), so a heading is the preferred cut point. Then come code fences, horizontal rules, blank lines, line breaks and spaces
> - **Returns:** a splitter. Its `split_text` keeps the heading line at the **start** of the piece that follows it
> - **Course source:** the recursive splitting lesson (language-specific splitters)

#### Step 2. Split each document

```python
for doc in documents:
    current = ""
    for i, piece in enumerate(splitter.split_text(doc.page_content)):
```

> **Main API call.** `splitter.split_text(text)` returns a list of strings, one per piece, in document order.

`current` holds the last heading seen. It is reset to `""` for each document, so a heading never leaks from one file into the next.

#### Step 3. Find the section of the piece

```python
starts_with = HEADING_RE.match(piece)
section = starts_with.group(0) if starts_with else current
```

`HEADING_RE.match(piece)` only looks at the very start of the piece. If the piece begins with a heading line, that line is the `section`. If not, the piece is the middle of a section and `section` is the heading carried over in `current`.

#### Step 4. Update the carried heading

```python
headings = HEADING_RE.findall(piece)
current = headings[-1] if headings else current
```

`findall` returns every heading line inside the piece (the regex has the multiline flag). The **last** one is what the next piece will inherit. This matters when one piece holds two sections: the next piece belongs to the second one.

#### Step 5. Wrap, log, return

```python
chunks.append(make_chunk(doc, piece, STRATEGY, i, section=section))
...
return log_done(STRATEGY, documents, chunks)
```

`make_chunk` copies the parent metadata and adds `content_type="text"`, `strategy="recursive_section"`, `chunk_index=i`, `section=section` and `language=""`. `log_done` writes the `chunk.done` line.

---

## Code Breakdown

| Symbol | File | Role |
|--------|------|------|
| `STRATEGY` | `section.py` | the string `"recursive_section"` stored in `metadata["strategy"]` |
| `chunk_by_section(documents, chunk_size=1000, chunk_overlap=0)` | `section.py` | splits every document at headings and sets `section` |
| `HEADING_RE` | `patterns.py` | `^#{1,6} [^\n]+`, multiline: one markdown heading line |
| `make_chunk` | `base.py` | builds the chunk `Document` |
| `log_done` | `base.py` | writes the `chunk.done` log line |

**Design rules enforced:**
- A chunk never starts in the middle of a heading line
- `section` is always a `str` (empty when no heading has been seen yet), so Chroma accepts it
- The carried heading is reset for each document
- The parent `Document` is never changed

## Test Coverage

| Test file | Tests |
|-----------|-------|
| `test_chunk_section.py` | 3 |
| **Total** | **3** |

**Not tested:**
- Text before the first heading (seen only in a manual run: `section == ""`)
- A heading inside a code fence
- A document with no headings
- Two documents in one call (the reset of `current`)
- Empty `page_content` and CRLF input

```powershell
.venv\Scripts\python -m pytest AI\tests\test-scripts\test_chunk_section.py -s -v
```

Result: `3 passed`.

## Integration with Other Phases

| Direction | Detail |
|-----------|--------|
| Input | markdown `Document`s from the Phase 2 [Markdown parser](Phase2_2_Markdown_Parser_report.md), whose `page_content` is the raw markdown |
| Output | chunk `Document`s with `section` set. Phase 4 stores them in Chroma, and the `section` value can be shown as a source label |
| Called by | the dispatcher ([Phase3_4_Exposure_report.md](Phase3_4_Exposure_report.md)) and the `POST /ai/chunk` endpoint |
| Related | [Phase3_2_Paragraph_report.md](Phase3_2_Paragraph_report.md) (packing, no headings); [Phase3_Overall_report.md](Phase3_Overall_report.md) |

## Commits

| Task | Commit | Files created |
|------|--------|---------------|
| TASK-M1-P3-04 | `24afcd5` | `AI/ai_service/chunking/section.py`, `AI/tests/test-scripts/test_chunk_section.py` (uses the asset `AI/tests/test-assets/p3-chunking/sections_handbook.md`) |

## Objectives Achieved

✅ A heading starts a new chunk whenever the size limit allows
✅ Every chunk carries a `section`, including the second part of a long section
✅ No text is repeated between chunks (`chunk_overlap=0`)
✅ Same asset, three sizes, three behaviours proved by tests
✅ Shared metadata is Chroma-safe and one `chunk.done` log line is written per call

**Key principles:**
- Let the library split, and add only the small piece it cannot do (the `section` label)
- Carry state (the last heading) per document, never across documents
- State the limits honestly: `section` is the start heading, not a full path

## Summary

`chunk_by_section` uses the markdown separators of `RecursiveCharacterTextSplitter` so that headings drive the cut, then labels each chunk with its heading through `HEADING_RE`. Compared with the [Paragraph strategy](Phase3_2_Paragraph_report.md), which packs text up to the size limit and leaves `section` empty, this strategy keeps sections together and tells the retriever where each chunk came from. Choose it for structured markdown such as handbooks and guides.
