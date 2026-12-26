# Phase 2.2 — HTML and Website Parser Implementation Report

## Introduction

This report covers the two parsers that read HTML: one for a saved `.html` / `.htm` file, and one for a live `http(s)` page. They share one text extractor.

**Tasks Covered:**
- **TASK-M1-P2-06** — HTML file parser: `parse_html`, `html_document` (`ai_service/parsers/html_parser.py`)
- **TASK-M1-P2-07** — Website parser: `parse_website`, `fetch_html` (`ai_service/parsers/web_parser.py`)

**Key Implementation Details:**
- Both parsers return **one `Document`** whose `page_content` is the visible text of the page body on a single line, with whitespace collapsed
- The text comes from `BeautifulSoup(markup, "html.parser")`. The `<head>`, `<script>`, `<style>` and `<template>` elements are removed first, so only the body text remains
- The page title is read from `<title>` and stored in `metadata["title"]`
- The website parser downloads the page with `requests.request("GET", …)`, then passes the markup to the same `html_document()` function and adds `url`, `domain` and `fetch_date`
- The website parser refuses private addresses, follows at most 5 redirects, accepts only HTML, and stops at 5 MiB
- Every fetch failure becomes `FetchError`; every other problem becomes `ParseError`

## High-Level Architecture

### Where these parsers sit in Phase 2

![Phase 2 parser flow](../assets/phase-2-flow.svg)

> **Scope note.** The registry sends `.html` and `.htm` files to `parse_html`, and any `http(s)` string to `parse_website`. Both use `html_document()` and the base from [2.1](Phase2_1_Base_Registry_report.md).

### Two entry points, one extractor

```
saved file  harbor-ops-handbook.html ──► parse_html ───────────────┐
                                                                    ├─► html_document(markup, metadata) ─► Document
web URL     https://example.org/page ──► parse_website ─► fetch_html ┘
                                           (adds url, domain, fetch_date)
```

### `html_document()`: what is kept and what is dropped

```
<html>
  <head> <title>Harborline …</title> </head>      ← title read first, then head removed
  <script> … </script> <style> … </style>         ← removed
  <body>
    <nav>Home | Fleet | Contact</nav>             ← KEPT (no boilerplate stripping)
    <h1> … </h1> <p> … </p>                       ← kept as text
    <table> … cells … </table>                    ← cells kept, structure flattened
    <footer>Cookie settings …</footer>            ← KEPT
  </body>
</html>
```

---

## Expected Output

### HTML file

For `harbor-ops-handbook.html` the parser returns one Document (498 characters):

```
Home | Fleet | Contact Harborline Dock Operations Handbook Fictional test page for Phase 2 parsers. Handbook revision HB-3308 . Opening Hours Dock 14 opens at 05:40 and closes at 22:15. Drone landings on Dock 14 need permit code HB-3308. Crane Limits Crane Max load Operator code Crane Osprey-2 18 tonnes OP-611 Crane Tern-5 7 tonnes OP-648 Emergency Contact Harbor master Rosalind Okafor answers eme…
```

| Metadata key | Value |
|--------------|-------|
| `source` | `harbor-ops-handbook.html` |
| `file_type` | `html` |
| `page` | `0` |
| `title` | `Harborline Dock Operations Handbook` |

```
INFO ai.parsers event=parse.done source=harbor-ops-handbook.html file_type=html documents=1 chars=498
```

Note that the navigation (`Home | Fleet | Contact`) is in the text, and the table became a run of words (`Crane Osprey-2 18 tonnes OP-611 …`).

### Website

For the mocked page `website-lumen-tides.html`, fetched as `https://www.lumen-tides.example/schedule?night=1`:

```
Lumen Tides Home Visit Shop Night Schedule for Telescope LT-6 Saved copy of a fictional website, … Telescope LT-6 opens its dome at 21:05 every clear night. Tonight's aurora index is 7.3. Booking Visitors book a viewing slot with booking code LT6-2290. … Instruments Spectrograph Halcyon-4 Wide-field camera Corvid-11 Subscribe to our newsletter | Follow us | Copyright 2026 Lumen Tides (fictional)
```

| Metadata key | Value |
|--------------|-------|
| `source` | the URL as given, query included |
| `file_type` | `web` |
| `page` | `0` |
| `url` | the same URL |
| `domain` | `www.lumen-tides.example` (host name) |
| `title` | `Lumen Tides Observatory - Night Schedule` |
| `fetch_date` | UTC time to the second, for example `2026-12-26T15:17:00+00:00` |

**Log lines** (captured from the test run). The query string is removed from log lines:

```
INFO ai.parsers event=web.fetched url=https://www.lumen-tides.example/schedule status=200 html_chars=920
INFO ai.parsers event=parse.done source=https://www.lumen-tides.example/schedule file_type=web documents=1 chars=473
```

**Errors:**

| Situation | Error and message |
|-----------|-------------------|
| `ftp://…`, no host, credentials in the URL, or a port other than 80 / 443 | `ParseError: use an HTTP(S) URL with a host, no credentials and a standard port` |
| Host does not resolve | `FetchError: could not resolve the website host` |
| Host resolves to a private, loopback or other non-public address (also checked on every redirect) | `FetchError: website must resolve to a public address` |
| HTTP 4xx / 5xx | `FetchError: website returned HTTP 404` |
| Timeout (15 s) | `FetchError: website request timed out` |
| Other network failure | `FetchError: website request failed` |
| Content type is not HTML (for example `application/pdf`) | `FetchError: website response is not HTML` |
| Body larger than 5 MiB | `FetchError: website HTML exceeds the size limit` |
| Redirect with no `Location`, or more than 5 redirects | `FetchError: …redirect…` / `website returned too many redirects` |
| File missing (HTML file) | `ParseError: file not found: …` |
| File unreadable (HTML file) | `ParseError: cannot read HTML <name>: …` |

---

## Limitations

- **Navigation, menus and footers are kept.** There is no boilerplate or "readability" stripping, because no such API is taught in the course. In the output above `Home | Fleet | Contact` and `Subscribe to our newsletter | Follow us | Copyright …` are part of the text. They will be embedded with the real content and can show up in search results
- **Structure is flattened to one line.** Headings, paragraphs, list items and table cells are joined with single spaces. A table row `Crane | Osprey-2 | 18 tonnes | OP-611` becomes `Crane Osprey-2 18 tonnes OP-611`, so the link between a column header and its cell is not marked. Heading levels are lost
- **One Document per page.** The parser does not split by section. Phase 3 only sees one long line of text
- **Pages built by JavaScript are empty.** The website parser downloads the HTML and does not run scripts. A page that fills its content in the browser gives little or no text
- **HTML only for the web.** A link to a PDF, a YouTube page or a file download is rejected (`website response is not HTML`)
- **Limits on what is fetched.** At most 5 redirects, 15 seconds per request, 5 MiB of HTML, ports 80 and 443 only. A longer page or a site on another port cannot be read
- **Not deferred, but not done:** `robots.txt` is not read, there is no rate limiting, and nothing is re-fetched on a schedule. Domain trust classes are not assigned
- **The address check is made before the request, as a separate step.** The host is resolved and checked, then `requests` connects. In principle the answer could change between the two. This was not tested
- **`<noscript>`, hidden elements and ARIA text are not treated specially.** Text inside them is kept if it is in the body
- **Images, canvas and embedded media give no text.** There is no OCR or vision model
- **Plan versus code.** The plan named `UnstructuredHTMLLoader` and a temporary file. The code uses `BeautifulSoup` directly and no temporary file. The result is the same shape of Document, with a smaller dependency
- **Title only from `<title>`.** A page with no `<title>` gets `""`; `<h1>` is not used as a fallback

---

## Detailed Design

### 1. Data Flow for Tests

#### Testing strategy

* The HTML file tests parse the real mock file `harbor-ops-handbook.html` and small files written to a temporary folder.
* The website tests **never touch the network**. `requests.request` is replaced by a function that returns a `FakeResponse` carrying the saved page `website-lumen-tides.html`. The host-name lookup (`socket.getaddrinfo`) is also replaced, so the public-address check runs on a fixed answer: `93.184.216.34` (public) for every host except `localhost`, which gives `127.0.0.1`.
* Everything above the two seams runs for real: URL validation, redirect handling, content-type and size checks, text extraction, metadata and logging.
* URLs use the reserved `.example` domain.

#### What the tests exercise

| Test | Business logic exercised |
|------|--------------------------|
| `test_registry_parses_samples[harbor-ops-handbook.html-…]` | dispatch from the registry; metadata keys and types; exactly one `parse.done` line |
| `test_html_extracts_title_table_cells_and_footer` | title from `<title>`; table cells (`Osprey-2`, `18 tonnes`) and the footer phone number survive |
| `test_html_entities_and_non_content_regions` | `.HTM` extension; `&amp;` decoded in the title and text; `<script>` and `<style>` removed; page with no `<html>` wrapper |
| `test_parse_website_offline` | text, `url`, `domain`, `title`, UTC `fetch_date`; the call is `GET` with the 15 s timeout and `allow_redirects=False`; the log has `web.fetched` then `parse.done`; the query string is not in the log |
| `test_http_failure_reports_status` | a 404 becomes `FetchError` naming `404` |
| `test_timeout_is_fetch_error` | `requests.Timeout` becomes `FetchError` "timed out" |
| `test_rejects_non_http_url` | `ftp://` is rejected as `ParseError` |
| `test_public_relative_redirect` | a relative `Location: /next` is followed; `url` stays the original |
| `test_private_redirect_is_blocked_before_following` | a redirect to `http://localhost/` is refused and only one request is made |
| `test_fetch_rejects_unsupported_or_oversized_response` (2 cases) | `application/pdf` is "not HTML"; a body over the limit is "size limit" |

---

### 2. Business Decision Flow

#### 2.1 When `parse_html(path)` is called

```
require_file(path)                         missing → ParseError "file not found"
   ↓
path.read_bytes()                          OSError → ParseError "cannot read HTML <name>: …"
   ↓
html_document(bytes, base_metadata(name, "html"))
   ↓
log_parse_done                             parse.done (and parse.empty if no text)
```

The file is read as **bytes**, so `BeautifulSoup` detects the encoding itself.

#### 2.2 `html_document(markup, metadata)`

```
soup = BeautifulSoup(markup, "html.parser")
title = collapsed text of <title>, or ""
remove <head>, <script>, <style>, <template>
body = <body> if present, else the whole soup
text = body.get_text(" ", strip=True), whitespace collapsed
→ Document(page_content = text, metadata = {**metadata, "title": title})
```

The title is read **before** `<head>` is removed.

#### 2.3 When `parse_website(url)` is called

```
_split_http_url(url)                       not http(s) / no host / credentials / odd port → ParseError
   ↓
fetch_html(url)    loop up to 6 times (the first request plus 5 redirects):
   ├─ _split_http_url(current)             re-validated on every hop
   ├─ _check_public_host(host, port)       resolve; any non-public address → FetchError
   ├─ requests.request("GET", …, timeout=15, allow_redirects=False, stream=True)
   ├─ 301/302/303/307/308                  read Location, join to current URL, loop
   ├─ raise_for_status()                   4xx/5xx → FetchError "website returned HTTP <n>"
   ├─ _read_html(response)                 content type must be html or xhtml; read in 64 KiB chunks; stop over 5 MiB
   └─ log event=web.fetched (query and fragment removed from the URL)
   ↓
metadata = base_metadata(url, "web") + url, domain, fetch_date (UTC, seconds)
   ↓
html_document(markup, metadata)
   ↓
log_parse_done(docs, <URL without query>, "web")
```

Redirects are followed **by hand** (`allow_redirects=False`) so that every new address is checked before it is requested. Decoding uses `UnicodeDammit`, which trusts the charset in the `Content-Type` header when there is one and detects otherwise.

#### 2.4 Where each error is decided

| Layer | Input | Decision |
|-------|-------|----------|
| `_split_http_url` | scheme, host, credentials, port | `ParseError` (a redirect to a bad URL is re-raised as `FetchError`) |
| `_check_public_host` | resolved addresses | `FetchError` unless every address is global and not multicast |
| `fetch_html` | `requests.HTTPError`, `Timeout`, other `RequestException` | `FetchError` with a fixed, short message (no response body is echoed) |
| `_read_html` | `Content-Type`, byte count | `FetchError` |
| route (2.3) | the exception type | 502 for `FetchError`; 400 for a `ParseError` from the URL check |

---

## Code Breakdown

### `ai_service/parsers/html_parser.py`

| Symbol | Task | Role |
|--------|------|------|
| `html_document(markup, metadata)` | P2-06 | Shared extractor: title, remove non-content elements, collapse text, build the Document. Used by the website parser too |
| `parse_html(path)` | P2-06 | Reads the file as bytes, calls `html_document`, logs |

### `ai_service/parsers/web_parser.py`

| Symbol | Task | Role |
|--------|------|------|
| `USER_AGENT`, `TIMEOUT_S`, `MAX_REDIRECTS`, `MAX_HTML_BYTES` | P2-07 | `AI-Harness-Parser/0.1` (a generic name), 15 s, 5, 5 MiB |
| `_split_http_url(url)` | P2-07 | Validates scheme, host, credentials and port |
| `_check_public_host(host, port)` | P2-07 | Resolves the host and rejects non-public addresses |
| `_log_url(parts)` | P2-07 | URL without query and fragment, for logs |
| `_read_html(response)` | P2-07 | Content-type check, size-limited read, decoding |
| `fetch_html(url)` | P2-07 | The redirect loop and error mapping; logs `web.fetched` |
| `parse_website(url)` | P2-07 | Fetches, adds web metadata, builds the Document, logs |

### Design rules enforced by the code

- **One extractor.** A saved page and a fetched page go through the same function, so they give the same text
- **No server-side request to a private address.** Every hop is checked before it is requested
- **Bounded fetch.** Time, redirects and size are all capped
- **Generic client name.** The `User-Agent` carries no user or project detail
- **Short, fixed error messages.** No page content or internal address is echoed back
- **`requests.request("GET", …)`**, the form the course teaches, with a timeout

---

## Test Coverage

**Test files:** `AI/tests/test-scripts/`

| File | Task | Tests | What it proves |
|------|------|-------|----------------|
| `test_p2_file_parsers.py` (HTML part) | P2-06 | 3 | Dispatch and metadata; title and table cells; entities, scripts and styles |
| `test_p2_web_parser.py` | P2-07 | 8 | Offline fetch with full metadata and log lines; 404; timeout; non-HTTP URL; relative redirect; private redirect blocked; non-HTML and oversized responses |

**Total: 11 tests, all offline.**

**Not tested:** pages with a non-UTF-8 charset, a redirect loop of more than 5 hops, a response with a missing `Location`, an IPv6 address, and a page whose text is empty.

**Run tests:**
```powershell
cd AI-Harness\AI
python -m pytest tests\test-scripts\test_p2_file_parsers.py -k "html or harbor" -v -s
python -m pytest tests\test-scripts\test_p2_web_parser.py -v -s
```

**Result when this report was written:** `test_p2_web_parser.py` 8 passed; `test_p2_file_parsers.py` 16 passed.

---

## Integration with Other Phases

**Inputs used:** `require_file`, `base_metadata`, `log_parse_done`, `FetchError`, `ParseError` from [2.1](Phase2_1_Base_Registry_report.md); `beautifulsoup4` and `requests` from `requirements.txt`.

**Later phases:**
- **P3** receives one long line of text. If the nav and footer text matters for retrieval quality, the cleanup belongs there or in a later milestone
- **P4** can filter web chunks by `domain` and show `fetch_date` and `url` in a citation
- **2.3** maps `FetchError` to HTTP 502 and a URL `ParseError` to 400

---

## Commits

### TASK-M1-P2-06 and TASK-M1-P2-07 — HTML and website parsers

**Commit:** `feat(parsers): complete phase 2 m1 [TASK-M1-P2-09]` (`42a5b33`). Neither parser was committed on its own; both are part of the single commit that finished the phase.

**Files Created:**
- `ai_service/parsers/html_parser.py`
- `ai_service/parsers/web_parser.py`
- `tests/test-scripts/test_p2_web_parser.py` — 8 tests
- `tests/test-scripts/test_p2_file_parsers.py` — HTML tests (shared file)

---

## Objectives Achieved

✅ **M1-R07 (read and parse documents), HTML:** saved pages become a Document with text and title  
✅ **AI-18 (web pages), partly:** URL, domain, fetch date and page title are recorded  
✅ **Safe fetching:** private addresses, oversized pages, non-HTML responses and endless redirects are refused  
✅ **Offline tests:** no test uses the network  
⚠️ **Boilerplate kept:** navigation and footer text stays in the text  
⚠️ **Deferred from AI-18:** `robots.txt`, rate limiting, re-fetch schedule, PDF and YouTube links, domain trust classes

**Key principles:**
- **One extractor for both inputs**
- **Check before you connect**, on every redirect hop
- **Fail with a short, fixed message**

---

## Summary

**TASK-M1-P2-06 and M1-P2-07** deliver the HTML side of Phase 2:

- **M1-P2-06** adds `parse_html`, which extracts the body text and title of a saved page
- **M1-P2-07** adds `parse_website`, which downloads a public page under strict limits and passes it to the same extractor, adding `url`, `domain` and `fetch_date`

The text is one flat line and keeps navigation and footer words. See [2.1](Phase2_1_Base_Registry_report.md) for the base and [Phase2_Overall_report.md](Phase2_Overall_report.md).
