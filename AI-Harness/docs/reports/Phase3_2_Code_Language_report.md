# Phase 3.2 — Code Language Chunking Implementation Report

## Introduction

This report covers the strategy that splits **source-code files** at class and function boundaries:

**Tasks Covered:**
- **TASK-M1-P3-08** — Chunking by programming language: `chunk_by_language`, `resolve_language`, `language_from_source`, `split_code`, `ALIASES` (`ai_service/chunking/code_language.py`)

**Key Implementation Details:**
- It takes the `Document` of a code file (`.py`, `.js`, …) and returns **code chunks**. Each chunk is a whole class, a whole function, or a few small definitions packed together. A definition is not cut in the middle while it fits `chunk_size`
- The main tool is **`RecursiveCharacterTextSplitter.from_language(Language.PYTHON / Language.JS, …)`** from `langchain_text_splitters`. It uses a list of separators written for that language, such as `\nclass `, `\ndef ` and `\nfunction `. Course source: *rag-with-langchain.md, "By language type"*
- The language comes from the `source` file suffix, or from an explicit `language=` argument. `ALIASES` maps names such as `py`, `js`, `jsx`, `ts`, `c#` to a `Language` value
- An unknown language raises `ValueError`. It never guesses
- `split_code` is also used by the composite strategy, [Phase3_3_Composite_Code_Mixed_report.md](Phase3_3_Composite_Code_Mixed_report.md), for code inside markdown fences. There, an unknown language falls back to plain text splitting
- Every chunk gets `content_type="code"` and `language=<Language value>` through `make_chunk`

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This is one box in the "3.2 strategies" layer of [Phase3_Overall_report.md](Phase3_Overall_report.md). It is the strategy for files that are **only code**. It imports `make_chunk`, `split_plain_text` and `log_done` from `base.py`. It does not use `patterns.py`, because a code file has no markdown to find. The composite strategy ([3.3](Phase3_3_Composite_Code_Mixed_report.md)) reuses `resolve_language` and `split_code` from this module.

### What the strategy does to a document

```
sample_inventory.py  (one Document, source = "sample_inventory.py")
   │  language_from_source("sample_inventory.py") → Language.PYTHON
   ▼
RecursiveCharacterTextSplitter.from_language(PYTHON, chunk_size=400, chunk_overlap=0)
   │  separators: "\nclass " → "\ndef " → "\n\tdef " → "\n\n" → "\n" → " " → ""
   ▼
[ imports + SeedPacket ] [ class GreenhouseInventory ] [ restock_alert + price_with_vat ]
   │  make_chunk(..., content_type="code", language="python")
   ▼
3 Documents
```

---

## Expected Output

Input: `AI/tests/test-scripts/samples/sample_inventory.py` and `sample_cart.js`. The tests read them as UTF-8 and wrap them in one `Document` with `source` and `file_type`.

### Python sample, `chunk_size=400` → 3 chunks

**Chunk 0** (212 chars): module docstring, import and the dataclass.

```
"""Mock source file for Phase 3 language chunking tests. Not a test module."""
from dataclasses import dataclass


@dataclass
class SeedPacket:
    sku: str
    variety: str
    grams: int
    price_crowns: float
```

**Chunk 1** (386 chars): the whole class, all four methods kept together.

```
class GreenhouseInventory:
    """Stock of seed packets at the Thornfield Greenhouse shop."""

    def __init__(self):
        self.packets = {}

    def add_packet(self, packet):
    …
    def total_grams(self):
        return sum(p.grams for p in self.packets.values())
```

**Chunk 2** (278 chars): two small top-level functions packed together.

```
def restock_alert(inventory, minimum_grams=500):
    """Return True when the greenhouse holds less seed than the minimum."""
    return inventory.total_grams() < minimum_grams


def price_with_vat(packet, vat_rate=0.25):
    return round(packet.price_crowns * (1 + vat_rate), 2)
```

**Metadata of chunk 1** (the other two differ only in `chunk_index`):

| Key | Value | Type |
|-----|-------|------|
| `source` | `sample_inventory.py` | str |
| `file_type` | `py` | str |
| `content_type` | `code` | str |
| `strategy` | `code_language` | str |
| `chunk_index` | `1` | int |
| `section` | `""` | str |
| `language` | `python` | str |

### JavaScript sample, `chunk_size=300` → 4 chunks

| Chunk | Chars | Starts with | Contains |
|-------|-------|-------------|----------|
| 0 | 75 | `// Mock source file for Phase 3 language chunking tests…` | the header comment only |
| 1 | 272 | `class MoonberryCart {` | constructor, `addItem`, `itemCount`, closing `}` |
| 2 | 193 | `function applyMoonberryCoupon(` | the function and `const shippingFee = …` |
| 3 | 121 | `function checkoutSummary(` | the last function |

Metadata is the same as above except `file_type` is `js` and `language` is `js` (the value of `Language.JS`). Chunk 1 in full:

```
class MoonberryCart {
  constructor(customerId) {
    this.customerId = customerId;
    this.items = [];
  }
  …
}
```

### Explicit language, no suffix

`Document("def ping():\n    return 'pong'\n", source="snippet.txt")` with `language="python"` gives one chunk of 29 chars, `language="python"`. The `snippet.txt` suffix is ignored.

**Log line:**

```
INFO ai.chunking event=chunk.done strategy=code_language input_docs=1 chunks=3
```

**Parameters:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `documents` | required | list of `Document`; `source` metadata names the file |
| `language` | `None` | name or alias (`"py"`, `"js"`); overrides the suffix |
| `chunk_size` | `400` | target maximum characters per chunk |
| `chunk_overlap` | `0` | overlap between chunks; `0` so code is not repeated |

**Edge cases:**

| Input | Output |
|-------|--------|
| `source="query.sql"`, no `language` | `ValueError: cannot detect programming language of 'query.sql'; pass language=` |
| `language="sql"` (not in `ALIASES`) | same `ValueError` |
| `language="PY"` | works; names are lower-cased and stripped |
| `source="x/y.tsx"` or `Makefile` | `ValueError` (`tsx` is not in `ALIASES`; no suffix) |
| `chunk_size=1000` on the Python sample | 1 chunk (everything fits) |
| `chunk_size=150` on the Python sample | 9 chunks; the class is cut at its methods |
| Empty list | `[]` and a `chunks=0` log line |

---

## Limitations

- **4-space methods are not a separator.** The Python separator list is `\nclass `, `\ndef `, `\n\tdef `, `\n\n`, `\n`, space. Methods written with 4 spaces are not matched by `\n\tdef `. So a class stays **whole while it fits `chunk_size`**. Only when the class is too big do the `\n\n` and `\n` separators cut it, usually between methods but not guaranteed
- **Small definitions are packed together.** `restock_alert` and `price_with_vat` share one chunk, the same way short paragraphs do. A chunk is not "one function"
- **Header lines travel with the first definition.** Imports, the module docstring and decorators land in chunk 0 with the first class
- **A big function is cut by size.** If one function is longer than `chunk_size`, it is split at blank lines and lines, and the pieces lose the `def` line
- **No syntax parsing.** The splitter looks for text separators. It does not understand code, so a `def` inside a string at the start of a line can also be treated as a boundary
- **Language list is fixed.** Only the names in `ALIASES` are accepted (`tsx` and `sql` are not). Add a line to `ALIASES` to support one more
- **`language` metadata holds the `Language` enum value**, not the alias. `.js` files give `js`, `.py` files give `python`
- **Windows CRLF.** `Path.read_text(encoding="utf-8")` does not change `\r\n`. The tests use files with `\n`. A file with `\r\n` has separators like `\r\nclass ` that the list does not contain, so it falls to the weaker separators. Normalise newlines in the parser if this matters

---

## Detailed Design

### 1. Test

#### Testing strategy

* The tests read the two real sample files from `AI/tests/test-scripts/samples/`. No fake is needed and no network is used
* They check **where the cuts fall**: which text each chunk starts with and contains. A wrong splitter would fail on content, not only on the count
* Metadata is checked for every chunk, including `is_chroma_safe`
* The error path and the explicit `language=` override each have their own test

#### What the tests exercise

| Test | Exercised |
|------|-----------|
| `test_python_file_splits_at_class_and_def` | 3 chunks; chunk 0 holds `class SeedPacket:`; chunk 1 starts with `class GreenhouseInventory:` and holds `def total_grams(self):`; chunk 2 starts with `def restock_alert(` and holds `def price_with_vat(`; `content_type`, `language`, `strategy` on all; Chroma-safe; exact `chunk.done` log line |
| `test_javascript_file_splits_at_class_and_function` | 4 chunks; chunk 1 is the whole class and ends with `}`; chunk 2 starts with `function applyMoonberryCoupon(` and holds `const shippingFee`; chunk 3 starts with `function checkoutSummary(`; language is `js` for all |
| `test_unknown_language_raises` | a `.sql` source raises `ValueError` with "cannot detect programming language" |
| `test_explicit_language_overrides_file_suffix` | `snippet.txt` with `language="python"` gives `language == "python"` |

#### How to run

From the `AI-Harness` folder in PowerShell:

```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_code_language.py -s -v
```

- `-v` prints one line per test
- `-s` shows `print()` output. Each test prints `format_chunks(chunks)`: for every chunk a header (`--- chunk 1 | code | 386 chars`), its content, and its metadata as sorted JSON

**Result when this report was written:** 4 passed. Running with the composite tests (`test_chunk_code_mixed.py`) gives 7 passed in 0.23 s.

---

### 2. Implementation

#### 2.1 `chunk_by_language(documents, language=None, chunk_size=400, chunk_overlap=0)`

**Step 1: read the source name.**

```python
source = str(doc.metadata.get("source", ""))
```

The parser put the file name here. A missing `source` becomes `""`.

**Step 2: choose the language.**

```python
lang = resolve_language(language) if language else language_from_source(source)
if lang is None:
    raise ValueError(f"cannot detect programming language of {source!r}; pass language=")
```

An explicit `language=` wins. Otherwise the suffix decides. If neither works, the call fails loudly. This is on purpose: splitting code as plain text without telling the caller would give weak chunks and hide the problem.

**Step 3: split.**

```python
for i, piece in enumerate(split_code(doc.page_content, lang, chunk_size, chunk_overlap)):
```

`split_code` returns a list of strings, in file order.

**Step 4: wrap each piece.**

```python
chunks.append(make_chunk(doc, piece, STRATEGY, i, content_type="code", language=lang.value))
```

`make_chunk` copies the parent metadata (`source`, `file_type`) and adds `content_type`, `strategy`, `chunk_index`, `section`, `language`.

**Step 5: log and return.**

```python
return log_done(STRATEGY, documents, chunks)
```

One `chunk.done` line is written for the whole call.

#### 2.2 `split_code(code, language, chunk_size, chunk_overlap)`

```python
if language is None:
    return split_plain_text(code, chunk_size, chunk_overlap)
splitter = RecursiveCharacterTextSplitter.from_language(
    language, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
return splitter.split_text(code)
```

> **Main API call — `RecursiveCharacterTextSplitter.from_language(language, chunk_size=…, chunk_overlap=…)`**
> - **Library:** `langchain_text_splitters`. **Course source:** *rag-with-langchain.md, "By language type — keeps class and function definitions together"*
> - **Arguments:** a `Language` enum value (`Language.PYTHON`, `Language.JS`, …), `chunk_size`, `chunk_overlap`
> - **Returns:** a `RecursiveCharacterTextSplitter` whose separator list is the one for that language. `splitter.split_text(code)` then returns `list[str]`
> - **Separators it uses** (checked by running `get_separators_for_language`):
>   - PYTHON: `\nclass `, `\ndef `, `\n\tdef `, `\n\n`, `\n`, space, empty
>   - JS: `\nfunction `, `\nconst `, `\nlet `, `\nvar `, `\nclass `, `\nif `, `\nfor `, `\nwhile `, `\nswitch `, `\ncase `, `\ndefault `, `\n\n`, `\n`, space, empty
> - **How it works:** it tries the first separator. Pieces that are still too big are cut with the next separator, and so on. Small neighbouring pieces are merged back up to `chunk_size`. This is why a short function can share a chunk with the next one

The `language is None` branch is for the composite strategy. A fence such as ```` ```sql ```` has no known language, and `split_code` then uses `split_plain_text`. `chunk_by_language` never reaches this branch because it raises first.

#### 2.3 `resolve_language(name)` and `language_from_source(source)`

```python
def resolve_language(name):
    return ALIASES.get((name or "").strip().lower())

def language_from_source(source):
    return resolve_language(PurePath(source).suffix.lstrip("."))
```

- `resolve_language` lower-cases and strips the name, then looks it up in `ALIASES`. It returns `None` for `None`, `""` or an unknown name
- `language_from_source` takes the suffix of the path (`PurePath`, no disk access) and resolves it. `a.py` → PYTHON, `a.jsx` → JS, `Makefile` → `None`

#### 2.4 `ALIASES`

A plain `dict` of 22 names. Several names point to one value (`python` and `py`; `javascript`, `js`, `jsx`). It covers Python, JS, TS, Java, Go, Rust, C++, C#, PHP, Ruby, HTML and Markdown.

---

## Code Breakdown

### `ai_service/chunking/code_language.py`

| Symbol | Task | Role |
|--------|------|------|
| `STRATEGY` | P3-08 | The string `"code_language"` written to `metadata.strategy` |
| `ALIASES` | P3-08 | Name or suffix → `Language` value |
| `resolve_language(name)` | P3-08 | Alias lookup; `None` if unknown |
| `language_from_source(source)` | P3-08 | Language from the file suffix |
| `split_code(code, language, size, overlap)` | P3-08 | Language splitter, or plain text if `language` is `None`. Shared with 3.3 |
| `chunk_by_language(...)` | P3-08 | The strategy: detect, split, wrap, log |

### Design rules enforced by the code

- **Fail loudly on an unknown language.** `ValueError`, not a silent fallback
- **No overlap by default.** Repeating lines of code would confuse retrieval
- **Language-aware, not syntax-aware.** Text separators only; no parser dependency
- **Chroma-safe metadata.** Only str and int values (checked in the test)
- **Reusable pieces.** `resolve_language` and `split_code` are public so the composite strategy does not copy them

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_chunk_code_language.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_python_file_splits_at_class_and_def` | P3-08 | 1 | Cut points, packing, metadata, log line |
| `test_javascript_file_splits_at_class_and_function` | P3-08 | 1 | JS separators; class kept whole |
| `test_unknown_language_raises` | P3-08 | 1 | Error on unknown language |
| `test_explicit_language_overrides_file_suffix` | P3-08 | 1 | `language=` beats suffix |

**Total: 4 tests, all offline.**

**Not tested:** a class larger than `chunk_size` (cut at `\n\n`/`\n`), a function larger than `chunk_size`, aliases other than `py` and `js`, a non-zero `chunk_overlap`, CRLF files, an empty document, and `split_code(..., None, …)` directly (the composite tests reach it only through a known tag).

**Run tests:**
```powershell
cd AI
..\.venv\Scripts\python -m pytest tests\test-scripts\test_chunk_code_language.py -s -v
```

**Result when this report was written:** 4 passed.

---

## Integration with Other Phases

**Inputs used:** `make_chunk`, `split_plain_text`, `log_done` from `base.py` ([Phase3_Overall_report.md](Phase3_Overall_report.md)). Input `Document`s come from the Phase 2 parsers; `source` must carry the file name.

**Later phases:**
- **3.3** [composite code_mixed](Phase3_3_Composite_Code_Mixed_report.md) imports `resolve_language` and `split_code` for fenced code in markdown
- **3.4** the exposure layer lists this strategy and passes `language` and the size arguments through
- **P4** stores each chunk with its `language` and `content_type`, so a query can filter on code

---

## Commits

### TASK-M1-P3-08 — Chunking by programming language

**Commit:** `9631d74`

**Files Created:**
- `ai_service/chunking/code_language.py`
- `tests/test-scripts/test_chunk_code_language.py`
- `tests/test-scripts/samples/sample_inventory.py`
- `tests/test-scripts/samples/sample_cart.js`

---

## Objectives Achieved

✅ **M1-R12 (code chunks), part 1:** code files are split at class and function boundaries  
✅ **Language detection:** from the suffix or an explicit name, with aliases  
✅ **Reusable:** `resolve_language` and `split_code` serve the composite strategy  
✅ **Chroma-safe metadata** with `content_type="code"` and `language`  
⚠️ **Not syntax-aware:** 4-space methods are not separators, and small definitions share a chunk

**Key principles:**
- **Use the library's language separators** instead of hand-written rules
- **Be explicit:** unknown language is an error
- **Keep code whole** while it fits the size

---

## Summary

**TASK-M1-P3-08** delivers `chunk_by_language`. It picks the language from the file suffix or an argument and splits with `RecursiveCharacterTextSplitter.from_language`, so classes and functions stay together while they fit `chunk_size`. The Python sample gives 3 chunks and the JS sample gives 4. The 4 tests pass. See [Phase3_Overall_report.md](Phase3_Overall_report.md) for the shared base and [Phase3_3_Composite_Code_Mixed_report.md](Phase3_3_Composite_Code_Mixed_report.md) for the reuse of `split_code`.
