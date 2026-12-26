# Phase 3.2 — Table and Text Chunking Implementation Report

## Introduction

This report covers the strategy that cuts a document into **table chunks** and **text chunks**:

**Tasks Covered:**
- **TASK-M1-P3-06** — Tables chunked separately from text: `chunk_tables_and_text`, `table_fields` (`ai_service/chunking/table_text.py`)

**Key Implementation Details:**
- Every markdown **pipe table** and every HTML `<table>…</table>` becomes **exactly one chunk** with `content_type="table"`. A table is never split, so its rows always stay with their header
- The table chunk adds three metadata keys: `table_format` (`pipe` or `html`), `table_columns` (the header names as a **JSON string**) and `table_rows` (the data-row count, an `int`)
- Tables are found with one standard library `re` pattern, `TABLE_RE`, that has two branches (pipe and html). Header cells of an HTML table are read with `HTML_CELL_RE`. The columns list is written with `json.dumps` because Chroma metadata cannot hold lists
- Prose between tables is split with LangChain `RecursiveCharacterTextSplitter`, called through the shared `split_plain_text` helper (course source: LangChain text splitters)

## High-Level Architecture

### Where this strategy sits in Phase 3

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This strategy is one box in the "3.2 strategies" layer of the architecture described in [Phase3_Overall_report.md](Phase3_Overall_report.md). It takes the parsed `Document` list from Phase 2 and returns a list of chunks. It imports `make_chunk`, `split_plain_text`, `split_segments` and `log_done` from `base.py`, and `TABLE_RE` and `HTML_CELL_RE` from `patterns.py`. It has the same shape as the [text and image strategy](Phase3_2_Text_Image_report.md); only the pattern and the extra metadata differ.

### What the strategy does to a document

```
prose paragraph 1
| Service | Price | Duration |        ← TABLE_RE "pipe" branch → table chunk
|---|---|---|                           (header, separator, data rows, kept together)
| Puncture repair | 12 | 20 min |
prose paragraph 2
<table><tr><th>Day</th>…</table>       ← TABLE_RE "html" branch → table chunk
prose paragraph 3

prose  → split_plain_text() → text chunk(s)
```

---

## Expected Output

### A. Markdown pipe tables

Input: `tables_workshop.md` (one Document, `metadata = {"source": "tables_workshop.md", "file_type": "md"}`), run with `chunk_size=300, chunk_overlap=0`. The result is **5 chunks**: text, table, text, table, text.

Every chunk carries the parent metadata (`source`, `file_type`) plus `content_type`, `strategy="table_text"`, `chunk_index`, `section=""`, `language=""`. Table chunks add `table_format`, `table_columns`, `table_rows`.

**Chunk 0 — text** (166 chars)

```
# Glasswing Bicycle Workshop Service Menu

Glasswing Bicycle Workshop repairs city bikes and cargo bikes on Ferngate Lane. Prices below are valid from 1 January 2027.
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `tables_workshop.md` | str |
| `file_type` | `md` | str |
| `content_type` | `text` | str |
| `strategy` | `table_text` | str |
| `chunk_index` | `0` | int |
| `section` | `""` | str |
| `language` | `""` | str |

**Chunk 1 — table** (154 chars)

```
| Service | Price (EUR) | Duration |
|---|---|---|
| Puncture repair | 12 | 20 min |
| Brake tune-up | 27 | 45 min |
| Full winter service | 89 | 2 days |
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `tables_workshop.md` | str |
| `file_type` | `md` | str |
| `content_type` | `table` | str |
| `strategy` | `table_text` | str |
| `chunk_index` | `1` | int |
| `section` | `""` | str |
| `language` | `""` | str |
| `table_format` | `pipe` | str |
| `table_columns` | `["Service", "Price (EUR)", "Duration"]` | str (JSON) |
| `table_rows` | `3` | int |

**Chunk 2 — text** (90 chars)

```
Cargo bikes pay a 15 percent surcharge on every service because they need the large stand.
```

Metadata: same keys as chunk 0, with `chunk_index = 2`.

**Chunk 3 — table** (140 chars)

```
| Part | Brand | In stock |
|---|---|---|
| Chain 9-speed | Ridgeway | 14 |
| Brake pads | Tamsin | 31 |
| Inner tube 28 inch | Pellow | 0 |
```

| Key | Value |
|-----|-------|
| `content_type` | `table` |
| `chunk_index` | `3` |
| `table_format` | `pipe` |
| `table_columns` | `["Part", "Brand", "In stock"]` (JSON string) |
| `table_rows` | `3` |

Other keys as in chunk 1.

**Chunk 4 — text** (112 chars)

```
Parts that show 0 in stock are ordered on Monday and arrive by Thursday. Ask Ines at the counter to reserve one.
```

Metadata: `chunk_index = 4`, other keys as chunk 0.

**Log line:**

```
INFO ai.chunking event=chunk.done strategy=table_text input_docs=1 chunks=5
```

### B. HTML table

Input: a one-document string (`metadata = {"source": "hours.html"}`) with default `chunk_size=1000, chunk_overlap=200`:

```
Opening hours below.

<table><tr><th>Day</th><th>Hours</th></tr><tr><td>Mon</td><td>9-17</td></tr><tr><td>Sat</td><td>10-14</td></tr></table>

Closed on Sundays.
```

The result is **3 chunks**: text, table, text.

**Chunk 0 — text** (20 chars): `Opening hours below.`

**Chunk 1 — table** (119 chars)

```
<table><tr><th>Day</th><th>Hours</th></tr><tr><td>Mon</td><td>9-17</td></tr><tr><td>Sat</td><td>10-14</td></tr></table>
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `hours.html` | str |
| `content_type` | `table` | str |
| `strategy` | `table_text` | str |
| `chunk_index` | `1` | int |
| `section` | `""` | str |
| `language` | `""` | str |
| `table_format` | `html` | str |
| `table_columns` | `["Day", "Hours"]` | str (JSON) |
| `table_rows` | `2` | int |

**Chunk 2 — text** (18 chars): `Closed on Sundays.`

The HTML is kept as written. `table_rows` is 2: three `<tr` tags minus the one header row.

### Parameters

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of parsed `Document` objects |
| `chunk_size` | `1000` | maximum characters of one **text** chunk. It does not limit a table chunk |
| `chunk_overlap` | `200` | characters shared by neighbouring text chunks |

### Edge cases (from real runs)

| Input | Output |
|-------|--------|
| Pipe table with one data row | one table chunk, `table_rows=1`, columns `["a", "b"]` |
| Pipe table of 60 rows (3189 chars) with `chunk_size=300` | still **one** table chunk of 3189 chars, `table_rows=60` |
| HTML table with `<td>` cells only (no `<th>`) | one table chunk, `table_columns="[]"`, `table_rows` counts every `<tr` (2 for 2 rows) |
| HTML table with only a header row | `table_columns=["A"]`, `table_rows=0` |
| Header and separator only, no trailing newline (`"\| a \| b \|\n\|---\|---\|"`) | **not** matched; one text chunk |
| Pipe rows with no separator line | **not** matched; one text chunk |
| No tables | one or more text chunks only |

---

## Limitations

- **Tables are never split.** A very large table becomes one very large chunk (3189 chars above, with `chunk_size=300`). `chunk_size` applies to prose only. A table can be longer than an embedding model accepts. How to handle large tables is a decision for a later phase
- **A pipe table needs a separator line that ends with a newline.** Header plus `|---|---|` at the very end of the string, without `\n`, is treated as text
- **Only simple tables are found.** The first row is taken as the header. Alignment markers in the separator (`:---:`) are accepted, but a pipe table without a leading `|` is not
- **Pipes inside a cell break the column list.** The header is split on `|`; an escaped pipe `\|` in a header is not handled
- **HTML header detection uses `<th>` only.** A table whose header row is made of `<td>` has `table_columns="[]"`, and `table_rows` counts the header row as data
- **`table_rows` for HTML is a tag count.** It counts `<tr` in the lower-cased text. Nested tables are matched non-greedily to the first `</table>`, so a table inside a table is cut early
- **Cell text in HTML columns is not cleaned.** If a `<th>` contains tags, they stay in the column name
- **No row-level chunks.** A question about one row needs the whole table chunk to be retrieved
- **A code fence is not respected.** A pipe table written inside a code fence is still matched as a table
- **Text packing is the splitter's.** Text chunks are cut at paragraph, line, space in that order and come out slightly under `chunk_size`
- **Windows line endings.** The pipe pattern expects `\n`. The test reads the asset with `read_text(encoding="utf-8")`, which turns CRLF into LF; a CRLF string passed directly may not match as a pipe table

---

## Detailed Design

### 1. Test

#### Testing strategy

- The tests use the real mock file `tables_workshop.md` and one small in-memory HTML document. No fake and no network are needed
- The mock file has 2 pipe tables (3 data rows each) between 3 paragraphs, so the expected order is fixed: `text, table, text, table, text`
- The tests name exact facts (a column list, a table row, a count) so a wrong parser fails on content
- `chunk_size=300, chunk_overlap=0` keeps each paragraph as one chunk

#### What the tests exercise

| Test | Behaviour exercised |
|------|---------------------|
| `test_each_pipe_table_is_one_chunk` | chunk order; `table_columns` decoded with `json.loads` for both tables; `table_rows == 3`; a full data row is inside the table chunk; text chunks hold no `\|---`; metadata is Chroma-safe; the exact log line |
| `test_html_table_is_one_chunk` | an HTML `<table>` gives text, table, text; `table_format == "html"`; columns `["Day", "Hours"]`; `table_rows == 2` |

#### How to run

From the repository root, in PowerShell:

```powershell
cd AI-Harness\AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_table_text.py -s -v
```

`-v` lists each test name with PASSED. `-s` lets the tests print their output: `format_chunks` writes, for every chunk, a header line `--- chunk <n> | <content_type> | <chars> chars`, the content, and a `metadata:` line with the full metadata as sorted JSON. This is the output shown in the Expected Output section.

**Result when this report was written:** `2 passed` for this file. Run together with the text and image tests, `4 passed in 0.21s`.

---

### 2. Implementation

File: `ai_service/chunking/table_text.py`

#### Step 1 — Find the tables

```python
for kind, content, match in split_segments(doc.page_content, TABLE_RE):
```

`TABLE_RE` has two named branches, tried at each position:

| Branch | Matches |
|--------|---------|
| `pipe` | a header line `\| … \|`, a separator line `\|---\|---\|`, then zero or more `\| … \|` rows |
| `html` | `<table …> … </table>`, any case, across lines |

`split_segments` returns the document as an ordered list of `("text", …)` and `("match", …)` pieces, so reading order is kept.

> **Main API call — `re.Pattern.finditer`** (wrapped by `split_segments`)
> - **Arguments:** the full `page_content` string
> - **Returns:** match objects with named groups `pipe` and `html`; exactly one is set
> - **Course source:** Python standard library `re`

#### Step 2 — Turn a match into a table chunk piece

```python
if kind == "match":
    pieces.append((content.strip(), "table", table_fields(match)))
```

The table text is kept whole, stripped of outer blank space. `table_fields` reads the header and counts rows.

#### Step 3 — Read a pipe table (`table_fields`, pipe branch)

```python
lines = match.group("pipe").strip().splitlines()
columns = [c.strip() for c in lines[0].strip().strip("|").split("|")]
return {"table_format": "pipe", "table_columns": json.dumps(columns), "table_rows": len(lines) - 2}
```

- `lines[0]` is the header. Strip the outer pipes, split on `|`, strip each name
- `len(lines) - 2` removes the header and the separator line, leaving the data rows

#### Step 4 — Read an HTML table (`table_fields`, html branch)

```python
html = match.group("html")
columns = [c.strip() for c in HTML_CELL_RE.findall(html)]
rows = html.lower().count("<tr") - (1 if columns else 0)
return {"table_format": "html", "table_columns": json.dumps(columns), "table_rows": rows}
```

- `HTML_CELL_RE` (`<th\b[^>]*>(.*?)</th>`) collects the header cell texts
- Rows are the count of `<tr` tags. If a header was found, one row is the header, so one is subtracted

> **Main API call — `json.dumps(columns)`**
> - **Arguments:** a list of column names
> - **Returns:** a JSON string such as `["Day", "Hours"]`
> - **Why:** Chroma metadata accepts only str, int, float, bool. A consumer calls `json.loads` to get the list back
> - **Course source:** Python standard library `json`; the "column headers as metadata" idea is from the course lesson on tabular data (AI-17)

#### Step 5 — Split the prose

```python
else:
    pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
```

> **Main API call — `RecursiveCharacterTextSplitter(chunk_size, chunk_overlap).split_text(text)`**
> - **Arguments:** `chunk_size` (default 1000), `chunk_overlap` (default 200)
> - **Returns:** a list of strings, cut at `\n\n`, then `\n`, then space, then characters
> - **Called through:** `split_plain_text` in `base.py`
> - **Course source:** LangChain text splitters (course AI-02 chunking lesson)

Tables never go through this call, which is why they are never cut.

#### Step 6 — Build the chunk Documents, log and return

```python
for i, (content, content_type, extra) in enumerate(pieces):
    chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
return log_done(STRATEGY, documents, chunks)
```

`make_chunk` copies the parent metadata and adds `content_type`, `strategy`, `chunk_index`, `section`, `language` and the `table_*` keys. `log_done` writes the `event=chunk.done` line.

---

## Code Breakdown

### `ai_service/chunking/table_text.py`

| Symbol | Task | Role |
|--------|------|------|
| `STRATEGY` | P3-06 | the name `"table_text"` stored in every chunk's `strategy` |
| `table_fields(match)` | P3-06 | match object to `table_format`, `table_columns`, `table_rows` |
| `chunk_tables_and_text(documents, chunk_size, chunk_overlap)` | P3-06 | whole strategy: split, label, build chunks, log |

### Design rules enforced by the code

- **One table, one chunk.** A table is never split and never merged with prose
- **Header travels with the rows.** The whole table text is stored, header included
- **Chroma-safe metadata.** The column list is a JSON string; the row count is an int
- **Two formats, one chunk type.** Pipe and HTML tables both give `content_type="table"`, told apart by `table_format`
- **Order preserved.** Chunks follow document order
- **Reuse.** Splitting and chunk creation live in `base.py`; only table rules live here

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_chunk_table_text.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_each_pipe_table_is_one_chunk` | P3-06 | 1 | two pipe tables become two chunks; columns and row count; whole table kept; text has no table syntax; Chroma-safe; log line |
| `test_html_table_is_one_chunk` | P3-06 | 1 | HTML table becomes one chunk with `table_format="html"`, columns and row count |

**Total: 2 tests, all offline.**

**Not tested:** an HTML table with no `<th>`, a very large table (checked by hand: stays one chunk), a header-only table, a table without a final newline, a table inside a code fence, nested HTML tables, several input documents at once.

**Run tests:**
```powershell
cd AI-Harness\AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_table_text.py -s -v
```

**Result when this report was written:** `2 passed`.

---

## Integration with Other Phases

**Inputs used:** `Document` objects from Phase 2 ([markdown parser](Phase2_2_Markdown_Parser_report.md), whose `page_content` is raw markdown). Shared helpers from [Phase3_Overall_report.md](Phase3_Overall_report.md): `make_chunk`, `split_plain_text`, `split_segments`, `log_done`; patterns `TABLE_RE`, `HTML_CELL_RE`.

**Later phases:**
- The [exposure layer](Phase3_4_Exposure_report.md) can call this strategy by name
- **P4** stores each chunk with its metadata. A consumer reads `table_columns` with `json.loads`
- **P5** can use `table_columns` to filter or label table results. Large table chunks may need extra handling there

---

## Commits

### TASK-M1-P3-06 — Tables chunked separately from text

**Commit:** `5003a5e`

**Files Created:**
- `ai_service/chunking/table_text.py`
- `tests/test-scripts/test_chunk_table_text.py`
- `tests/test-assets/p3-chunking/tables_workshop.md`

---

## Objectives Achieved

✅ **M1-R10 (tables chunked separately):** each pipe table and each HTML table is one chunk  
✅ **Header kept with rows:** the whole table is stored in one piece  
✅ **Column names in metadata:** `table_columns` (JSON string), `table_rows` (int), `table_format`  
✅ **Prose kept apart:** text chunks never contain table syntax  
⚠️ **Large tables stay large:** no row splitting in M1

**Key principles:**
- **Do not cut a table:** rows without their header cannot be read
- **Keep metadata Chroma-safe:** lists become JSON strings
- **Use the standard library for detection:** `re` and `json` are enough; the splitter is only used for prose

---

## Summary

**TASK-M1-P3-06** delivers `chunk_tables_and_text`: it cuts a document at each pipe table or HTML `<table>`, makes one table chunk for each with `table_format`, `table_columns` and `table_rows`, and splits the prose between them with `RecursiveCharacterTextSplitter`. On the mock file it returns 5 chunks, and both tests pass. A table is never split, so a very large table is one very large chunk. See [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md) for the matching image strategy and [Phase3_Overall_report.md](Phase3_Overall_report.md) for the shared helpers.
