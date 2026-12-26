# Phase 3.2 — Text and Image Chunking Implementation Report

## Introduction

This report covers the strategy that cuts a document into **text chunks** and **image chunks**:

**Tasks Covered:**
- **TASK-M1-P3-05** — Images chunked separately from text: `chunk_text_and_images`, `image_fields` (`ai_service/chunking/text_image.py`)

**Key Implementation Details:**
- Every markdown image reference `![alt](src)` and every inline `<svg>…</svg>` block becomes **its own chunk** with `content_type="image"`. The prose between images becomes `content_type="text"` chunks
- The image chunk keeps the **raw reference or raw SVG markup** as its content. Image files are never opened. There is no OCR and no vision model in M1
- Two extra metadata keys are added to image chunks: `image_src` (the path, or `"inline-svg"`) and `image_alt` (the alt text, or the SVG `<title>`)
- Images are found with the standard library `re` (`IMAGE_RE`, `SVG_TITLE_RE`). The match step is the shared `split_segments` helper
- Prose is split with LangChain `RecursiveCharacterTextSplitter`, called through the shared `split_plain_text` helper (course source: LangChain text splitters)
- `image_fields` is a separate function so the [composite strategy](Phase3_3_Composite_Code_Mixed_report.md) can reuse it

## High-Level Architecture

### Where this strategy sits in Phase 3

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This strategy is one box in the "3.2 strategies" layer of the architecture described in [Phase3_Overall_report.md](Phase3_Overall_report.md). It takes the parsed `Document` list from Phase 2 and returns a list of chunks. It imports `make_chunk`, `split_plain_text`, `split_segments` and `log_done` from `base.py`, and `IMAGE_RE` and `SVG_TITLE_RE` from `patterns.py`. The base metadata comes from `make_chunk`; this module only adds the image keys.

### What the strategy does to a document

```
prose paragraph 1
![alt](observatory-dome.svg)          ← IMAGE_RE (markdown)  → image chunk
prose paragraph 2
![alt](images/mount.png "title")      ← IMAGE_RE (markdown)  → image chunk
prose paragraph 3
<svg> <title>…</title> … </svg>       ← IMAGE_RE (inline svg) → image chunk
prose paragraph 4

prose  → split_plain_text() → text chunk(s)
```

---

## Expected Output

Input: `images_observatory.md` (one Document, `metadata = {"source": "images_observatory.md", "file_type": "md"}`), run with `chunk_size=300, chunk_overlap=0`. The result is **7 chunks**: text, image, text, image, text, image, text.

Every chunk carries the parent metadata (`source`, `file_type`) plus the keys that `make_chunk` always adds: `content_type`, `strategy="text_image"`, `chunk_index`, `section=""`, `language=""`. Image chunks add `image_src` and `image_alt`.

**Chunk 0 — text** (214 chars)

```
# Kestrel Ridge Observatory Visitor Guide

Kestrel Ridge Observatory opens to visitors every Thursday night from 21:00. The main dome houses the Halvard 1.2 metre reflector, built in 1987 by the glassworks of Odda.
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `images_observatory.md` | str |
| `file_type` | `md` | str |
| `content_type` | `text` | str |
| `strategy` | `text_image` | str |
| `chunk_index` | `0` | int |
| `section` | `""` | str |
| `language` | `""` | str |

**Chunk 1 — image, markdown link** (58 chars)

```
![Cross-section of the Halvard dome](observatory-dome.svg)
```

| Key | Value | Type |
|-----|-------|------|
| `source` | `images_observatory.md` | str |
| `file_type` | `md` | str |
| `content_type` | `image` | str |
| `strategy` | `text_image` | str |
| `chunk_index` | `1` | int |
| `section` | `""` | str |
| `language` | `""` | str |
| `image_src` | `observatory-dome.svg` | str |
| `image_alt` | `Cross-section of the Halvard dome` | str |

**Chunk 2 — text** (153 chars)

```
The dome rotates on 36 steel wheels and turns a full circle in 4 minutes. Visitors stand on the lower gallery while the slit opens towards the night sky.
```

Metadata: same keys as chunk 0, with `chunk_index = 2`.

**Chunk 3 — image, markdown link with a title** (66 chars)

```
![Telescope mount photo](images/halvard-mount.png "Halvard mount")
```

| Key | Value |
|-----|-------|
| `content_type` | `image` |
| `chunk_index` | `3` |
| `image_src` | `images/halvard-mount.png` |
| `image_alt` | `Telescope mount photo` |

The quoted title `"Halvard mount"` stays in the chunk text but is not stored in metadata. Other keys as in chunk 1.

**Chunk 4 — text** (73 chars)

```
Before the tour, staff show a hand-drawn star chart of the ridge horizon.
```

Metadata: `chunk_index = 4`, other keys as chunk 0.

**Chunk 5 — image, inline SVG** (425 chars)

```
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60" width="120" height="60">
  <title>Star chart of the Kestrel Ridge horizon</title>
  <rect width="120" height="60" fill="#0b1026"/>
  <circle cx="20" cy="18" r="2" fill="#fde68a"/>
  <circle cx="64" cy="10" r="3" fill="#fde68a"/>
  <circle cx="98" cy="24" r="2" fill="#fde68a"/>
  <path d="M0 52 L30 40 L55 48 L80 36 L120 50 L120 60 L0 60 Z" fill="#1f2937"/>
</svg>
```

| Key | Value |
|-----|-------|
| `content_type` | `image` |
| `chunk_index` | `5` |
| `image_src` | `inline-svg` |
| `image_alt` | `Star chart of the Kestrel Ridge horizon` (from the `<title>` element) |

**Chunk 6 — text** (118 chars)

```
Tickets cost 14 crowns for adults and 6 crowns for children. Warm clothing is required because the dome is not heated.
```

Metadata: `chunk_index = 6`, other keys as chunk 0.

**Log line:**

```
INFO ai.chunking event=chunk.done strategy=text_image input_docs=1 chunks=7
```

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of parsed `Document` objects |
| `chunk_size` | `1000` | maximum characters of one text chunk |
| `chunk_overlap` | `200` | characters shared by neighbouring text chunks |

**Edge cases (from real runs):**

| Input | Output |
|-------|--------|
| No images (`"Plain prose only.\n\nNo pictures here."`) | one `text` chunk, no image keys |
| `![](a.png)` | one image chunk, `image_src="a.png"`, `image_alt=""` |
| `![x](a.png)![y](b.png)` side by side | two image chunks, no empty text chunk between them |
| `<SVG><circle/></SVG>` (no `<title>`, upper case) | one image chunk, `image_src="inline-svg"`, `image_alt=""` |
| `a ![x](my file.png) b` (space in the path) | **not** matched; one text chunk |
| Long prose (400 words) before and after an image | text chunks of 999, 999, 399 chars, the image chunk, then the same three again |
| Empty text between two matches | no chunk is made for it (`split_segments` skips blank text) |

---

## Limitations

- **Images are references, not content.** The chunk holds the text `![alt](src)`. What the picture shows is not read. A search can only match the alt text and the file name
- **The image file is never opened or checked.** `image_src` is the path as written. It may point to a file that does not exist (the test checks the asset exists, the code does not)
- **Only `![alt](src)` and `<svg>` are found.** Reference-style images (`![alt][ref]`), HTML `<img>` tags and plain links are left in the prose
- **A space in the path breaks the match.** `[^)\s]+` stops at the first space
- **The title is dropped from metadata.** In `![alt](src "title")` the title stays in the chunk text only
- **A code fence is not respected.** An `![..](..)` written inside a code fence is still turned into an image chunk. The [composite strategy](Phase3_3_Composite_Code_Mixed_report.md) removes code fences first
- **Inline SVG metadata is thin.** Only the `<title>` text becomes `image_alt`. A `<desc>` or the text labels are not copied to metadata, though they remain in the chunk content
- **Text packing is the splitter's.** `RecursiveCharacterTextSplitter` cuts at paragraph, line, space in that order. Chunks are slightly under `chunk_size` (999 above), and a chunk may start in the middle of a paragraph when overlap is on
- **Prose has no section awareness.** Heading text stays inside text chunks; `section` is always `""`
- **Windows line endings.** The test reads the asset with `read_text(encoding="utf-8")`, which turns CRLF into LF. A CRLF string passed straight to the strategy is matched as it is

---

## Detailed Design

### 1. Test

#### Testing strategy

- The tests use the real mock file `images_observatory.md` and one small in-memory Document. No fake and no network are needed
- The mock file has 2 markdown images (one with a `"title"`), 1 inline SVG with a `<title>`, and 4 prose blocks. So the expected order is fixed: `text, image, text, image, text, image, text`
- The test names exact facts (`image_src`, `image_alt`, `14 crowns`) so a wrong splitter fails on content, not only on counts
- `chunk_size=300, chunk_overlap=0` keeps every prose block as one chunk, so the chunk list is easy to read

#### What the tests exercise

| Test | Behaviour exercised |
|------|---------------------|
| `test_images_and_text_become_separate_chunks` | chunk order and `content_type` list; `image_src` and `image_alt` for the 3 images; the linked `observatory-dome.svg` exists on disk; the inline SVG chunk starts with `<svg` and ends with `</svg>`; `strategy` is `text_image`; metadata is Chroma-safe; text chunks hold no `![` or `<svg`; last chunk holds `14 crowns`; the exact log line |
| `test_document_without_images_gives_only_text_chunks` | a document with no image gives exactly one `text` chunk |

#### How to run

From the repository root, in PowerShell:

```powershell
cd AI-Harness\AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_text_image.py -s -v
```

`-v` lists each test name with PASSED. `-s` lets the test print its output: `format_chunks` writes, for every chunk, a header line `--- chunk <n> | <content_type> | <chars> chars`, the content, and a `metadata:` line with the full metadata as sorted JSON. This is the output shown in the Expected Output section.

**Result when this report was written:** `2 passed` for this file. Run together with the table test, `4 passed in 0.21s`.

---

### 2. Implementation

File: `ai_service/chunking/text_image.py`

#### Step 1 — Find the images

```python
for kind, content, match in split_segments(doc.page_content, IMAGE_RE):
```

`IMAGE_RE` has two branches: `![alt](src "title")` and `<svg …>…</svg>` (case-insensitive, across lines). `split_segments` walks `finditer` and returns the document as an ordered list of `("text", str, None)` and `("match", str, re.Match)` pieces. Order matters: it keeps the document reading order.

> **Main API call — `re.Pattern.finditer`** (wrapped by `split_segments`)
> - **Arguments:** the full `page_content` string
> - **Returns:** match objects with named groups `alt`, `src`, `svg`
> - **Course source:** Python standard library `re` (no course loader exists for markdown images)

#### Step 2 — Turn a match into an image chunk piece

```python
if kind == "match":
    pieces.append((content.strip(), "image", image_fields(match)))
```

The content is the raw match text, stripped. `image_fields` reads the named groups:

```python
def image_fields(match) -> dict:
    if match.group("svg"):
        title = SVG_TITLE_RE.search(match.group("svg"))
        return {"image_src": "inline-svg", "image_alt": title.group(1).strip() if title else ""}
    return {"image_src": match.group("src"), "image_alt": match.group("alt")}
```

- If the `svg` group matched, the source is the fixed word `inline-svg` and the alt text is the `<title>` text (or `""`)
- Otherwise the source and alt come from the markdown groups

Why a separate function: the composite strategy imports it, so both strategies label images the same way.

#### Step 3 — Split the prose

```python
else:
    pieces += [(t, "text", {}) for t in split_plain_text(content, chunk_size, chunk_overlap)]
```

> **Main API call — `RecursiveCharacterTextSplitter(chunk_size, chunk_overlap).split_text(text)`**
> - **Arguments:** `chunk_size` (default 1000), `chunk_overlap` (default 200)
> - **Returns:** a list of strings, cut at `\n\n`, then `\n`, then space, then characters
> - **Called through:** `split_plain_text` in `base.py`
> - **Course source:** LangChain text splitters (course AI-02 chunking lesson)

A short block stays one chunk. A long block becomes several.

#### Step 4 — Build the chunk Documents

```python
for i, (content, content_type, extra) in enumerate(pieces):
    chunks.append(make_chunk(doc, content, STRATEGY, i, content_type=content_type, **extra))
```

`make_chunk` copies the parent metadata and adds `content_type`, `strategy`, `chunk_index`, `section`, `language` and the `image_*` keys. `chunk_index` counts all pieces of one document, so it restarts at 0 for each input document.

#### Step 5 — Log and return

```python
return log_done(STRATEGY, documents, chunks)
```

`log_done` writes the `event=chunk.done` line and returns the list unchanged.

---

## Code Breakdown

### `ai_service/chunking/text_image.py`

| Symbol | Task | Role |
|--------|------|------|
| `STRATEGY` | P3-05 | the name `"text_image"` stored in every chunk's `strategy` |
| `image_fields(match)` | P3-05 | match object to `image_src` and `image_alt` |
| `chunk_text_and_images(documents, chunk_size, chunk_overlap)` | P3-05 | whole strategy: split, label, build chunks, log |

### Design rules enforced by the code

- **One image, one chunk.** An image reference is never merged with prose
- **Raw content kept.** The reference or SVG markup is stored exactly as written
- **Chroma-safe metadata.** `image_src` and `image_alt` are plain strings
- **Order preserved.** Chunks follow document order; `chunk_index` is the position
- **No file access.** Image files are never read
- **Reuse.** Splitting and chunk creation live in `base.py`; only image rules live here

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_chunk_text_image.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_images_and_text_become_separate_chunks` | P3-05 | 1 | order, image fields for markdown, titled and inline SVG images, raw SVG kept, no image syntax in text chunks, Chroma-safe, log line |
| `test_document_without_images_gives_only_text_chunks` | P3-05 | 1 | plain prose gives one text chunk |

**Total: 2 tests, all offline.**

**Not tested:** reference-style images, `<img>` tags, a space in the path, an image inside a code fence, an SVG without `<title>` (checked by hand only), long prose being split into several text chunks, several input documents at once.

**Run tests:**
```powershell
cd AI-Harness\AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_text_image.py -s -v
```

**Result when this report was written:** `2 passed`.

---

## Integration with Other Phases

**Inputs used:** `Document` objects from Phase 2 ([markdown parser](Phase2_2_Markdown_Parser_report.md)), whose `page_content` is raw markdown. Shared helpers from [Phase3_Overall_report.md](Phase3_Overall_report.md): `make_chunk`, `split_plain_text`, `split_segments`, `log_done`; patterns `IMAGE_RE`, `SVG_TITLE_RE`.

**Later phases:**
- The [composite strategy](Phase3_3_Composite_Code_Mixed_report.md) imports `image_fields` to label images in mixed documents
- The [exposure layer](Phase3_4_Exposure_report.md) can call this strategy by name
- **P4** stores each chunk with its metadata. Because `image_src` is the path as written, a later step can resolve it relative to the source file
- **P5** can rank image chunks by `image_alt` text

---

## Commits

### TASK-M1-P3-05 — Images chunked separately from text

**Commit:** `7f24002`

**Files Created:**
- `ai_service/chunking/text_image.py`
- `tests/test-scripts/test_chunk_text_image.py`
- `tests/test-assets/p3-chunking/images_observatory.md`
- `tests/test-assets/p3-chunking/observatory-dome.svg`

---

## Objectives Achieved

✅ **M1-R09 (images chunked separately):** every image reference and inline SVG is its own chunk  
✅ **Source and alt in metadata:** `image_src` and `image_alt` on every image chunk  
✅ **Prose kept apart:** text chunks never contain image syntax  
✅ **Reusable:** `image_fields` is shared with the composite strategy  
⚠️ **Image content not read:** references only, no OCR or vision model

**Key principles:**
- **Keep the raw reference:** later phases decide how to show or read the image
- **Separate by kind:** different content types are chunked differently
- **Use the standard library for detection:** `re` is enough; the splitter is only used for prose

---

## Summary

**TASK-M1-P3-05** delivers `chunk_text_and_images`: it cuts a document at each image reference or inline SVG, makes one image chunk for each with `image_src` and `image_alt`, and splits the prose between them with `RecursiveCharacterTextSplitter`. On the mock file it returns 7 chunks, and both tests pass. Images are references only; their content is not read. See [Phase3_Overall_report.md](Phase3_Overall_report.md) for the shared helpers and the other strategies.
