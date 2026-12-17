# Phase 2 — Tools to Read and Parse Documents

Plan: `m1-parse-documents-into-langchain-documents`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

---

## 1. Introduction

### What this phase does

Phase 2 covers **M1-R07**. It adds the package `AI/ai/parsers/`. The package turns a local file or a web URL into a list of LangChain `Document` objects. Each `Document` carries the Phase 0 metadata `source`, `file_type` and `page`.

| Input | Parser | API used | Course note |
|---|---|---|---|
| Markdown with `![alt](path)` images and inline `<svg>` | `parse_markdown` | `pathlib`, `re`, `xml.etree.ElementTree` (stdlib) | none: **no markdown loader is taught**, so it uses stdlib |
| `.svg` diagram | `parse_svg` | `xml.etree.ElementTree` (stdlib) | none: **no SVG loader is taught**, so it uses stdlib |
| `.pdf` | `parse_pdf` | `PyPDFLoader(path).load()` | `rag-with-langchain.md` §1.2 |
| `.html` / `.htm` file | `parse_html` | `UnstructuredHTMLLoader(file_path=…).load()` | `rag-with-langchain.md` §1.2 |
| `http(s)://` URL | `parse_website` | `requests.request("GET", url, …)` + `raise_for_status()` + timeout, then `tempfile` + `UnstructuredHTMLLoader` | `develop-ai-systems-with-openai.md` §3.4 and `rag-with-langchain.md` §1.2 |
| any of the above | `parse(path_or_url)` | dict registry keyed by file extension | `python-basics.md` §2 (dict) |

There is **no OCR and no vision model**. A raster image (`.png`, `.jpg`) is not parsed. Its markdown reference is recorded as metadata only. A scanned PDF page gives empty text, and the parser logs `event=parse.empty`.

The parsers do not split anything. A markdown file stays **one** Document that holds the raw markdown (text, table, code fence, image links and `<svg>` block). The parser records the image references and the inline SVG text in metadata as **JSON strings**, because Chroma metadata cannot hold lists. Splitting the text, image, table and code parts into separate chunks is **Phase 3's job** (M1-R09, M1-R10, M1-R12).

### Inputs from other phases

| From | What | Used by |
|---|---|---|
| P0-01 / P0-03 | `AI/ai/` package, `AI/pytest.ini`, `.venv` with `langchain-community`, `pypdf`, `unstructured`, `requests`, `fastapi` | all tasks |
| P0-05 | `ai/logging_setup.py`, logger name `ai.parsers`, `event=…` format | P2-02 |
| P0-06 | `ai/api/app.py` `create_app()` | P2-09 (adds one `include_router` line) |
| P0-02 | `ai.config.HARNESS_ROOT` | P2-09 (path guard) |
| P1B | **not needed**. P1B also edits `ai/api/app.py`, but only one import line and one `include_router` line, so the merge is trivial | — |

### Outputs of this phase

| Output | Consumed by |
|---|---|
| `ai.parsers.parse(path_or_url) -> list[Document]` | P3 chunkers (input Documents), P4 embed pipeline (`parse → chunk → add`) |
| Per-format functions `parse_markdown`, `parse_svg`, `parse_pdf`, `parse_html`, `parse_website` | P3 tests (e.g. P3 reads `image_refs` / `inline_svgs` for M1-R09) |
| `ParseError`, `UnsupportedFormatError`, `FetchError` | P4 embed route (maps them to HTTP errors) |
| `POST /ai/parse` (Phase 0 §3.4) | manual checks with curl; backend `ai_client` later |
| Mock assets in `AI/tests/test-assets/p2-parsers/` | P2 tests; P3 may reuse the markdown file |

### Data-flow diagram

![Phase 2 parser flow](../../../assets/phase-2-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **2.1 Foundation** | P2-01 mock assets + test helper · P2-02 parser base (errors, metadata, log line) | P2-01 and P2-02 run in parallel |
| **2.2 File parsers** | lane A: P2-03 SVG → P2-04 Markdown (reuses the SVG text extractor) · lane B: P2-05 PDF · lane C: P2-06 HTML → P2-07 Website (reuses the HTML loader + title helper) | the three lanes run **in parallel** after 2.1 |
| **2.3 Integration** | P2-08 registry `parse()` → P2-09 `POST /ai/parse` | sequential, after all of 2.2 |

Phase 2 depends only on Phase 0. It can run in parallel with Phase 1A and Phase 1B.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P2-01 | Mock parser assets and test helper | M1-R07 | AI-17, AI-18 |
| TASK-M1-P2-02 | Parser base: errors, metadata, log line | M1-R07 | AI-17, AI-23.5 (log format) |
| TASK-M1-P2-03 | SVG file parser | M1-R07 | AI-17 |
| TASK-M1-P2-04 | Markdown parser with images and inline SVG | M1-R07 | AI-17 |
| TASK-M1-P2-05 | PDF parser | M1-R07 | AI-17 |
| TASK-M1-P2-06 | HTML file parser | M1-R07 | AI-17 |
| TASK-M1-P2-07 | Website fetch parser | M1-R07 | AI-18 |
| TASK-M1-P2-08 | Parser registry `parse(path_or_url)` | M1-R07 | AI-17, AI-18 |
| TASK-M1-P2-09 | `POST /ai/parse` route | M1-R07 | AI-17, AI-18 |

### Contract extensions (additions to Phase 0 §3; nothing is renamed)

| # | Extension | Why |
|---|---|---|
| E1 | `page` is set on **every** P2 Document: the 0-based page number for PDF, and `0` for single-document formats | Every chunk then has the same keys, so Chroma filters on `page` work for all formats |
| E2 | `source` = file **name** for files (as in the Phase 0 example `policy.md`) and the **full URL** for web pages | Phase 0 §3.7 example; a URL has no file name |
| E3 | md metadata: `title` (first `# ` heading or `""`), `image_refs` (JSON `[{"alt","path"}]`), `image_count` (int), `inline_svgs` (JSON list of strings), `inline_svg_count` (int) | Image and SVG data travels to P3 without lists in metadata |
| E4 | svg metadata: `title`, `desc` (str), `text_labels` (JSON list of strings) | AI-17 diagrams |
| E5 | html metadata: `title` | Mirrors web metadata |
| E6 | web metadata: `url`, `domain` (host name, lower case), `fetch_date` (UTC ISO-8601, seconds), `title` | AI-18 "URL, fetch date, page title, domain" |
| E7 | `POST /ai/parse` error codes: `400` (both or neither of `path`/`url`, or a non-http `url`) · `403` (path outside the repo root) · `415` (unsupported extension) · `422` (file missing or unreadable) · `502` (fetch failed) | §3.4 lists only the success shape |
| E8 | `path` in `POST /ai/parse` may be absolute, or relative to the **repo root** (the same form as `DocumentOut.path`, e.g. `Knowledge/User-Workspace/alice/uploads/policy.md`). It must resolve inside the repo root | Stops a caller from reading arbitrary files |
| E9 | Log lines `event=parse.done …` (INFO), `event=parse.empty …` (WARNING), `event=web.fetched url=… status=… html_chars=…` (INFO) on logger `ai.parsers` | §3.6 convention |
| E10 | Exceptions `ParseError` ⊃ `UnsupportedFormatError`, `FetchError` in `ai.parsers.base` | Callers (P4) map them to HTTP codes |

### Course-scope notes

- **`requests`**: the course teaches `requests.request("GET", url, params=…)` (`develop-ai-systems-with-openai.md` §3.4). The same section says to handle `raise_for_status()` and timeouts. This plan uses exactly `requests.request("GET", …)` and does **not** use `requests.get`, which is the same call under a different name. The `headers={"User-Agent": …}` and `timeout=` arguments, and catching `requests.RequestException`, are the smallest additions needed for a safe fetch. They are listed here as slightly beyond the notes.
- **`Document(page_content=…, metadata=…)`**: the notes show `Document` objects only as loader output (`rag-with-langchain.md` §1.2). Building them directly is required by Phase 0 §3.7, because markdown and SVG have no taught loader.
- **`WikipediaLoader`** (`graph-rag-with-langchain.md`) is **not used**. It only loads Wikipedia articles and needs the extra `wikipedia` package. The generic website fetch covers AI-18.
- **No boilerplate stripping** (AI-17 asks for a "readability algorithm"): no such API is taught. `UnstructuredHTMLLoader` output is used as-is. The mock pages contain `<nav>` and `<footer>`, so the printed test output shows what the loader keeps. Better cleaning belongs to a later milestone.
- **Deferred from AI-18**: robots.txt, rate limiting, re-fetch schedule, PDF or YouTube links, and domain trust classes. M1 fetches HTML pages only.
- **Route is a plain `def`**, not `async def`. `requests` and the loaders block, and `python-basics.md` §4 warns that a blocking call inside `async def` freezes all tasks. FastAPI runs a `def` route in its thread pool.

---

## 2. Mock test data (already created during planning)

Folder `AI-Harness/AI/tests/test-assets/p2-parsers/`. All content is fictional, and each file has distinctive codes and numbers.

| File | Contents | Facts tests assert |
|---|---|---|
| `drone-maintenance-guide.md` | H1 + H2 headings, a pipe table, 2 image refs (one `.svg`, one `.png` with a title attribute), one inline `<svg>` (title, desc, text), one fenced `python` block | `MNT-7781`, `3.7 Nm`, `RB-1129`, `| Volta-9 battery | 210 charge cycles | VB-0904 |`, `Airworthy until 2027-05-31`, `Ilse Varga`; raw text = **1409 chars** |
| `cooling-loop-diagram.svg` | `<title>`, `<desc>`, 6 `<text>` labels (one uses `<tspan>`) | `Coolant Loop CL-9`, `Pump P-204`, `1450 rpm`, `Radiator R-17`, `Max flow 12.5 L/min`, `58 degC`; parsed text = **341 chars** |
| `quarterly-safety-report.pdf` | 3 text pages (Helvetica), generated by `AI/tests/test-scripts/samples/make_mock_pdf.py` (stdlib only) | page 0 `QSR-2026-Q3`, `0.42 per 1000 flight hours`; page 1 `B-5519`; page 2 `14 March 2027`, `AUD-8842`; pypdf text = 169 + 130 + 108 = **407 chars** |
| `harbor-ops-handbook.html` | `<title>`, `<nav>`, h1/h2, a `<table>`, `<footer>` | title `Harborline Dock Operations Handbook`, `Dock 14 opens at 05:40`, `Osprey-2`, `18 tonnes`, `0800-414-227` |
| `website-lumen-tides.html` | saved "website" served by the mocked fetch: `<title>`, header/nav, article, list, footer | title `Lumen Tides Observatory - Night Schedule`, `Telescope LT-6 opens its dome at 21:05`, `aurora index is 7.3`, `LT6-2290`, `Halcyon-4` |

**PDF verification (done during planning):** `make_mock_pdf.py` was run with `.venv-x64` (Python 3.12.10). The output was opened with `pypdf.PdfReader(…, strict=True)` (pypdf 6.19.0, warnings as errors): 3 pages, and each page's text matched exactly. To regenerate it, run from `AI-Harness/`:

```powershell
.\.venv\Scripts\python AI\tests\test-scripts\samples\make_mock_pdf.py
# wrote …\AI\tests\test-assets\p2-parsers\quarterly-safety-report.pdf (1570 bytes, 3 pages)
```

**Running the tests:** every test file prints each Document's content and metadata, so run with `-s`. Run from `AI-Harness/`; pytest finds `AI/pytest.ini` (`pythonpath = .`):

```powershell
.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_<name>.py -v -s
```

---

## 3. Tasks

### TASK-M1-P2-01 — Mock parser assets and test helper

- **Objective:** commit the mock documents, the PDF generator and one shared test helper.
- **Files:**
  - already created: `AI/tests/test-assets/p2-parsers/*` (5 files above), `AI/tests/test-scripts/samples/make_mock_pdf.py`
  - create `AI/tests/test-scripts/p2_helpers.py`. It is not a `test_*.py` file, so pytest does not collect it. Pytest's default `prepend` import mode puts the test folder on `sys.path`, so `from p2_helpers import …` works. The helper lives here and not in `conftest.py`, which other phases also edit.

```python
# AI/tests/test-scripts/p2_helpers.py
"""Shared helpers for Phase 2 parser tests."""
from pathlib import Path

import requests

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p2-parsers"


def show(docs) -> None:
    """Print every Document so `pytest -s` shows what the parser produced."""
    for i, d in enumerate(docs):
        print(f"\n--- document {i} ---\n{d.page_content}\nmetadata={d.metadata}")


class FakeResponse:
    """Stands in for requests.Response; tests never touch the network."""

    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Client Error")
```

- **Tests:** asset sanity checks, plus a check that the PDF generator still works:

```python
# AI/tests/test-scripts/test_p2_assets.py
import runpy
import xml.etree.ElementTree as ET

from p2_helpers import ASSETS


def test_all_assets_exist():
    names = {p.name for p in ASSETS.iterdir()}
    print(sorted(names))
    assert {"drone-maintenance-guide.md", "cooling-loop-diagram.svg", "quarterly-safety-report.pdf",
            "harbor-ops-handbook.html", "website-lumen-tides.html"} <= names


def test_svg_asset_is_valid_xml():
    assert ET.parse(ASSETS / "cooling-loop-diagram.svg").getroot().tag.endswith("svg")


def test_pdf_generator_builds_three_pages():
    mod = runpy.run_path(str(ASSETS.parents[1] / "test-scripts" / "samples" / "make_mock_pdf.py"))
    pdf = mod["build_pdf"](mod["PAGES"])
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert pdf.count(b"/Type /Page ") == 3
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_assets.py -v -s` → `3 passed`.
- **Dependencies:** P0-01 · **Parallel:** yes (with P2-02)
- **Commit:** `test(parsers): add mock documents and pdf generator [TASK-M1-P2-01]`

### TASK-M1-P2-02 — Parser base: errors, metadata, log line

- **Objective:** one small module with the pieces every parser shares.
- **Files:** create `AI/ai/parsers/__init__.py` (docstring only for now; P2-08 adds exports), `AI/ai/parsers/base.py`, test `AI/tests/test-scripts/test_p2_parser_base.py`.

```python
# AI/ai/parsers/base.py
"""Shared pieces for every parser: errors, metadata, the parse.done log line."""
import json
import logging
from pathlib import Path

from langchain_core.documents import Document

log = logging.getLogger("ai.parsers")


class ParseError(Exception):
    """The input could not be read or parsed."""


class UnsupportedFormatError(ParseError):
    """No parser is registered for this file extension."""


class FetchError(ParseError):
    """A web page could not be downloaded."""


def require_file(path: str | Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise ParseError(f"file not found: {p}")
    return p


def base_metadata(source: str, file_type: str, page: int = 0) -> dict:
    return {"source": source, "file_type": file_type, "page": page}


def to_json(values: list) -> str:
    """Chroma metadata cannot hold lists, so lists travel as JSON strings."""
    return json.dumps(values, ensure_ascii=False)


def log_parse_done(docs: list[Document], source: str, file_type: str) -> list[Document]:
    chars = sum(len(d.page_content) for d in docs)
    log.info("event=parse.done source=%s file_type=%s documents=%d chars=%d",
             source, file_type, len(docs), chars)
    if chars == 0:
        log.warning("event=parse.empty source=%s file_type=%s", source, file_type)
    return docs
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p2_parser_base.py
import json

import pytest
from langchain_core.documents import Document

from ai.parsers.base import (FetchError, ParseError, UnsupportedFormatError, base_metadata,
                             log_parse_done, require_file, to_json)


def test_base_metadata_has_contract_keys():
    meta = base_metadata("a.md", "md")
    print(meta)
    assert meta == {"source": "a.md", "file_type": "md", "page": 0}


def test_to_json_round_trips_a_list():
    s = to_json([{"alt": "x", "path": "y.png"}])
    assert isinstance(s, str) and json.loads(s) == [{"alt": "x", "path": "y.png"}]


def test_require_file_raises_for_missing(tmp_path):
    with pytest.raises(ParseError, match="file not found"):
        require_file(tmp_path / "nope.md")


def test_error_hierarchy():
    assert issubclass(UnsupportedFormatError, ParseError) and issubclass(FetchError, ParseError)


def test_log_parse_done_line(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = [Document(page_content="abc", metadata={}), Document(page_content="de", metadata={})]
    assert log_parse_done(docs, "x.md", "md") is docs
    print(caplog.text)
    assert "event=parse.done source=x.md file_type=md documents=2 chars=5" in caplog.text


def test_empty_text_logs_warning(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    log_parse_done([Document(page_content="", metadata={})], "scan.pdf", "pdf")
    assert "event=parse.empty source=scan.pdf file_type=pdf" in caplog.text
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_parser_base.py -v -s` → `6 passed`.
  Expected log (printed):
```
INFO     ai.parsers:base.py:… event=parse.done source=x.md file_type=md documents=2 chars=5
```
- **Dependencies:** P0-03, P0-05 · **Parallel:** yes (with P2-01)
- **Commit:** `feat(parsers): add parser errors, metadata and log line [TASK-M1-P2-02]`

### TASK-M1-P2-03 — SVG file parser

- **Objective:** turn an `.svg` file into one text Document built from its `<title>`, `<desc>` and `<text>` elements.
- **Files:** create `AI/ai/parsers/svg_parser.py`, test `AI/tests/test-scripts/test_p2_svg_parser.py`.
- **API:** `xml.etree.ElementTree` (stdlib; no SVG loader is taught). Python 3.12's bundled expat resists entity-expansion attacks, and ElementTree does not fetch external entities.

```python
# AI/ai/parsers/svg_parser.py
"""SVG file -> one Document with the diagram's title, description and text labels."""
import xml.etree.ElementTree as ET
from pathlib import Path

from langchain_core.documents import Document

from ai.parsers.base import ParseError, base_metadata, log_parse_done, require_file, to_json


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]          # "{http://www.w3.org/2000/svg}text" -> "text"


def svg_text_parts(root: ET.Element) -> dict:
    """First <title>, first <desc>, and every non-empty <text> (with its <tspan>s)."""
    title, desc, labels = "", "", []
    for el in root.iter():
        name = _local(el.tag)
        text = " ".join("".join(el.itertext()).split())
        if name == "title" and not title:
            title = text
        elif name == "desc" and not desc:
            desc = text
        elif name == "text" and text:
            labels.append(text)
    return {"title": title, "desc": desc, "labels": labels}


def svg_to_text(parts: dict) -> str:
    lines = [f"SVG diagram: {parts['title']}", f"Description: {parts['desc']}", "Labels:"]
    lines += [f"- {label}" for label in parts["labels"]]
    return "\n".join(lines)


def parse_svg(path: str | Path) -> list[Document]:
    p = require_file(path)
    try:
        root = ET.parse(p).getroot()
    except ET.ParseError as e:
        raise ParseError(f"invalid SVG {p.name}: {e}") from e
    parts = svg_text_parts(root)
    meta = base_metadata(p.name, "svg")
    meta.update(title=parts["title"], desc=parts["desc"], text_labels=to_json(parts["labels"]))
    docs = [Document(page_content=svg_to_text(parts), metadata=meta)]
    return log_parse_done(docs, p.name, "svg")
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p2_svg_parser.py
import json

import pytest

from ai.parsers.base import ParseError
from ai.parsers.svg_parser import parse_svg
from p2_helpers import ASSETS, show


def test_svg_title_desc_and_labels(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = parse_svg(ASSETS / "cooling-loop-diagram.svg")
    show(docs)
    assert len(docs) == 1
    d = docs[0]
    assert d.page_content.startswith("SVG diagram: Coolant Loop CL-9")
    assert "- Pump P-204" in d.page_content and "- Max flow 12.5 L/min" in d.page_content
    assert "- 1450 rpm" in d.page_content                      # text inside <tspan>
    assert d.metadata["source"] == "cooling-loop-diagram.svg"
    assert d.metadata["file_type"] == "svg" and d.metadata["page"] == 0
    assert d.metadata["title"] == "Coolant Loop CL-9"
    assert "maximum flow is 12.5 L/min" in d.metadata["desc"]
    assert json.loads(d.metadata["text_labels"])[:2] == ["Pump P-204", "1450 rpm"]
    assert "event=parse.done source=cooling-loop-diagram.svg file_type=svg documents=1 chars=341" in caplog.text


def test_svg_without_namespace_or_title(tmp_path):
    f = tmp_path / "bare.svg"
    f.write_text('<svg><text x="1">Only label Z-9</text></svg>', encoding="utf-8")
    d = parse_svg(f)[0]
    assert d.metadata["title"] == "" and "- Only label Z-9" in d.page_content


def test_invalid_svg_raises(tmp_path):
    f = tmp_path / "broken.svg"
    f.write_text("<svg><text>open", encoding="utf-8")
    with pytest.raises(ParseError, match="invalid SVG broken.svg"):
        parse_svg(f)
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_svg_parser.py -v -s` → `3 passed`.
  Expected printed output (first test):
```
--- document 0 ---
SVG diagram: Coolant Loop CL-9
Description: Fictional cooling loop of the Skylark HX-42 ground charger. Pump P-204 pushes coolant through radiator R-17 and back through the charger plate; maximum flow is 12.5 L/min.
Labels:
- Pump P-204
- 1450 rpm
- Radiator R-17
- Charger plate CP-3
- Max flow 12.5 L/min
- Alarm if coolant exceeds 58 degC
metadata={'source': 'cooling-loop-diagram.svg', 'file_type': 'svg', 'page': 0, 'title': 'Coolant Loop CL-9', 'desc': 'Fictional cooling loop …', 'text_labels': '["Pump P-204", "1450 rpm", …]'}
```
  Log: `… | INFO  | ai.parsers | event=parse.done source=cooling-loop-diagram.svg file_type=svg documents=1 chars=341`
- **Dependencies:** P2-01, P2-02 · **Parallel:** yes (lane A; parallel with P2-05, P2-06)
- **Commit:** `feat(parsers): add svg title, desc and label parser [TASK-M1-P2-03]`

### TASK-M1-P2-04 — Markdown parser with images and inline SVG

- **Objective:** turn a `.md` file into one Document that keeps the raw markdown, and record its image references and inline-SVG text in metadata.
- **Files:** create `AI/ai/parsers/markdown_parser.py`, test `AI/tests/test-scripts/test_p2_markdown_parser.py`.
- **API:** `pathlib.Path.read_text`, `re`, and `svg_text_parts` from P2-03 (stdlib; **no markdown loader is taught**). The text is not split or rewritten here; Phase 3 separates text, image, table and code chunks.

```python
# AI/ai/parsers/markdown_parser.py
"""Markdown file -> one Document with the raw markdown; image refs and inline SVG text go to metadata."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from langchain_core.documents import Document

from ai.parsers.base import base_metadata, log_parse_done, require_file, to_json
from ai.parsers.svg_parser import svg_text_parts

IMAGE_RE = re.compile(r'!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+"([^"]*)")?\s*\)')   # ![alt](path "title")
SVG_BLOCK_RE = re.compile(r"<svg\b.*?</svg>", re.S | re.I)
H1_RE = re.compile(r"^#\s+(.+)$", re.M)
TAG_RE = re.compile(r"<[^>]+>")


def inline_svg_text(block: str) -> str:
    try:
        parts = svg_text_parts(ET.fromstring(block))
        return " | ".join(x for x in [parts["title"], parts["desc"], *parts["labels"]] if x)
    except ET.ParseError:                         # hand-written SVG may be invalid XML
        return " ".join(TAG_RE.sub(" ", block).split())


def parse_markdown(path: str | Path) -> list[Document]:
    p = require_file(path)
    text = p.read_text(encoding="utf-8")
    images = [{"alt": alt, "path": src} for alt, src, _title in IMAGE_RE.findall(text)]
    svgs = [inline_svg_text(block) for block in SVG_BLOCK_RE.findall(text)]
    h1 = H1_RE.search(text)
    meta = base_metadata(p.name, "md")
    meta.update(
        title=h1.group(1).strip() if h1 else "",
        image_refs=to_json(images), image_count=len(images),
        inline_svgs=to_json(svgs), inline_svg_count=len(svgs),
    )
    return log_parse_done([Document(page_content=text, metadata=meta)], p.name, "md")
```

  Known limit, accepted for M1: an `![..](..)` written *inside* a code fence is also recorded as an image reference.
- **Tests:**

```python
# AI/tests/test-scripts/test_p2_markdown_parser.py
import json

from ai.parsers.markdown_parser import parse_markdown
from p2_helpers import ASSETS, show


def test_markdown_raw_text_images_and_inline_svg(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = parse_markdown(ASSETS / "drone-maintenance-guide.md")
    show(docs)
    assert len(docs) == 1
    d = docs[0]
    assert "MNT-7781" in d.page_content and "3.7 Nm" in d.page_content
    assert "| Volta-9 battery | 210 charge cycles | VB-0904 |" in d.page_content   # table kept raw
    assert "```python" in d.page_content and "<svg" in d.page_content             # code + svg kept raw
    assert d.metadata["source"] == "drone-maintenance-guide.md" and d.metadata["file_type"] == "md"
    assert d.metadata["title"] == "Skylark HX-42 Drone Maintenance Guide"
    assert json.loads(d.metadata["image_refs"]) == [
        {"alt": "Cooling loop diagram", "path": "cooling-loop-diagram.svg"},
        {"alt": "Battery bay photo", "path": "images/battery-bay-hx42.png"},
    ]
    assert d.metadata["image_count"] == 2
    assert json.loads(d.metadata["inline_svgs"]) == [
        "Airworthiness badge | Badge showing the HX-42 airworthiness status. | Airworthy until 2027-05-31"
    ]
    assert d.metadata["inline_svg_count"] == 1
    assert "event=parse.done source=drone-maintenance-guide.md file_type=md documents=1 chars=1409" in caplog.text


def test_markdown_metadata_is_chroma_safe():
    meta = parse_markdown(ASSETS / "drone-maintenance-guide.md")[0].metadata
    assert all(isinstance(v, (str, int, float, bool)) for v in meta.values())


def test_markdown_without_heading_images_or_svg(tmp_path):
    f = tmp_path / "plain.md"
    f.write_text("Just text, code K-55.", encoding="utf-8")
    meta = parse_markdown(f)[0].metadata
    assert meta["title"] == "" and meta["image_refs"] == "[]" and meta["inline_svg_count"] == 0


def test_broken_inline_svg_falls_back_to_tag_strip(tmp_path):
    f = tmp_path / "bad.md"
    f.write_text("Intro\n<svg><text>Gauge G-12</svg>\n", encoding="utf-8")
    assert json.loads(parse_markdown(f)[0].metadata["inline_svgs"]) == ["Gauge G-12"]
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_markdown_parser.py -v -s` → `4 passed`.
  Expected printed metadata:
```
metadata={'source': 'drone-maintenance-guide.md', 'file_type': 'md', 'page': 0, 'title': 'Skylark HX-42 Drone Maintenance Guide', 'image_refs': '[{"alt": "Cooling loop diagram", "path": "cooling-loop-diagram.svg"}, {"alt": "Battery bay photo", "path": "images/battery-bay-hx42.png"}]', 'image_count': 2, 'inline_svgs': '["Airworthiness badge | Badge showing the HX-42 airworthiness status. | Airworthy until 2027-05-31"]', 'inline_svg_count': 1}
```
  Log: `… | INFO  | ai.parsers | event=parse.done source=drone-maintenance-guide.md file_type=md documents=1 chars=1409`
- **Dependencies:** P2-03 · **Parallel:** no within lane A; parallel with lanes B and C
- **Commit:** `feat(parsers): add markdown parser with image metadata [TASK-M1-P2-04]`

### TASK-M1-P2-05 — PDF parser

- **Objective:** turn a `.pdf` into one Document per page with `page` metadata.
- **Files:** create `AI/ai/parsers/pdf_parser.py`, test `AI/tests/test-scripts/test_p2_pdf_parser.py`.
- **API:** `PyPDFLoader(path).load()` (`rag-with-langchain.md` §1.2; backend `pypdf`). Text-based PDFs only, no OCR. The loader's extra metadata keys (`producer`, `total_pages`, the full-path `source`, …) are replaced with the contract keys, which also keeps every value Chroma-safe.

```python
# AI/ai/parsers/pdf_parser.py
"""PDF file -> one Document per page (PyPDFLoader, rag-with-langchain §1.2)."""
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document

from ai.parsers.base import ParseError, base_metadata, log_parse_done, require_file


def parse_pdf(path: str | Path) -> list[Document]:
    p = require_file(path)
    try:
        pages = PyPDFLoader(str(p)).load()
    except Exception as e:                      # pypdf raises several error types for broken files
        raise ParseError(f"cannot read PDF {p.name}: {e}") from e
    docs = [
        Document(page_content=d.page_content,
                 metadata=base_metadata(p.name, "pdf", int(d.metadata.get("page", i))))
        for i, d in enumerate(pages)
    ]
    return log_parse_done(docs, p.name, "pdf")
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p2_pdf_parser.py
import pytest

from ai.parsers.base import ParseError
from ai.parsers.pdf_parser import parse_pdf
from p2_helpers import ASSETS, show


def test_pdf_one_document_per_page(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = parse_pdf(ASSETS / "quarterly-safety-report.pdf")
    show(docs)
    assert [d.metadata["page"] for d in docs] == [0, 1, 2]
    assert "QSR-2026-Q3" in docs[0].page_content and "0.42 per 1000 flight hours" in docs[0].page_content
    assert "B-5519" in docs[1].page_content and "B-5519" not in docs[0].page_content
    assert "14 March 2027" in docs[2].page_content and "AUD-8842" in docs[2].page_content
    assert all(d.metadata == {"source": "quarterly-safety-report.pdf", "file_type": "pdf",
                              "page": d.metadata["page"]} for d in docs)
    assert "event=parse.done source=quarterly-safety-report.pdf file_type=pdf documents=3" in caplog.text


def test_corrupt_pdf_raises(tmp_path):
    f = tmp_path / "broken.pdf"
    f.write_bytes(b"this is not a pdf")
    with pytest.raises(ParseError, match="cannot read PDF broken.pdf"):
        parse_pdf(f)
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_pdf_parser.py -v -s` → `2 passed`.
  Expected printed output:
```
--- document 0 ---
Skylark Fleet Quarterly Safety Report
Report code QSR-2026-Q3 (fictional test data).
Incident rate: 0.42 per 1000 flight hours.
Fleet size this quarter: 64 HX-42 drones.
metadata={'source': 'quarterly-safety-report.pdf', 'file_type': 'pdf', 'page': 0}
--- document 1 ---
Section 2 - Battery Findings
…
```
  Log: `… | INFO  | ai.parsers | event=parse.done source=quarterly-safety-report.pdf file_type=pdf documents=3 chars=407`. The char count can differ by a few characters if a future `pypdf` changes how it joins lines, which is why the test asserts only up to `documents=3`.
- **Dependencies:** P2-01, P2-02 · **Parallel:** yes (lane B)
- **Commit:** `feat(parsers): add pdf parser with one document per page [TASK-M1-P2-05]`

### TASK-M1-P2-06 — HTML file parser

- **Objective:** turn a saved `.html` / `.htm` file into Documents using the taught loader, and add the page title.
- **Files:** create `AI/ai/parsers/html_parser.py`, test `AI/tests/test-scripts/test_p2_html_parser.py`.
- **API:** `UnstructuredHTMLLoader(file_path=…).load()` (`rag-with-langchain.md` §1.2; backend `unstructured`). The title comes from stdlib `re` + `html.unescape`, because the loader's metadata holds only `source`. `load_html_file` and `html_title` are reused by P2-07.

```python
# AI/ai/parsers/html_parser.py
"""Saved HTML file -> Documents (UnstructuredHTMLLoader, rag-with-langchain §1.2) + page title."""
import html
import re
from pathlib import Path

from langchain_community.document_loaders import UnstructuredHTMLLoader
from langchain_core.documents import Document

from ai.parsers.base import ParseError, base_metadata, log_parse_done, require_file

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def html_title(markup: str) -> str:
    m = TITLE_RE.search(markup)
    return " ".join(html.unescape(m.group(1)).split()) if m else ""


def load_html_file(path: Path) -> list[Document]:
    try:
        return UnstructuredHTMLLoader(file_path=str(path)).load()
    except Exception as e:                      # unstructured raises several error types
        raise ParseError(f"cannot read HTML {path.name}: {e}") from e


def parse_html(path: str | Path) -> list[Document]:
    p = require_file(path)
    title = html_title(p.read_text(encoding="utf-8", errors="replace"))
    docs = []
    for d in load_html_file(p):
        meta = base_metadata(p.name, "html")
        meta["title"] = title
        docs.append(Document(page_content=d.page_content, metadata=meta))
    return log_parse_done(docs, p.name, "html")
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p2_html_parser.py
from ai.parsers.html_parser import html_title, parse_html
from p2_helpers import ASSETS, show


def test_html_text_table_and_title(caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = parse_html(ASSETS / "harbor-ops-handbook.html")
    show(docs)
    text = "\n".join(d.page_content for d in docs)
    assert "Dock 14 opens at 05:40" in text
    assert "Osprey-2" in text and "18 tonnes" in text          # table cells survive
    assert "0800-414-227" in text
    assert docs[0].metadata == {"source": "harbor-ops-handbook.html", "file_type": "html", "page": 0,
                                "title": "Harborline Dock Operations Handbook"}
    assert "event=parse.done source=harbor-ops-handbook.html file_type=html" in caplog.text


def test_html_title_helper():
    assert html_title("<html><head><title> A &amp; B\n </title></head></html>") == "A & B"
    assert html_title("<p>no title here</p>") == ""
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_html_parser.py -v -s` → `2 passed`.
  Expected: the printed text contains the headings, paragraphs and table cells. Nav and footer words (`Home | Fleet`, `Cookie settings`) may also appear, because the loader does not strip boilerplate (see Course-scope notes). The test does not assert on them.
  Log: `… | INFO  | ai.parsers | event=parse.done source=harbor-ops-handbook.html file_type=html documents=1 chars=…`
- **Dependencies:** P2-01, P2-02 · **Parallel:** yes (lane C)
- **Commit:** `feat(parsers): add html file parser with page title [TASK-M1-P2-06]`

### TASK-M1-P2-07 — Website fetch parser

- **Objective:** download an `http(s)` page, parse it like a saved HTML file, and add the AI-18 metadata (url, domain, fetch date, title).
- **Files:** create `AI/ai/parsers/web_parser.py`, test `AI/tests/test-scripts/test_p2_web_parser.py`.
- **API:** `requests.request("GET", url, …)`, `response.raise_for_status()`, timeout (`develop-ai-systems-with-openai.md` §3.4). Then `tempfile.TemporaryDirectory` (stdlib) and `load_html_file` from P2-06. A temporary *directory* is used, not `NamedTemporaryFile`, because on Windows an open temp file cannot be reopened by the loader.

```python
# AI/ai/parsers/web_parser.py
"""Fetch a web page with requests, save it to a temp .html, parse it with UnstructuredHTMLLoader."""
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from langchain_core.documents import Document

from ai.parsers.base import FetchError, ParseError, base_metadata, log_parse_done
from ai.parsers.html_parser import html_title, load_html_file

log = logging.getLogger("ai.parsers")
USER_AGENT = "AI-Harness-Parser/0.1"      # generic; never includes user or project details
TIMEOUT_S = 15


def fetch_html(url: str) -> str:
    try:
        response = requests.request("GET", url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
        response.raise_for_status()
    except requests.RequestException as e:     # timeout, connection error, HTTP 4xx/5xx
        raise FetchError(f"fetch failed for {url}: {e}") from e
    log.info("event=web.fetched url=%s status=%d html_chars=%d", url, response.status_code, len(response.text))
    return response.text


def parse_website(url: str) -> list[Document]:
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ParseError(f"not an http(s) URL: {url}")
    markup = fetch_html(url)
    meta = base_metadata(url, "web")
    meta.update(url=url, domain=parts.hostname, title=html_title(markup),
                fetch_date=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(markup, encoding="utf-8")
        loaded = load_html_file(page)
    docs = [Document(page_content=d.page_content, metadata=dict(meta)) for d in loaded]
    return log_parse_done(docs, url, "web")
```

- **Tests:** these never hit the network. `requests.request` is replaced with `monkeypatch`, and the fake returns the saved `website-lumen-tides.html`. The URLs use the reserved `.example` domain.

```python
# AI/tests/test-scripts/test_p2_web_parser.py
from datetime import datetime

import pytest
import requests

from ai.parsers import web_parser
from ai.parsers.base import FetchError, ParseError
from ai.parsers.web_parser import TIMEOUT_S, USER_AGENT, parse_website
from p2_helpers import ASSETS, FakeResponse, show

URL = "https://www.lumen-tides.example/schedule?night=1"


@pytest.fixture
def fake_fetch(monkeypatch):
    calls = []
    page = (ASSETS / "website-lumen-tides.html").read_text(encoding="utf-8")

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return FakeResponse(page)

    monkeypatch.setattr(web_parser.requests, "request", fake_request)
    return calls


def test_website_parsed_from_mocked_fetch(fake_fetch, caplog):
    caplog.set_level("INFO", logger="ai.parsers")
    docs = parse_website(URL)
    show(docs)
    text = "\n".join(d.page_content for d in docs)
    assert "Telescope LT-6 opens its dome at 21:05" in text
    assert "aurora index is 7.3" in text and "LT6-2290" in text and "Halcyon-4" in text
    m = docs[0].metadata
    assert m["source"] == URL and m["url"] == URL and m["file_type"] == "web" and m["page"] == 0
    assert m["domain"] == "www.lumen-tides.example"
    assert m["title"] == "Lumen Tides Observatory - Night Schedule"
    assert datetime.fromisoformat(m["fetch_date"]).tzinfo is not None
    method, called_url, kwargs = fake_fetch[0]
    assert method == "GET" and called_url == URL
    assert kwargs["timeout"] == TIMEOUT_S and kwargs["headers"] == {"User-Agent": USER_AGENT}
    assert f"event=web.fetched url={URL} status=200" in caplog.text
    assert f"event=parse.done source={URL} file_type=web" in caplog.text


def test_http_error_becomes_fetch_error(monkeypatch):
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **k: FakeResponse("gone", 404))
    with pytest.raises(FetchError, match="404"):
        parse_website("https://down.example/page")


def test_timeout_becomes_fetch_error(monkeypatch):
    def slow(*a, **k):
        raise requests.Timeout("read timed out")
    monkeypatch.setattr(web_parser.requests, "request", slow)
    with pytest.raises(FetchError, match="timed out"):
        parse_website("https://slow.example/")


def test_non_http_url_rejected_before_fetch(monkeypatch):
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **k: pytest.fail("must not fetch"))
    with pytest.raises(ParseError, match="not an http"):
        parse_website("ftp://files.example/a.html")
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_web_parser.py -v -s` → `4 passed`.
  Expected log:
```
… | INFO  | ai.parsers | event=web.fetched url=https://www.lumen-tides.example/schedule?night=1 status=200 html_chars=…
… | INFO  | ai.parsers | event=parse.done source=https://www.lumen-tides.example/schedule?night=1 file_type=web documents=1 chars=…
```
  Expected printed metadata: `{'source': 'https://www.lumen-tides.example/schedule?night=1', 'file_type': 'web', 'page': 0, 'url': '…', 'domain': 'www.lumen-tides.example', 'title': 'Lumen Tides Observatory - Night Schedule', 'fetch_date': '2026-…+00:00'}`
- **Dependencies:** P2-06 · **Parallel:** no within lane C; parallel with lanes A and B
- **Commit:** `feat(parsers): add website fetch parser [TASK-M1-P2-07]`

### TASK-M1-P2-08 — Parser registry `parse(path_or_url)`

- **Objective:** one entry point that picks the parser by URL scheme or file extension and gives a clear error for anything else.
- **Files:** create `AI/ai/parsers/registry.py`; modify `AI/ai/parsers/__init__.py` (exports); test `AI/tests/test-scripts/test_p2_registry.py`.

```python
# AI/ai/parsers/registry.py
"""parse(path_or_url): choose a parser by URL scheme or file extension."""
from pathlib import Path

from langchain_core.documents import Document

from ai.parsers.base import UnsupportedFormatError
from ai.parsers.html_parser import parse_html
from ai.parsers.markdown_parser import parse_markdown
from ai.parsers.pdf_parser import parse_pdf
from ai.parsers.svg_parser import parse_svg
from ai.parsers.web_parser import parse_website

PARSERS = {
    ".md": parse_markdown, ".markdown": parse_markdown,
    ".svg": parse_svg,
    ".pdf": parse_pdf,
    ".html": parse_html, ".htm": parse_html,
}


def is_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def parse(path_or_url: str | Path) -> list[Document]:
    value = str(path_or_url)
    if is_url(value):
        return parse_website(value)
    suffix = Path(value).suffix.lower()
    parser = PARSERS.get(suffix)
    if parser is None:
        raise UnsupportedFormatError(
            f"unsupported file type '{suffix or '(none)'}'; "
            f"supported: {', '.join(sorted(PARSERS))} or an http(s) URL")
    return parser(value)
```

```python
# AI/ai/parsers/__init__.py
"""Document parsers (Phase 2). Use parse(path_or_url)."""
from ai.parsers.base import FetchError, ParseError, UnsupportedFormatError
from ai.parsers.registry import PARSERS, is_url, parse

__all__ = ["parse", "is_url", "PARSERS", "ParseError", "UnsupportedFormatError", "FetchError"]
```

- **Tests:**

```python
# AI/tests/test-scripts/test_p2_registry.py
import pytest

from ai.parsers import UnsupportedFormatError, parse, registry
from p2_helpers import ASSETS, show


@pytest.mark.parametrize("name, file_type, expected_docs", [
    ("drone-maintenance-guide.md", "md", 1),
    ("cooling-loop-diagram.svg", "svg", 1),
    ("quarterly-safety-report.pdf", "pdf", 3),
    ("harbor-ops-handbook.html", "html", None),      # loader decides 1 or more
])
def test_parse_dispatches_by_extension(name, file_type, expected_docs):
    docs = parse(ASSETS / name)
    show(docs)
    assert docs and all(d.metadata["file_type"] == file_type for d in docs)
    if expected_docs:
        assert len(docs) == expected_docs


def test_every_parser_sets_contract_keys_with_chroma_safe_values():
    for name in ["drone-maintenance-guide.md", "cooling-loop-diagram.svg",
                 "quarterly-safety-report.pdf", "harbor-ops-handbook.html"]:
        for d in parse(ASSETS / name):
            assert {"source", "file_type", "page"} <= d.metadata.keys()
            assert all(isinstance(v, (str, int, float, bool)) for v in d.metadata.values())


def test_extension_is_case_insensitive(tmp_path):
    f = tmp_path / "UPPER.MD"
    f.write_text("# Title Q-1", encoding="utf-8")
    assert parse(f)[0].metadata["title"] == "Title Q-1"


def test_url_goes_to_website_parser(monkeypatch):
    seen = []
    monkeypatch.setattr(registry, "parse_website", lambda url: seen.append(url) or [])
    parse("HTTPS://example.org/page")
    assert seen == ["HTTPS://example.org/page"]


def test_unsupported_extension_gives_clear_error(tmp_path):
    f = tmp_path / "report.docx"
    f.write_bytes(b"x")
    with pytest.raises(UnsupportedFormatError, match=r"unsupported file type '\.docx'; supported: .*\.pdf"):
        parse(f)
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_registry.py -v -s` → `8 passed` (4 parametrized + 4).
  Expected: four `event=parse.done` lines, one per format, and the printed content of each asset.
- **Dependencies:** P2-04, P2-05, P2-07 (and therefore P2-03, P2-06) · **Parallel:** no
- **Commit:** `feat(parsers): add parse registry by extension or url [TASK-M1-P2-08]`

### TASK-M1-P2-09 — `POST /ai/parse` route

- **Objective:** expose `parse()` over HTTP exactly as Phase 0 §3.4 defines, with the error codes of extension E7.
- **Files:** create `AI/ai/api/routes_parse.py`; modify `AI/ai/api/app.py` (two lines); test `AI/tests/test-scripts/test_p2_parse_route.py`.

```python
# AI/ai/api/routes_parse.py
"""POST /ai/parse  {path} | {url} -> {documents:[{page_content, metadata}]}  (Phase 0 §3.4)."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai.config import HARNESS_ROOT
from ai.parsers import FetchError, ParseError, UnsupportedFormatError, is_url, parse

router = APIRouter(prefix="/ai", tags=["parsers"])
ALLOWED_ROOT = HARNESS_ROOT.parent           # repo root: holds AI-Harness/ and Knowledge/


class ParseRequest(BaseModel):
    path: str | None = None
    url: str | None = None


class ParsedDocument(BaseModel):
    page_content: str
    metadata: dict


class ParseResponse(BaseModel):
    documents: list[ParsedDocument]


def _resolve_inside_root(raw: str) -> Path:
    root = ALLOWED_ROOT.resolve()
    p = (root / raw).resolve()               # relative paths are relative to the repo root
    if not p.is_relative_to(root):
        raise HTTPException(status_code=403, detail="path is outside the allowed root")
    return p


@router.post("/parse", response_model=ParseResponse)
def parse_document(req: ParseRequest) -> ParseResponse:     # plain def: blocking I/O runs in the thread pool
    if bool(req.path) == bool(req.url):
        raise HTTPException(status_code=400, detail="send exactly one of 'path' or 'url'")
    if req.url and not is_url(req.url):
        raise HTTPException(status_code=400, detail="url must start with http:// or https://")
    target = req.url or str(_resolve_inside_root(req.path))
    try:
        docs = parse(target)
    except UnsupportedFormatError as e:
        raise HTTPException(status_code=415, detail=str(e))
    except FetchError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ParseError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return ParseResponse(documents=[ParsedDocument(page_content=d.page_content, metadata=d.metadata)
                                    for d in docs])
```

```python
# AI/ai/api/app.py — inside create_app(), after the /ai/health route
from ai.api.routes_parse import router as parse_router
    app.include_router(parse_router)
```

- **Tests:** these use FastAPI `TestClient`. **Do not assert with `caplog` here.** `create_app()` calls `setup_logging(force=True)`, which removes pytest's capture handler. The log lines are already covered by the parser tests.

```python
# AI/tests/test-scripts/test_p2_parse_route.py
import pytest
from fastapi.testclient import TestClient

from ai.api import routes_parse
from ai.api.app import create_app
from ai.parsers import web_parser
from p2_helpers import ASSETS, FakeResponse


@pytest.fixture
def client():
    return TestClient(create_app())


def test_parse_pdf_by_absolute_path(client):
    r = client.post("/ai/parse", json={"path": str(ASSETS / "quarterly-safety-report.pdf")})
    print(r.json())
    assert r.status_code == 200
    docs = r.json()["documents"]
    assert [d["metadata"]["page"] for d in docs] == [0, 1, 2]
    assert "B-5519" in docs[1]["page_content"]


def test_parse_markdown_by_repo_relative_path(client):
    rel = "AI-Harness/AI/tests/test-assets/p2-parsers/drone-maintenance-guide.md"
    r = client.post("/ai/parse", json={"path": rel})
    assert r.status_code == 200
    assert r.json()["documents"][0]["metadata"]["image_count"] == 2


def test_parse_url_with_mocked_fetch(client, monkeypatch):
    page = (ASSETS / "website-lumen-tides.html").read_text(encoding="utf-8")
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **k: FakeResponse(page))
    r = client.post("/ai/parse", json={"url": "https://lumen-tides.example/"})
    print(r.json())
    assert r.status_code == 200
    meta = r.json()["documents"][0]["metadata"]
    assert meta["file_type"] == "web" and meta["domain"] == "lumen-tides.example"


@pytest.mark.parametrize("body", [{}, {"path": "a.md", "url": "https://x.example/"}, {"url": "ftp://x.example/a"}])
def test_bad_request_400(client, body):
    assert client.post("/ai/parse", json=body).status_code == 400


def test_unsupported_extension_415(client, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", tmp_path)
    (tmp_path / "report.docx").write_bytes(b"x")
    r = client.post("/ai/parse", json={"path": "report.docx"})
    assert r.status_code == 415 and ".docx" in r.json()["detail"]


def test_missing_file_422(client, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", tmp_path)
    assert client.post("/ai/parse", json={"path": "ghost.md"}).status_code == 422


def test_path_outside_root_403(client, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", tmp_path / "inside")
    assert client.post("/ai/parse", json={"path": "../secret.md"}).status_code == 403


def test_fetch_failure_502(client, monkeypatch):
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **k: FakeResponse("down", 503))
    assert client.post("/ai/parse", json={"url": "https://down.example/"}).status_code == 502
```

  Run: `.\.venv\Scripts\python -m pytest AI\tests\test-scripts\test_p2_parse_route.py -v -s` → `10 passed`.
  Manual check (AI service running, from `AI-Harness/AI`: `..\.venv\Scripts\python run_ai.py`):

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8002/ai/parse -ContentType 'application/json' `
  -Body '{"path":"AI-Harness/AI/tests/test-assets/p2-parsers/cooling-loop-diagram.svg"}' | ConvertTo-Json -Depth 5
```

  Expected service log:
```
2026-12-11 10:00:01 | INFO  | ai.parsers | event=parse.done source=cooling-loop-diagram.svg file_type=svg documents=1 chars=341
INFO:     127.0.0.1:53122 - "POST /ai/parse HTTP/1.1" 200 OK
```
- **Dependencies:** P2-08, P0-06 · **Parallel:** no
- **Commit:** `feat(api): add POST /ai/parse route for files and urls [TASK-M1-P2-09]`

---

## 4. Full phase test run

```powershell
# from AI-Harness/
.\.venv\Scripts\python -m pytest AI\tests\test-scripts -k "p2" -v -s
```

Expected: `42 passed` (3 + 6 + 3 + 4 + 2 + 2 + 4 + 8 + 10), with no network access. Pull the network cable or set `HTTPS_PROXY=http://127.0.0.1:9` and the result must not change.

## 5. Phase 2 done when

- [ ] `AI/ai/parsers/` contains `base.py`, `svg_parser.py`, `markdown_parser.py`, `pdf_parser.py`, `html_parser.py`, `web_parser.py`, `registry.py` and `__init__.py` with the exports.
- [ ] All `test_p2_*.py` pass offline. With `-s`, each format's content and metadata is printed, and the tests assert the distinctive facts (`MNT-7781`, `Coolant Loop CL-9`, `B-5519`, `Dock 14 opens at 05:40`, `Telescope LT-6`).
- [ ] Every parser logs exactly one `event=parse.done source=… file_type=… documents=N chars=M` line on `ai.parsers`.
- [ ] Every Document has `source`, `file_type`, `page`, and all metadata values are `str` / `int` (no lists, no `None`).
- [ ] Markdown stays one raw Document, and `image_refs` / `inline_svgs` are JSON strings. Splitting is left to Phase 3.
- [ ] `parse()` raises `UnsupportedFormatError` naming the bad extension and the supported list.
- [ ] `POST /ai/parse` answers the §3.4 shape and returns 400 / 403 / 415 / 422 / 502 for the error cases.
- [ ] No AI module imports anything from `backend/app`. `requests` is called only as `requests.request("GET", …)` with a timeout.
- [ ] Nine commits, each subject ending in its `[TASK-M1-P2-nn]`.

## 6. Open questions

1. **`requests.get` vs `requests.request("GET")`:** the plan uses the taught form `requests.request("GET", …)`, so the tests patch `requests.request`. If the reviewer prefers `requests.get`, only `fetch_html` and the three monkeypatch lines change.
2. **Path guard root:** `POST /ai/parse` accepts paths under the repo root (`AI-Harness/` + `Knowledge/`). Should M1 narrow this to `Knowledge/` only, which would mean adding a `KNOWLEDGE_ROOT` read to the AI config? Phase 0 gives that variable to the backend only.
3. **Boilerplate:** the HTML nav/footer text that `UnstructuredHTMLLoader` keeps goes into the chunks. Is that acceptable for M1? A stdlib pre-filter that drops `<nav>`, `<header>` and `<footer>` before loading is a small optional follow-up.
