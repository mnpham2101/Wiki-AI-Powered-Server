# Phase 3.3 — Composite Code-Mixed Chunking Implementation Report

## Introduction

This report covers the **composite** strategy. It reads one markdown document that holds prose, images and fenced code, and it chunks each kind with the right tool:

**Tasks Covered:**
- **TASK-M1-P3-09** — Code snippets separated from text and images: `chunk_code_and_text`, `MIXED_RE` (`ai_service/chunking/code_mixed.py`)

**Key Implementation Details:**
- It is **not a new splitter**. It is a composite of two finished pieces: the image handling of [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md) and the code splitting of [Phase3_2_Code_Language_report.md](Phase3_2_Code_Language_report.md). It adds one regex that finds both in a single pass
- **`MIXED_RE`** is one alternation built from `FENCE_RE.pattern` and `IMAGE_RE.pattern`, with **fences first**. An image link written inside a code fence stays code
- **`split_segments(text, MIXED_RE)`** (from `base.py`) cuts the document into prose, fenced code and image pieces, in document order
- Prose is split by `split_plain_text`. Images become one chunk each, with metadata from **`image_fields`** (imported from `text_image.py`). Code is split by **`resolve_language`** and **`split_code`** (imported from `code_language.py`)
- The fence tag becomes the `language` metadata. An unknown tag such as `sql` is kept as written, in lower case, and the code is split as plain text
- The fence lines (```` ``` ````) are removed from the chunk content

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This is the "3.3 composite" layer of [Phase3_Overall_report.md](Phase3_Overall_report.md). It sits above the 3.2 strategies and calls their functions instead of copying them. From `base.py` it imports `make_chunk`, `split_plain_text`, `split_segments`, `log_done`. From `patterns.py` it imports `FENCE_RE` and `IMAGE_RE`. From [text_image.py](Phase3_2_Text_Image_report.md) it imports `image_fields`. From [code_language.py](Phase3_2_Code_Language_report.md) it imports `resolve_language` and `split_code`.

### How the composite is built

```
                     markdown document
                            │
              MIXED_RE = FENCE_RE | IMAGE_RE      (fences first)
                            │  split_segments
        ┌───────────────────┼────────────────────┐
     prose               fenced code           image / inline svg
        │                    │                     │
 split_plain_text    resolve_language(tag)    image_fields(match)
 (base.py)           split_code(...)          (text_image.py)
                     (code_language.py)
        └───────────────────┼────────────────────┘
                    make_chunk(...)  → one list, in document order
```

---

## Expected Output

Input: `AI/tests/test-assets/p3-chunking/code_lockers_guide.md`, called with `chunk_size=300, chunk_overlap=0`. It has a heading, one image, a `python` fence, a `javascript` fence and four prose blocks. Result: **7 chunks** in document order.

| # | `content_type` | `language` | Chars | Content |
|---|----------------|------------|-------|---------|
| 0 | `text` | `""` | 187 | `# Pebble Post Parcel Lockers Integration Guide` + the intro sentences |
| 1 | `image` | `""` | 45 | `![Locker wall layout](images/locker-wall.png)` |
| 2 | `text` | `""` | 120 | `Reserve a locker from the shop server with Python. …` |
| 3 | `code` | `python` | 212 | `def reserve_locker(wall, parcel_size): …` |
| 4 | `text` | `""` | 97 | `Show the pickup code on the shop website with JavaScript. …` |
| 5 | `code` | `js` | 136 | `function formatPickupCode(lockerNumber, pin) { …` |
| 6 | `text` | `""` | 94 | `A code expires after 72 hours. …` |

### Chunk 0, text

```
# Pebble Post Parcel Lockers Integration Guide

Pebble Post runs 240 parcel lockers in Ferngate. This guide shows how a shop reserves a locker and prints the pickup code for the customer.
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `code_lockers_guide.md` | str |
| `file_type` | `md` | str |
| `content_type` | `text` | str |
| `strategy` | `code_mixed` | str |
| `chunk_index` | `0` | int |
| `section` | `""` | str |
| `language` | `""` | str |

### Chunk 1, image

```
![Locker wall layout](images/locker-wall.png)
```

Same keys as chunk 0 (with `chunk_index` 1 and `content_type` `image`), plus:

| Key | Value | Type |
|-----|-------|------|
| `image_src` | `images/locker-wall.png` | str |
| `image_alt` | `Locker wall layout` | str |

### Chunk 3, Python code

```
def reserve_locker(wall, parcel_size):
    for locker in wall.lockers:
        if locker.is_free and locker.size >= parcel_size:
            locker.is_free = False
            return locker.number
    return None
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `code_lockers_guide.md` | str |
| `file_type` | `md` | str |
| `content_type` | `code` | str |
| `strategy` | `code_mixed` | str |
| `chunk_index` | `3` | int |
| `section` | `""` | str |
| `language` | `python` | str |

There is no ```` ```python ```` line in the content. The `file_type` is `md` because it is the parent document's type, not the code's.

### Chunk 5, JavaScript code

```
function formatPickupCode(lockerNumber, pin) {
  const padded = String(lockerNumber).padStart(3, "0");
  return `PB-${padded}-${pin}`;
}
```

Same keys as chunk 3, with `chunk_index` 5 and `language` **`js`**. The fence said `javascript`; the stored value is the `Language.JS` value, as in the [code-language strategy](Phase3_2_Code_Language_report.md).

### Chunks 2, 4 and 6, text

Prose between the pieces: `Reserve a locker from the shop server with Python. The function returns the locker number or None when the wall is full.` (120 chars), `Show the pickup code on the shop website with JavaScript. Codes always start with the letters PB.` (97 chars), and `A code expires after 72 hours. Expired parcels return to the Pebble Post depot on Quarry Road.` (94 chars). Metadata is the same as chunk 0 apart from `chunk_index`.

**Log line:**

```
INFO ai.chunking event=chunk.done strategy=code_mixed input_docs=1 chunks=7
```

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of markdown `Document`s |
| `chunk_size` | `1000` | maximum characters for **prose** chunks |
| `chunk_overlap` | `200` | overlap for prose chunks |
| `code_chunk_size` | `400` | maximum characters for **code** chunks; code overlap is always `0` |

**Edge cases (from real runs):**

| Input | Output |
|-------|--------|
| `Intro.` + `` ```markdown `` fence holding `![not an image](x.png)` + `Outro.` | 3 chunks: `text`, `code` (`language="markdown"`, content `![not an image](x.png)`), `text`. No image chunk |
| A lone `` ```sql `` fence with `SELECT name FROM lockers;` | 1 chunk: `content_type="code"`, `language="sql"`, content `SELECT name FROM lockers;` |
| A fence with no tag, `` ``` `` | `code` chunk with `language=""` and the code split as plain text |
| Tag `PY` or `py` | `language="python"` (aliases are case-insensitive) |
| Fence tag `SQL` (not in `ALIASES`) | tag kept lower-case: `sql` |
| Long fenced code (40 small functions) | several `code` chunks, each at most `code_chunk_size`, all with the same `language` |
| Inline `<svg>…</svg>` outside a fence | one `image` chunk with `image_src="inline-svg"` |

---

## Limitations

- **Fence-based, not syntax-based.** Only fences that start at the beginning of a line (`^```lang`) and end with a line of three backticks are found. Indented fences, `~~~` fences and four-backtick fences are not
- **An unclosed fence is not code.** Without the closing line, the regex does not match, and the text stays prose
- **Unknown tags lose the language-aware split.** For `sql` the code is split by size only, with the plain separators (`\n\n`, `\n`, space)
- **`language` is normalised for known tags only.** `javascript` becomes `js`; an unknown tag keeps its own spelling in lower case
- **The `code_chunk_size` is separate from prose size.** Prose uses `chunk_size` (1000) and code uses `code_chunk_size` (400). A caller who sets only `chunk_size` does not change code chunks
- **Same code limits as 3.2.** The 4-space Python method behaviour and the packing of small definitions also apply here ([see Limitations](Phase3_2_Code_Language_report.md))
- **Same image limits as 3.2.** Images are references. No OCR or vision. See [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md)
- **No headings or tables.** A heading is just prose and a table stays inside a text chunk. Use [section](Phase3_2_Section_report.md) or [table/text](Phase3_2_Table_Text_report.md) for those
- **Fence content is stripped of leading and trailing newlines** with `strip("\n")`, so the first line's indentation is kept but blank lines at the edges are lost

---

## Detailed Design

### 1. Test

#### Testing strategy

* One real asset, `code_lockers_guide.md`, is used for the full-flow test. It contains each kind of piece once or twice, so the order of `content_type` values is a strong check
* Two small inline documents test the two tricky rules: an image inside a fence, and an unknown fence tag
* No network, no fake, no model

#### What the tests exercise

| Test | Exercised |
|------|-----------|
| `test_code_images_and_text_are_separated` | the 7-chunk sequence `text, image, text, code, text, code, text`; `image_src` of chunk 1; `python` and `js` language on chunks 3 and 5; the code starts with `def reserve_locker(…` and `function formatPickupCode(`; no chunk contains ```` ``` ````; `strategy="code_mixed"`; Chroma-safe; exact `chunk.done` log line |
| `test_image_syntax_inside_a_fence_stays_code` | `![not an image](x.png)` in a `markdown` fence gives `text, code, text` and `language="markdown"` |
| `test_unknown_fence_language_is_kept_as_tag` | `sql` fence gives `content_type="code"` and `language="sql"` |

#### How to run

From the `AI-Harness` folder in PowerShell:

```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_code_mixed.py -s -v
```

- `-v` prints one line per test
- `-s` shows what each test prints with `format_chunks`: per chunk a header (`--- chunk 3 | code | 212 chars`), the content and the sorted-JSON metadata. This is the output shown in Expected Output

**Result when this report was written:** 3 passed. Together with `test_chunk_code_language.py`: 7 passed in 0.23 s.

---

### 2. Implementation

#### 2.1 The combined pattern

```python
MIXED_RE = re.compile(f"{FENCE_RE.pattern}|{IMAGE_RE.pattern}", re.M | re.S | re.I)
```

- `FENCE_RE` finds a code fence and names two groups: `lang` (the tag) and `code` (the body)
- `IMAGE_RE` finds `![alt](src)` and inline `<svg>`, with groups `alt`, `src`, `svg`
- The two patterns are joined with `|` and **fences come first**. The regex engine reads left to right. At the opening ```` ``` ```` of a fence the fence branch matches the whole block, so any `![..](..)` inside is already consumed and is never seen as an image. This is the whole reason a markdown snippet inside a fence stays code
- Flags are `re.M | re.S | re.I`. The flags the two originals use are merged: `M` for `^`/`$` in `FENCE_RE`, `S` so `.` crosses lines in both, `I` for `<SVG>`

#### 2.2 `chunk_code_and_text(documents, chunk_size=1000, chunk_overlap=200, code_chunk_size=400)`

**Step 1: cut the document into segments.**

```python
for kind, content, match in split_segments(doc.page_content, MIXED_RE):
```

> **Main API call — `split_segments(text, pattern)`** (`base.py`)
> - **Arguments:** the text and a compiled regex
> - **Returns:** a list of `("text", str, None)` and `("match", str, re.Match)` tuples in document order. Blank prose is dropped
> - **Why here:** one call replaces three separate scans (fences, images, prose) and keeps the original order

**Step 2: prose.**

```python
if kind == "text":
    pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
```

Prose goes to `RecursiveCharacterTextSplitter` through `split_plain_text`, with the prose size and overlap.

**Step 3: fenced code.**

```python
elif match.group("code") is not None:
    tag = match.group("lang")
    lang = resolve_language(tag)
    name = lang.value if lang else tag.lower()
    for code in split_code(match.group("code").strip("\n"), lang, code_chunk_size, 0):
        pieces.append((code, "code", {"language": name}))
```

The test is `group("code") is not None`. An empty fence still has a `code` group (an empty string), while an image match leaves it `None`. Then:

- `resolve_language(tag)` ([code-language](Phase3_2_Code_Language_report.md)) turns `python` or `javascript` into a `Language` value, or `None`
- The stored name is `lang.value` (`python`, `js`) for a known tag, or the lower-cased tag for an unknown one (`sql`), or `""` for no tag
- `split_code(…, lang, code_chunk_size, 0)` calls `RecursiveCharacterTextSplitter.from_language` for a known language, or plain splitting when `lang` is `None`. Overlap is `0`

> **Main API call — `split_code(code, language, chunk_size, chunk_overlap)`** (`code_language.py`)
> - **Returns:** `list[str]`; inside it is `RecursiveCharacterTextSplitter.from_language(...)` ([course: "By language type"](Phase3_2_Code_Language_report.md))

**Step 4: images.**

```python
else:
    pieces.append((content.strip(), "image", image_fields(match)))
```

> **Main API call — `image_fields(match)`** (`text_image.py`)
> - **Arguments:** an `IMAGE_RE` match
> - **Returns:** `{"image_src", "image_alt"}`. For an inline SVG: `image_src="inline-svg"` and `image_alt` is the `<title>` text. See [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md)
> - **Why it works on a `MIXED_RE` match:** the group names `alt`, `src`, `svg` are the same in `IMAGE_RE` and `MIXED_RE`

`image_fields` expects the `svg`, `src`, `alt` groups. `MIXED_RE` has them because it was built from `IMAGE_RE.pattern`.

**Step 5: number and wrap.**

```python
for i, (content, content_type, extra) in enumerate(pieces):
    chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
```

All pieces of a document are collected first and numbered together, so `chunk_index` runs 0..n-1 across prose, images and code. `extra` carries `language` for code or `image_src` and `image_alt` for images.

**Step 6: log and return.**

```python
return log_done(STRATEGY, documents, chunks)
```

---

## Code Breakdown

### `ai_service/chunking/code_mixed.py`

| Symbol | Task | Role |
|--------|------|------|
| `STRATEGY` | P3-09 | The string `"code_mixed"` |
| `MIXED_RE` | P3-09 | `FENCE_RE` or `IMAGE_RE` in one pattern, fences first |
| `chunk_code_and_text(...)` | P3-09 | The composite: segment, route each piece, number, log |

### What it reuses

| Imported symbol | From | Used for |
|-----------------|------|----------|
| `FENCE_RE`, `IMAGE_RE` | `patterns.py` | building `MIXED_RE` |
| `split_segments`, `split_plain_text`, `make_chunk`, `log_done` | `base.py` | segmenting, prose, metadata, log |
| `image_fields` | `text_image.py` ([report](Phase3_2_Text_Image_report.md)) | image metadata |
| `resolve_language`, `split_code` | `code_language.py` ([report](Phase3_2_Code_Language_report.md)) | language name and code splitting |

### Design rules enforced by the code

- **Compose, don't copy.** The module has about 25 lines; all heavy work is in imported functions
- **Fences first.** Order in the alternation decides what an `![...]` inside a fence means
- **Keep the fence tag.** An unknown language is kept as metadata instead of dropped
- **Separate sizes.** Prose and code have their own `chunk_size`
- **Chroma-safe metadata:** str and int values only

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_chunk_code_mixed.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_code_images_and_text_are_separated` | P3-09 | 1 | Order, kinds, metadata, no fence lines, log line |
| `test_image_syntax_inside_a_fence_stays_code` | P3-09 | 1 | Fences win over images |
| `test_unknown_fence_language_is_kept_as_tag` | P3-09 | 1 | Unknown tag kept; plain split |

**Total: 3 tests, all offline.**

**Not tested:** inline `<svg>` together with code, a fence with no tag, several documents in one call, `code_chunk_size` smaller than a function, an unclosed fence, `~~~` fences, an empty fence.

**Run tests:**
```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_code_mixed.py -s -v
```

**Result when this report was written:** 3 passed (7 passed with the code-language tests).

---

## Integration with Other Phases

**Inputs used:** the parts listed in "What it reuses" above. Input `Document`s come from the Phase 2 [Markdown parser](Phase2_2_Markdown_Parser_report.md), which keeps fences and image links in `page_content`.

**Later phases:**
- **3.4** the exposure layer lists `code_mixed` as a strategy for markdown with code
- **P4** stores each chunk. A question about "the Python function that reserves a locker" can match the `code` chunk, and `language` can filter it
- Related strategies: [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md) (prose and images only), [Phase3_2_Code_Language_report.md](Phase3_2_Code_Language_report.md) (code files only)

---

## Commits

### TASK-M1-P3-09 — Code snippets separated from text and images

**Commit:** `e7998b6`

**Files Created:**
- `ai_service/chunking/code_mixed.py`
- `tests/test-scripts/test_chunk_code_mixed.py`
- `tests/test-assets/p3-chunking/code_lockers_guide.md`

---

## Objectives Achieved

✅ **M1-R12 (code chunks), part 2:** fenced code is separated from prose and images, with the language in metadata  
✅ **Composition:** reuses `image_fields`, `resolve_language` and `split_code`; adds only `MIXED_RE`  
✅ **Fences win:** image syntax inside a fence stays code  
✅ **Unknown tags kept:** `sql` stays `sql`  
⚠️ **Fence forms:** only line-start triple-backtick fences are found

**Key principles:**
- **One pass, many tools:** one regex, then each piece goes to the tool made for it
- **Order matters in an alternation:** fences first
- **Do not lose information:** the tag is kept even when no language splitter exists

---

## Summary

**TASK-M1-P3-09** delivers `chunk_code_and_text`. It builds `MIXED_RE` from the fence and image patterns, cuts a markdown document into prose, code and image pieces, and sends each to an existing tool: `split_plain_text`, `split_code` with `resolve_language`, and `image_fields`. The sample guide gives 7 chunks in the right order, and the 3 tests pass. See [Phase3_Overall_report.md](Phase3_Overall_report.md) for the shared base, [Phase3_2_Text_Image_report.md](Phase3_2_Text_Image_report.md) and [Phase3_2_Code_Language_report.md](Phase3_2_Code_Language_report.md) for the composed parts.
