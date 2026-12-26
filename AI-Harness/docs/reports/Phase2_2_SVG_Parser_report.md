# Phase 2.2 — SVG Parser Implementation Report

## Introduction

This report covers the parser that reads text out of `.svg` diagram files:

**Tasks Covered:**
- **TASK-M1-P2-03** — SVG file parser: `parse_svg`, `svg_text_parts`, `svg_to_text` (`ai_service/parsers/svg_parser.py`)

**Key Implementation Details:**
- An SVG is an XML file, so the parser uses `xml.etree.ElementTree` from the standard library. No SVG loader is taught in the course
- It reads three kinds of element and nothing else: the first `<title>`, the first `<desc>`, and every non-empty `<text>` (with the `<tspan>` children inside it)
- It returns **one** `Document` whose text is rebuilt as a short summary, not the XML
- `svg_text_parts` is reused by the Markdown parser to read inline `<svg>` blocks ([Markdown report](Phase2_2_Markdown_Parser_report.md))
- A file that is not valid XML, or whose root is not `<svg>`, raises `ParseError`

## High-Level Architecture

### Where this parser sits in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** This parser is one box in the "file parsers" layer. The registry sends `.svg` files here, and the base supplies `require_file`, `base_metadata`, `to_json` and `log_parse_done` ([2.1 report](Phase2_1_Base_Registry_report.md)).

### What the parser reads from an SVG

```
<svg …>
  <title>Coolant Loop CL-9</title>          ← read (first one only)
  <desc>Fictional cooling loop … </desc>    ← read (first one only)
  <defs><marker …/></defs>                  ← ignored
  <rect …/>                                 ← ignored  (a box)
  <text …>Pump P-204</text>                 ← read     (a label)
  <text …><tspan>1450 rpm</tspan></text>    ← read     (text inside <tspan> is included)
  <line … marker-end="url(#a)"/>            ← ignored  (an arrow)
  <path d="M530 180 V240 …"/>               ← ignored  (an arrow)
</svg>
```

The diagram is drawn by `<rect>`, `<line>` and `<path>`. Only the words reach the output.

---

## Expected Output

For `cooling-loop-diagram.svg` the parser returns one Document.

**`page_content`** (341 characters):

```
SVG diagram: Coolant Loop CL-9
Description: Fictional cooling loop of the Skylark HX-42 ground charger. Pump P-204 pushes coolant through radiator R-17 and back through the charger plate; maximum flow is 12.5 L/min.
Labels:
- Pump P-204
- 1450 rpm
- Radiator R-17
- Charger plate CP-3
- Max flow 12.5 L/min
- Alarm if coolant exceeds 58 degC
```

**`metadata`:**

| Key | Value |
|-----|-------|
| `source` | `cooling-loop-diagram.svg` |
| `file_type` | `svg` |
| `page` | `0` |
| `title` | `Coolant Loop CL-9` |
| `desc` | `Fictional cooling loop of the Skylark HX-42 ground charger. Pump P-204 pushes coolant … 12.5 L/min.` |
| `text_labels` | `["Pump P-204", "1450 rpm", "Radiator R-17", "Charger plate CP-3", "Max flow 12.5 L/min", "Alarm if coolant exceeds 58 degC"]` (a JSON string) |

**Log line:**

```
INFO ai.parsers event=parse.done source=cooling-loop-diagram.svg file_type=svg documents=1 chars=341
```

**Edge cases:**

| Input | Output |
|-------|--------|
| SVG with no `<title>` | `title` is `""` and the text starts `SVG diagram: ` with nothing after the colon |
| SVG with only shapes and no text | `page_content` is `""`, the metadata is still returned, and `event=parse.empty` is logged |
| `<svg><text>open` (broken XML) | `ParseError: invalid SVG broken.svg: …` |
| A well-formed XML file whose root is `<html>` | `ParseError: invalid SVG broken.svg: expected an svg root element` |
| Missing file | `ParseError: file not found: …` |

---

## Limitations

**The parser reads words, not drawing.** Everything in an SVG that is a shape is ignored.

- **Relationships between components are lost.** In an architecture diagram the connections are `<line>` and `<path>` elements (often with an arrowhead set by `marker-end`). The parser does not read them, so it cannot tell that the Pump feeds the Radiator or which way an arrow points. The six labels above come out as a flat list with no order that means "flows to". The only relationship in the output is whatever the author wrote in `<desc>`. If a diagram has no description, its structure is not in the Document at all
- **Components are not separated from notes.** `Pump P-204` (a box name) and `Alarm if coolant exceeds 58 degC` (a free note) are both just labels. The parser does not know which text belongs inside which `<rect>`
- **Only the first `<title>` and first `<desc>` are kept.** A `<title>` placed inside a shape (a tooltip in many exported diagrams) is skipped
- **Text drawn as outlines is invisible.** Some tools convert text to `<path>` shapes when exporting. Those words are not `<text>` elements and cannot be read
- **No OCR and no vision model.** An SVG that embeds a raster `<image>` (a PNG inside the SVG) gives no text from that image
- **Reading order is document order.** Labels appear in the order they sit in the file, not left-to-right or top-to-bottom on the canvas
- **`<foreignObject>` content** (HTML embedded in an SVG, used by some diagram tools) is not read unless its words happen to be in `<text>` elements

**What would be needed to recover relationships** (not implemented; a later milestone): read the `<rect>` boxes and `<line>` / `<path>` end points, assign each `<text>` to the box that contains it, and match each arrow's start and end to the nearest box. Diagram tools that export grouped, named elements make this easier than raw coordinates.

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The tests parse the real mock file `cooling-loop-diagram.svg` and small SVG files written to a temporary folder. No fake is needed because the parser touches only the local disk.
* The log is read through `caplog`.
* Content assertions use distinctive codes (`Coolant Loop CL-9`, `Pump P-204`, `1450 rpm`) so a wrong match is unlikely.

#### What the tests exercise

| Test | Business logic exercised |
|------|--------------------------|
| `test_registry_parses_samples[cooling-loop-diagram.svg-…]` | dispatch from the registry, metadata keys and types, exactly one `parse.done` line |
| `test_svg_extracts_title_description_and_tspan` | text starts with the title; `desc` is in metadata; `text_labels` order; text inside `<tspan>` is kept |
| `test_empty_svg_logs_warning` | an SVG with no text gives `""` and logs `parse.empty` |
| `test_invalid_svg_reports_parse_error[<svg><text>open]` | broken XML becomes `ParseError` with the file name |
| `test_invalid_svg_reports_parse_error[<html></html>]` | a non-SVG root becomes `ParseError` |

---

### 2. Business Decision Flow

#### 2.1 When `parse_svg(path)` is called

```
require_file(path)                    missing → ParseError "file not found"
   ↓
ET.parse(path).getroot()
   ├─ XML error / OS error / bad value → ParseError "invalid SVG <name>: …"
   └─ root tag (namespace removed) is not "svg" → ParseError "… expected an svg root element"
   ↓
svg_text_parts(root)                  {title, desc, labels}
   ↓
Document(page_content = svg_to_text(parts), metadata = base + title + desc + text_labels)
   ↓
log_parse_done                        parse.done (and parse.empty if no text)
```

#### 2.2 How `svg_text_parts` reads the tree

For every element in document order, with the XML namespace removed from the tag name (`{http://www.w3.org/2000/svg}text` becomes `text`):

| Element | Rule |
|---------|------|
| `title` | keep the text of the first one; later ones are skipped |
| `desc` | keep the text of the first one; later ones are skipped |
| `text` | keep its text if it is not empty; append to `labels` |
| anything else | skipped |

Text is gathered with `itertext()`, so `<text><tspan>1450 rpm</tspan></text>` gives `1450 rpm`, and runs of whitespace are collapsed to single spaces. The namespace is stripped, so an SVG written without `xmlns` works the same.

#### 2.3 How `svg_to_text` builds the text

If all three parts are empty it returns `""`, which lets the empty-result warning fire. Otherwise it writes `SVG diagram: <title>`, `Description: <desc>`, `Labels:` and one `- <label>` line per label.

---

## Code Breakdown

### `ai_service/parsers/svg_parser.py`

| Symbol | Task | Role |
|--------|------|------|
| `SvgText` | P2-03 | `TypedDict` with `title`, `desc` and `labels` |
| `_local_name(tag)` | P2-03 | Removes the `{namespace}` prefix from a tag |
| `svg_text_parts(root)` | P2-03 | Walks the tree and returns the three parts. Reused by the Markdown parser |
| `svg_to_text(parts)` | P2-03 | Builds the summary text, or `""` when nothing was found |
| `parse_svg(path)` | P2-03 | Reads the file, validates the root, builds the Document and logs |

### Design rules enforced by the code

- **Standard library only.** `xml.etree.ElementTree`; nothing to install, and Python's `ElementTree` does not fetch external entities
- **One Document per file.** The diagram is not split
- **Namespace-blind.** Tag names are compared without their namespace
- **Errors are named.** XML failures become `ParseError` with the file name

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_p2_file_parsers.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_svg_extracts_title_description_and_tspan` | P2-03 | 1 | Title, description, label order and `<tspan>` text |
| `test_empty_svg_logs_warning` | P2-03 | 1 | Empty text gives `""` and the warning |
| `test_invalid_svg_reports_parse_error` | P2-03 | 2 | Broken XML and a wrong root both give `ParseError` |
| `test_registry_parses_samples` (SVG case) | P2-03 / P2-08 | 1 | Dispatch and the exact `parse.done` line |

**Total: 5 tests, all offline.**

**Not tested:** a `<title>` nested inside a shape, text converted to paths, an embedded raster `<image>`, or `<foreignObject>`. The limitations above describe these cases from reading the code, not from a test.

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_file_parsers.py -k "svg or cooling" -v -s
```

**Result when this report was written:** the full `test_p2_file_parsers.py` file passed (16 tests).

---

## Integration with Other Phases

**Inputs used:** `require_file`, `base_metadata`, `to_json`, `log_parse_done` from [2.1](Phase2_1_Base_Registry_report.md); mock file `cooling-loop-diagram.svg`.

**Later phases:**
- The **Markdown parser** imports `svg_text_parts` to read `<svg>` blocks written inside a `.md` file
- **P3** can chunk the summary text; `text_labels` is a JSON string, so it must be decoded with `json.loads` before use
- A **Markdown image reference** such as `![Cooling loop diagram](cooling-loop-diagram.svg)` is only recorded in `image_refs`; the SVG file it names is not parsed automatically

---

## Commits

### TASK-M1-P2-03 — SVG file parser

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). The SVG parser was not committed on its own; it is one of seven tasks in this commit.

**Files Created:**
- `ai_service/parsers/svg_parser.py`
- `tests/test-scripts/test_p2_file_parsers.py` — SVG tests (shared file)

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), SVG:** diagram text becomes a searchable Document with title, description and labels  
✅ **`<tspan>` handled:** text split across child elements is joined  
✅ **Safe failure:** invalid XML or a wrong root gives a named `ParseError`  
⚠️ **Diagram structure not captured:** arrows and boxes are ignored, so relationships between components are not in the output (see Limitations)

**Key principles:**
- **Words only:** the parser keeps what a diagram says and drops how it is drawn
- **Standard library:** no extra dependency
- **Honest output:** an SVG with no text returns an empty Document and a warning, not an invented description

---

## Summary

**TASK-M1-P2-03** delivers `parse_svg`: it reads the first title, the first description and all text labels of an SVG and returns one Document, with the labels also stored as a JSON string in metadata. It cannot represent the connections between components, because connecting lines are shapes and not text. Details of the shared base are in [2.1](Phase2_1_Base_Registry_report.md); see also [Phase2_Overall_report.md](Phase2_Overall_report.md).
