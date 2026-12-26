# Phase 2.2 — Markdown Parser Implementation Report

## Introduction

This report covers the parser that reads `.md` and `.markdown` files:

**Tasks Covered:**
- **TASK-M1-P2-04** — Markdown parser: `parse_markdown`, `inline_svg_text` (`ai_service/parsers/markdown_parser.py`)

**Key Implementation Details:**
- The parser returns **one `Document`** per file, and its `page_content` is the **raw markdown, unchanged**. Headings, tables, code fences, image links and inline `<svg>` blocks all stay in the text
- It adds facts to metadata: the first `# ` heading as `title`, every `![alt](path)` image reference, and the text of every inline `<svg>` block
- The two lists (`image_refs`, `inline_svgs`) are stored as **JSON strings**, because Chroma metadata cannot hold lists. A count for each is stored as an `int`
- It uses the standard library (`re`, `xml.etree.ElementTree`) and the SVG text reader from the [SVG parser](Phase2_2_SVG_Parser_report.md). No markdown loader is taught in the course
- Splitting the text, image, table and code parts into separate chunks is Phase 3's job

## High-Level Architecture

### Where this parser sits in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** This parser is one box in the "file parsers" layer. The registry sends `.md` and `.markdown` files here, and the base supplies `require_file`, `base_metadata`, `to_json` and `log_parse_done` ([2.1 report](Phase2_1_Base_Registry_report.md)). It imports `svg_text_parts` from the SVG parser.

### What the parser takes from a markdown file

```
# Skylark HX-42 Drone Maintenance Guide          ← first "# " line  → metadata.title
…text, table, ```python code``` …                ← stays in page_content, untouched
![Cooling loop diagram](cooling-loop-diagram.svg)   ← IMAGE_RE → metadata.image_refs
![Battery bay photo](images/battery-bay-hx42.png "Bay")  ← IMAGE_RE (the "Bay" title is dropped)
<svg> <title>…</title> <desc>…</desc> <text>…</text> </svg>  ← SVG_BLOCK_RE → metadata.inline_svgs
```

---

## Expected Output

For `drone-maintenance-guide.md` the parser returns one Document.

**`page_content`:** the whole file, 1409 characters, starting:

```
# Skylark HX-42 Drone Maintenance Guide

Fictional test document for Phase 2 parsers. Maintenance bulletin code **MNT-7781**.

## Rotor Inspection
…
```

It still contains the table row `| Volta-9 battery | 210 charge cycles | VB-0904 |`, the `python` code fence and the `<svg>` block exactly as written.

**`metadata`:**

| Key | Value | Type |
|-----|-------|------|
| `source` | `drone-maintenance-guide.md` | str |
| `file_type` | `md` | str |
| `page` | `0` | int |
| `title` | `Skylark HX-42 Drone Maintenance Guide` | str |
| `image_refs` | `[{"alt": "Cooling loop diagram", "path": "cooling-loop-diagram.svg"}, {"alt": "Battery bay photo", "path": "images/battery-bay-hx42.png"}]` | str (JSON) |
| `image_count` | `2` | int |
| `inline_svgs` | `["Airworthiness badge \| Badge showing the HX-42 airworthiness status. \| Airworthy until 2027-05-31"]` | str (JSON) |
| `inline_svg_count` | `1` | int |

An inline SVG is reduced to its text: title, description and every label, joined with ` | `.

**Log line:**

```
INFO ai.parsers event=parse.done source=drone-maintenance-guide.md file_type=md documents=1 chars=1409
```

**Edge cases:**

| Input | Output |
|-------|--------|
| No `# ` heading | `title` is `""` |
| No images, no SVG | `image_refs` is `"[]"`, `image_count` is `0`, `inline_svgs` is `"[]"`, `inline_svg_count` is `0` |
| `<svg><text>Gauge G-12</svg>` (invalid XML) | the tags are stripped and the text is kept: `["Gauge G-12"]` |
| File that is not valid UTF-8 | `ParseError: cannot read Markdown <name>: …` |
| Missing file | `ParseError: file not found: …` |

---

## Limitations

- **Nothing is split or cleaned.** One long file is one long Document. The table, code and image links are all in the same text until Phase 3 separates them
- **Images are references, not content.** There is no OCR and no vision model. For `![Battery bay photo](images/battery-bay-hx42.png)` the parser records the alt text and the path. What the photograph shows is not read
- **Linked images are not followed.** `image_refs` holds the path exactly as written. The parser does not open `cooling-loop-diagram.svg` or check that the file exists. If the referenced SVG matters, it has to be parsed separately (see the [SVG limitation](Phase2_2_SVG_Parser_report.md): its arrows are not read either)
- **Only the `![alt](path)` syntax is found.** Reference-style images (`![alt][ref]`), HTML `<img>` tags and plain links to images are not counted
- **The image title is dropped.** In `![alt](path "title")` the quoted title is matched but not stored
- **A code fence is not respected.** Because it is a text search, an `![..](..)` written inside a code fence is also recorded as an image, and a `# comment` line inside a code fence can be taken as the `title` when the file has no real H1
- **`title` is the first `# ` heading only.** A file that starts with `## ` headings, or uses a front-matter `title:`, gets `""`
- **Inline SVG loses its drawing.** The same limit as the SVG parser applies: only the title, description and text labels are kept. Arrows and boxes inside an inline `<svg>` are ignored, so relationships between components are not captured
- **Lists are stored as JSON strings.** A consumer must `json.loads` them. This is the price of keeping metadata Chroma-safe
- **Encoding is UTF-8 only.** Other encodings are reported as `ParseError`

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The tests parse the real mock file `drone-maintenance-guide.md` and small files written to a temporary folder. No fake is needed.
* The full text is compared with the file on disk to prove nothing was changed.
* The test names facts in the file (`MNT-7781`, a table row, a code fence) so a wrong parser would fail on content, not only on counts.

#### What the tests exercise

| Test | Business logic exercised |
|------|--------------------------|
| `test_registry_parses_samples[drone-maintenance-guide.md-…]` | dispatch from the registry; one Document; metadata keys and types; exactly one `parse.done` line |
| `test_markdown_preserves_content_and_collects_metadata` | `page_content` equals the file; `title`; both image refs with alt and path; `image_count`; inline SVG text; `inline_svg_count` |
| `test_malformed_inline_svg_keeps_label` | `.markdown` extension works; a broken `<svg>` falls back to tag stripping and keeps `Gauge G-12`; no heading gives `title == ""` |

---

### 2. Business Decision Flow

#### 2.1 When `parse_markdown(path)` is called

```
require_file(path)                              missing → ParseError "file not found"
   ↓
path.read_text(encoding="utf-8")
   └─ OSError / UnicodeError → ParseError "cannot read Markdown <name>: …"
   ↓
IMAGE_RE.findall(text)    → images = [{"alt", "path"}, …]
SVG_BLOCK_RE.findall(text) → svgs   = [inline_svg_text(block), …]
H1_RE.search(text)        → title   = first "# " heading, or ""
   ↓
metadata = base_metadata(name, "md") + title, image_refs, image_count, inline_svgs, inline_svg_count
   ↓
return log_parse_done([Document(page_content=text, metadata=metadata)], name, "md")
```

#### 2.2 How the three patterns match

| Pattern | Matches | Notes |
|---------|---------|-------|
| `IMAGE_RE` | `![alt](path)` and `![alt](path "title")` | captures alt and path; a space inside the path is not allowed |
| `SVG_BLOCK_RE` | `<svg …> … </svg>`, any case, across lines | non-greedy, so two blocks stay two blocks |
| `H1_RE` | a line starting with `#` and a space or tab | `##` does not match |

#### 2.3 How an inline SVG becomes text

```
inline_svg_text(block)
   ├─ block is valid XML → svg_text_parts() → "title | desc | label | label …" (empty parts skipped)
   └─ block is not valid XML → remove tags with <[^>]+>, collapse whitespace
```

The fallback exists because SVG written by hand inside markdown is often not well-formed.

---

## Code Breakdown

### `ai_service/parsers/markdown_parser.py`

| Symbol | Task | Role |
|--------|------|------|
| `IMAGE_RE` | P2-04 | Finds `![alt](path)` |
| `SVG_BLOCK_RE` | P2-04 | Finds `<svg>…</svg>` blocks |
| `H1_RE` | P2-04 | Finds the first level-1 heading |
| `TAG_RE` | P2-04 | Removes tags in the invalid-SVG fallback |
| `inline_svg_text(block)` | P2-04 | One SVG block to one line of text |
| `parse_markdown(path)` | P2-04 | Reads the file, collects metadata, returns a one-item list |

### Design rules enforced by the code

- **Raw text in, raw text out.** `page_content` is the file content with no edits
- **Chroma-safe metadata.** Lists are JSON strings, counts are ints, nothing is `None`
- **No new dependency.** Standard library only
- **Always one Document.** The list has length 1 for every markdown file

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_p2_file_parsers.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_registry_parses_samples` (Markdown case) | P2-04 / P2-08 | 1 | Dispatch, metadata types, exact log line |
| `test_markdown_preserves_content_and_collects_metadata` | P2-04 | 1 | Raw text kept; title, images and inline SVG recorded |
| `test_malformed_inline_svg_keeps_label` | P2-04 | 1 | Broken inline SVG keeps its text; `.markdown` extension; empty title |

**Total: 3 tests, all offline.**

**Not tested:** an invalid UTF-8 file for `parse_markdown` directly (the route test `test_invalid_utf8_markdown_is_unreadable` covers it through the API), an image inside a code fence, a reference-style image, or a file with several inline SVGs.

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_file_parsers.py -k "markdown or drone" -v -s
```

**Result when this report was written:** the full `test_p2_file_parsers.py` file passed (16 tests).

---

## Integration with Other Phases

**Inputs used:** `require_file`, `base_metadata`, `to_json`, `log_parse_done` from [2.1](Phase2_1_Base_Registry_report.md); `svg_text_parts` from the [SVG parser](Phase2_2_SVG_Parser_report.md).

**Later phases:**
- **P3** reads `image_refs` and `inline_svgs` to build image chunks, and separates the text, table and code parts of `page_content`. It must `json.loads` the two JSON strings
- **P4** stores the metadata with each chunk
- **2.3** returns the Document through `POST /ai/parse`

---

## Commits

### TASK-M1-P2-04 — Markdown parser

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). The Markdown parser was not committed on its own; it is one of seven tasks in this commit.

**Files Created:**
- `ai_service/parsers/markdown_parser.py`
- `tests/test-scripts/test_p2_file_parsers.py` — Markdown tests (shared file)

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), Markdown:** the file is kept whole, and its images and inline SVG are recorded for Phase 3  
✅ **Raw content preserved:** table, code fence and image links are untouched  
✅ **Chroma-safe metadata:** JSON strings for lists, ints for counts  
⚠️ **Image content not read:** references only, no OCR or vision model

**Key principles:**
- **Keep, don't interpret:** the parser records what is in the file and leaves structure to the chunker
- **Be tolerant of hand-written SVG:** invalid XML falls back to plain text
- **One file, one Document**

---

## Summary

**TASK-M1-P2-04** delivers `parse_markdown`: it returns the raw markdown as one Document and records the title, the image references and the inline SVG text in metadata. It does not read what images show and it does not respect code fences. See [2.1](Phase2_1_Base_Registry_report.md) for the shared base, the [SVG report](Phase2_2_SVG_Parser_report.md) for the text reader it reuses, and [Phase2_Overall_report.md](Phase2_Overall_report.md).
