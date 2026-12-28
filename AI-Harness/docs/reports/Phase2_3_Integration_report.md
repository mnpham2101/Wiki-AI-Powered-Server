# Phase 2.3 — Integration: `POST /ai/parse` Implementation Report

## Introduction

This report covers the route that exposes the parsers over HTTP, so other services and manual checks can parse a file or a URL without importing Python code:

**Tasks Covered:**
- **TASK-M1-P2-09** — `POST /ai/parse` (`ai_service/api/routes_parse.py`), registered in `ai_service/api/app.py`

**Key Implementation Details:**
- The route takes exactly one of `path` or `url`, calls `parse()` from the [registry](Phase2_1_Base_Registry_report.md) and returns every Document as `{page_content, metadata}`
- A file `path` may be absolute, or relative to the **repository root** (the folder that holds `AI-Harness/` and `Knowledge/`). It must resolve **inside** that root, which stops a caller from reading arbitrary files
- The parser exceptions map to HTTP codes: `UnsupportedFormatError` to 415, `FetchError` to 502, any other `ParseError` to 422. Input mistakes give 400 and a path outside the root gives 403
- The route is a plain `def`, not `async def`. Parsing and fetching block, and FastAPI runs a `def` route in its thread pool, so one slow page does not freeze the others
- The route does not check the user. The route is internal to the AI service

## High-Level Architecture

### Where this sub-phase sits in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** This sub-phase is the top box of the diagram: the HTTP entry. Everything below it is described in [2.1](Phase2_1_Base_Registry_report.md) (base and registry) and in the 2.2 reports ([SVG](Phase2_2_SVG_Parser_report.md), [PDF](Phase2_2_PDF_Parser_report.md), [Markdown](Phase2_2_Markdown_Parser_report.md), [HTML and website](Phase2_2_HTML_Parser_report.md)).

### Request path and error mapping

```
POST /ai/parse   {path}  or  {url}
   │
   ├─ validate the body          both or neither → 400
   │
   ├─ url  ──► is it http(s)?    no → 400
   │            parse(url) ──────► website parser
   │
   └─ path ──► blank? → 400
                resolve inside the repository root   outside → 403
                parse(path) ────► parser for the extension
   │
   ▼
list[Document]  →  {"documents": [{"page_content", "metadata"}, …]}

exceptions:  UnsupportedFormatError → 415 · FetchError → 502 · other ParseError → 422
```

---

## Expected Output

### Success (200)

Request for the mock PDF:

```json
POST /ai/parse
{"path": "AI-Harness/AI/tests/test-assets/p2-parsers/quarterly-safety-report.pdf"}
```

Response (shortened):

```json
{"documents": [
  {"page_content": "Skylark Fleet Quarterly Safety Report\nReport code QSR-2026-Q3 …",
   "metadata": {"source": "quarterly-safety-report.pdf", "file_type": "pdf", "page": 0}},
  {"page_content": "Section 2 - Battery Findings\nBattery recall batch B-5519 …",
   "metadata": {"source": "quarterly-safety-report.pdf", "file_type": "pdf", "page": 1}},
  {"page_content": "Section 3 - Audit Plan …",
   "metadata": {"source": "quarterly-safety-report.pdf", "file_type": "pdf", "page": 2}}
]}
```

The `metadata` is exactly what each parser produced (see the [overall report](Phase2_Overall_report.md) for the full key table). A URL request returns one Document with `file_type` `web` and the extra keys `url`, `domain`, `title` and `fetch_date`.

### Error codes

| Status | When | Example `detail` |
|--------|------|------------------|
| **400** | Both `path` and `url`, or neither | `send exactly one of 'path' or 'url'` |
| **400** | `path` is empty or blank | `path must not be blank` |
| **400** | `url` does not start with `http://` or `https://` | `url must start with http:// or https://` |
| **400** | A URL that is invalid (no host, credentials, unusual port) | the `ParseError` message |
| **403** | `path` resolves outside the repository root (for example `../secret.md`) | `path is outside the allowed root` |
| **415** | Extension is not supported | `unsupported file type '.docx'; supported: … or an http(s) URL` |
| **422** | File is missing, unreadable or corrupt | `file not found: …`, `cannot read Markdown broken.md: …` |
| **502** | The web page could not be fetched | `website returned HTTP 503` |

### Log lines

The parser lines from [2.1](Phase2_1_Base_Registry_report.md) appear in the service log, followed by the HTTP access line:

```
2026-12-11 10:00:01 | INFO  | ai.parsers | event=parse.done source=cooling-loop-diagram.svg file_type=svg documents=1 chars=341
INFO:     127.0.0.1:53122 - "POST /ai/parse HTTP/1.1" 200 OK
```

The line above is the example from the plan, not a capture. The route adds no log line of its own.

---

## Limitations

- **One document per request.** There is no batch call and no upload. The file must already be on disk under the repository root
- **Synchronous.** A slow web page holds one worker thread for up to 15 seconds per hop. There is no job queue and no progress
- **The whole result is in memory.** A very large PDF returns every page in one response
- **The root is the whole repository.** The guard allows anything under the folder that holds `AI-Harness/` and `Knowledge/`, not only `Knowledge/`. Narrowing it is an open question in the plan
- **Every file limitation of the parsers applies.** The route returns what the parsers return: SVG relationships are not captured, scanned PDF pages are empty, markdown images are references, and HTML keeps navigation text. See the [Phase 2 overall limitations](Phase2_Overall_report.md)
- **No authentication.** Unlike `POST /ai/chat`, this route does not check `X-User-Id`. It is meant for internal calls from the backend, not for direct use by a browser. Anyone who can reach the AI service port can parse any allowed file
- **`metadata` is typed `dict[str, str | int]`.** A parser that put a list or `None` into metadata would fail response validation (an HTTP 500). The current parsers keep to `str` and `int`
- **Symbolic links inside the root** are resolved before the check, so a link that points outside is refused (403). A link inside the root works
- **Not part of this phase:** the backend does not call this route yet. The plan names a later backend `ai_client` call

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The tests use FastAPI's `TestClient` on the real `create_app()`. The route, its models and the parsers all run for real.
* Two seams keep the tests offline and safe:
  * `routes_parse.ALLOWED_ROOT` is replaced by a temporary folder (`monkeypatch.setattr`), so path tests create files in a sandbox and never read the real repository.
  * For URLs, `web_parser.requests.request` returns a `FakeResponse` carrying the saved page, and `web_parser._check_public_host` is switched off, so no DNS lookup or network call happens.
* The tests assert status codes, and on success they assert the facts inside the response (`B-5519` on page 1, `domain`, `title`).

#### What the tests exercise

| Test | Business logic exercised |
|------|--------------------------|
| `test_parse_pdf_by_absolute_path` | an absolute path inside the root; 3 pages in order; `B-5519` on page 1 |
| `test_parse_new_file_by_repo_relative_path` | a relative path is resolved against the root; a file created after startup is found |
| `test_parse_url_with_mocked_fetch` | `{url}` reaches the website parser; `domain` in metadata |
| `test_parse_route_error_status` (8 cases) | `{}` → 400 · both fields → 400 · blank path → 400 · `ftp://` → 400 · `https://` with no host → 400 · `../secret.md` → 403 · `report.docx` → 415 · missing file → 422 |
| `test_invalid_utf8_markdown_is_unreadable` | a markdown file with bytes `\xff` → 422 |
| `test_fetch_failure_is_502` | a mocked HTTP 503 → 502, and the detail mentions `503` |

---

### 2. Business Decision Flow

#### 2.1 When a request arrives

```
ParseRequest {path?, url?}
   ↓
exactly one of path / url present?          no → 400 "send exactly one of 'path' or 'url'"
   ↓
url given:
   url.strip(); starts with http(s)://?     no → 400
   parse(url)
      FetchError → handled below (502)
      other ParseError (bad URL) → 400
path given:
   blank?                                   yes → 400 "path must not be blank"
   _resolve_inside_root(path)               → 403 if outside
   parse(Path)
   ↓
ParseResponse(documents = [ParsedDocument(page_content, metadata)])
```

Note that `{"path": ""}` counts as "a path was given", so it passes the first check and is rejected by the blank check.

#### 2.2 How the path guard works

```
root = ALLOWED_ROOT.resolve()                          the repository root (parent of AI-Harness/)
candidate = root / raw                                 a relative path is joined; an absolute path replaces the root
   ├─ candidate is on another drive than root          → 403
   ├─ resolve() raises (bad characters, loops)         → ParseError "could not resolve document path" → 422
   └─ resolved path not inside root                    → 403
```

`resolve()` removes `..` and follows links **before** the inside-root test, so `../secret.md` and a link pointing outside both fail with 403.

#### 2.3 Where the exception is turned into a status

| Exception | Raised by | Status |
|-----------|-----------|--------|
| `HTTPException` (400, 403) | the route's own checks | as raised |
| `UnsupportedFormatError` | `parse()` | 415 |
| `FetchError` | website parser | 502 |
| `ParseError` (any other) | parsers, `require_file`, path resolution | 422 |
| `ParseError` from the URL itself | `parse(url)` for a URL branch | 400 |

The handlers are ordered child first (`UnsupportedFormatError`, then `FetchError`, then `ParseError`), so the parent class never swallows a child.

---

## Code Breakdown

### `ai_service/api/routes_parse.py`

| Symbol | Task | Role |
|--------|------|------|
| `router` | P2-09 | `APIRouter(prefix="/ai")` with the tag `parsers` |
| `ALLOWED_ROOT` | P2-09 | The repository root, `HARNESS_ROOT.parent`. Tests replace it |
| `ParseRequest` | P2-09 | `{path?, url?}` |
| `ParsedDocument` | P2-09 | `{page_content: str, metadata: dict[str, str \| int]}` |
| `ParseResponse` | P2-09 | `{documents: [ParsedDocument]}` |
| `_resolve_inside_root(raw)` | P2-09 | The path guard |
| `parse_document(request)` | P2-09 | The route handler described above |

### `ai_service/api/app.py`

`create_app()` now imports `parse_router` and calls `app.include_router(parse_router)` next to the chat router.

### Design rules enforced by the code

- **Exactly one input.** Both or neither is a 400
- **Guarded paths.** A path outside the repository root never reaches a parser
- **Named statuses.** Each error type has one code, so a caller can act on the status alone
- **Plain `def`.** Blocking I/O runs in the thread pool

---

## Test Coverage

**Test file:** `AI/tests/test-scripts/test_p2_parse_route.py`

| Test | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_parse_pdf_by_absolute_path` | P2-09 | 1 | Absolute path; page order and content |
| `test_parse_new_file_by_repo_relative_path` | P2-09 | 1 | Relative path against the root |
| `test_parse_url_with_mocked_fetch` | P2-09 | 1 | URL branch with web metadata |
| `test_parse_route_error_status` | P2-09 | 8 | 400 ×5, 403, 415, 422 |
| `test_invalid_utf8_markdown_is_unreadable` | P2-09 | 1 | Bad encoding gives 422 |
| `test_fetch_failure_is_502` | P2-09 | 1 | Fetch failure gives 502 |

**Total: 13 tests, all offline.**

**Result when this report was written: not run.** The test file imports `create_app()`, which imports the chat route and, through it, `chromadb` and the OpenAI packages. These were not installed in the temporary environment used to verify the other Phase 2 tests (see the [overall report](Phase2_Overall_report.md)). The count and the assertions above are read from the file. Run it in the project environment to confirm.

**Not tested:** a path on another drive, a symbolic link pointing outside the root, a blank `url`, or a parser exception other than the ones listed.

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_parse_route.py -v -s
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs

> Do not assert on log output in these tests. `create_app()` calls `setup_logging(force=True)`, which removes pytest's capture handler. The log lines are covered by the parser tests instead.

**Manual check** (AI service running, from `AI-Harness/AI`: `python run_ai.py`; the port is the one in the plan, 8002):

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8002/ai/parse -ContentType 'application/json' `
  -Body '{"path":"AI-Harness/AI/tests/test-assets/p2-parsers/cooling-loop-diagram.svg"}' | ConvertTo-Json -Depth 5
```

This manual check was not run for this report.

---

## Integration with Other Phases

**Inputs used:**
- `parse()`, `is_url` and the three errors from [2.1](Phase2_1_Base_Registry_report.md)
- `HARNESS_ROOT` from `ai_service.config` (P0-02)
- `create_app()` (P0-06), which now includes the parser router

**Contract:** `POST /ai/parse` returns the shape defined in Phase 0 §3.4: `{documents: [{page_content, metadata}]}`.

**Later phases:**
- **P4** will call `parse()` directly from the embed pipeline (`parse → chunk → add`) and map the errors to its own HTTP codes
- A later backend `ai_client` method can call this route
- The open questions in the plan are still open: narrowing the root to `Knowledge/`, and whether navigation text is acceptable

---

## Commits

### TASK-M1-P2-09 — `POST /ai/parse` route

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). The subject is `feat(parsers)`, not the `feat(api)` the plan suggested, because this one commit finished seven tasks.

**Files Created / Modified:**
- `ai_service/api/routes_parse.py` — models, path guard, route
- `ai_service/api/app.py` — imports the router and includes it
- `tests/test-scripts/test_p2_parse_route.py` — 13 tests

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), HTTP access:** a file or a URL can be parsed with one request  
✅ **AI-17 and AI-18:** local files and web pages are both reachable through the route  
✅ **Guarded input:** a path outside the repository root is refused with 403  
✅ **One status per failure type:** 400, 403, 415, 422 and 502  
⏳ **Route tests and manual call not run for this report**

**Key principles:**
- **Thin route:** it validates, calls `parse()` and maps errors; it holds no parsing logic
- **Check the path before you read the file**
- **Plain `def` for blocking work**

---

## Summary

**TASK-M1-P2-09** delivers `POST /ai/parse`: it accepts a path (inside the repository root) or an `http(s)` URL, calls the registry and returns every Document as `page_content` and `metadata`, with a named status for each failure. It adds no authentication and no batch mode. See [2.1](Phase2_1_Base_Registry_report.md) for the registry, the 2.2 reports for the parsers, and [Phase2_Overall_report.md](Phase2_Overall_report.md).
