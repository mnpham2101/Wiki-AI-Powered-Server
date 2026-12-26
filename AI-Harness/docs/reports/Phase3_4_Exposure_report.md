# Phase 3.4 — Exposure (Dispatcher and API) Implementation Report

## Introduction

This report covers the two pieces that make the chunking strategies reachable: one Python entry point, and one HTTP route.

**Tasks Covered:**
- **TASK-M1-P3-11** — Dispatcher: `STRATEGIES` registry, `chunk`, `chunk_text` (`ai_service/chunking/dispatcher.py`)
- **TASK-M1-P3-12** — `POST /ai/chunk` route and its registration (`ai_service/api/routes_chunk.py`, `ai_service/api/app.py`)

**Key Implementation Details:**
- `STRATEGIES` is a plain `dict` with **8 names**. Each name maps to one strategy function. `chunk(documents, strategy, **params)` looks the name up and calls the function
- `chunk_text(text, strategy, metadata, **params)` wraps raw text in one `Document` and calls `chunk`. The route uses it
- An unknown name raises `ValueError` with the list of valid names. No strategy runs
- The route uses **FastAPI + pydantic**. The `strategy` field is a `Literal` of the 8 names, so a wrong name is rejected with **422** before any code runs
- `TypeError` and `ValueError` from a strategy (bad parameter name, bad value) become **400** with the error text
- The route is a plain `def`, not `async def`. FastAPI runs it in a **thread pool**, so a slow strategy (the semantic one calls the embeddings API) does not block the event loop
- `params` is passed through as `**params`. Every strategy parameter works over HTTP, including `encoding_name` for the token strategy (P3-13)
- No new library. FastAPI and pydantic are already used by the other routes ([Phase 1B](Phase1B3_Backend_Proxy_report.md), [Phase 2.3](Phase2_3_Integration_report.md))

## High-Level Architecture

![Phase 3 chunking data flow](../assets/phase-3-flow.svg)

> **Scope note.** This is the "front door" in the overall architecture in [Phase3_Overall_report.md](Phase3_Overall_report.md). It sits above all eight strategy reports and below the HTTP client. It imports the eight strategy functions, and from `base` it relies on the `chunk.done` log line that each strategy emits. It adds no chunk logic of its own.

### What the exposure layer does with a request

```
client
  │  POST /ai/chunk  {text, strategy, params, metadata}
  ▼
pydantic ChunkRequest ── strategy not in the 8 names ──▶ 422
  │
  ▼
post_chunk (plain def → thread pool)
  │  chunk_text(text, strategy, metadata, **params)
  ▼
chunk([Document(text, metadata)], strategy, **params)
  │  STRATEGIES[strategy](documents, **params)
  ▼
strategy function ── TypeError / ValueError ──▶ 400
  │
  ▼
list[Document] ──▶ ChunkResponse {chunks:[{page_content, metadata}]}  (200)
```

---

## Expected Output

All output below comes from a real run: `TestClient(create_app())` in a throwaway script, and `pytest -s`.

### The dispatcher

```python
>>> sorted(STRATEGIES), len(STRATEGIES)
(['code_language', 'code_mixed', 'recursive_paragraph', 'recursive_section',
  'semantic', 'table_text', 'text_image', 'token'], 8)

>>> chunk_text("def ping():\n    return 1\n", "code_language",
...            metadata={"source": "ping.py"}, chunk_size=200)
[Document(metadata={'source': 'ping.py', 'content_type': 'code', 'strategy': 'code_language',
                    'chunk_index': 0, 'section': '', 'language': 'python'},
          page_content='def ping():\n    return 1')]

>>> chunk([], "sentences")
ValueError: unknown strategy 'sentences'; choose one of ['code_language', 'code_mixed',
  'recursive_paragraph', 'recursive_section', 'semantic', 'table_text', 'text_image', 'token']
```

### The route: `text_image` (HTTP 200)

Request:

```json
{"text": "Intro.\n\n![Dome](dome.svg)\n\nOutro.", "strategy": "text_image",
 "metadata": {"source": "dome.md", "file_type": "md"}}
```

Response (3 chunks; the first and last have the same shape):

```json
{
  "chunks": [
    {"page_content": "Intro.",
     "metadata": {"source": "dome.md", "file_type": "md", "content_type": "text",
                  "strategy": "text_image", "chunk_index": 0, "section": "", "language": ""}},
    {"page_content": "![Dome](dome.svg)",
     "metadata": {"source": "dome.md", "file_type": "md", "content_type": "image",
                  "strategy": "text_image", "chunk_index": 1, "section": "", "language": "",
                  "image_src": "dome.svg", "image_alt": "Dome"}},
    {"page_content": "Outro.",
     "metadata": {"source": "dome.md", "file_type": "md", "content_type": "text",
                  "strategy": "text_image", "chunk_index": 2, "section": "", "language": ""}}
  ]
}
```

The request `metadata` is copied onto every chunk (`source`, `file_type`). The strategy adds its own keys.

### The route: `token` with `params` (HTTP 200)

Request: `{"text": "one two three four five six", "strategy": "token", "params": {"chunk_size": 3, "chunk_overlap": 0}}`

```json
{
  "chunks": [
    {"page_content": "one two three",
     "metadata": {"content_type": "text", "strategy": "token", "chunk_index": 0,
                  "section": "", "language": "", "token_count": 3}},
    {"page_content": " four five six",
     "metadata": {"content_type": "text", "strategy": "token", "chunk_index": 1,
                  "section": "", "language": "", "token_count": 3}}
  ]
}
```

Adding `"encoding_name": "cl100k_base"` to `params` is accepted and gives the same two chunks (the default encoding is the same family). So the P3-13 option is reachable over HTTP.

### The route: errors

**Unknown strategy: HTTP 422** (rejected by pydantic, before the dispatcher):

```json
{
  "detail": [
    {"type": "literal_error",
     "loc": ["body", "strategy"],
     "msg": "Input should be 'recursive_paragraph', 'recursive_section', 'text_image', 'table_text', 'token', 'code_language', 'code_mixed' or 'semantic'",
     "input": "sentences",
     "ctx": {"expected": "'recursive_paragraph', 'recursive_section', 'text_image', 'table_text', 'token', 'code_language', 'code_mixed' or 'semantic'"}}
  ]
}
```

**Bad parameter name: HTTP 400** (`params: {"size": 3}`):

```json
{"detail": "chunk_by_tokens() got an unexpected keyword argument 'size'"}
```

**Bad parameter value: HTTP 400** (`params: {"chunk_size": 0}`):

```json
{"detail": "chunk_size must be > 0, got 0"}
```

### Log line

Each strategy logs once when it finishes (logger `ai.chunking`):

```
INFO | ai.chunking | event=chunk.done strategy=text_image input_docs=1 chunks=3
```

The 422 case writes no `chunk.done` line, because no strategy runs.

### Parameters and defaults

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `text` | str | required | Raw text to chunk |
| `strategy` | Literal (8 names) | required | Wrong name gives 422 |
| `params` | dict | `{}` | Passed as `**params` to the strategy |
| `metadata` | dict of str/int/float/bool | `{}` | Copied onto every chunk. Nested values give 422 |

### Edge cases

| Case | Result |
|------|--------|
| Unknown strategy name in `chunk()` | `ValueError` (Python callers) |
| Unknown strategy name over HTTP | 422 from the `Literal` |
| Unknown or misspelled `params` key | 400 (`TypeError` message) |
| Invalid value such as `chunk_size = 0` | 400 (`ValueError` message) |
| `metadata = None` in `chunk_text` | Treated as `{}` |
| `metadata` dict is reused by the caller | Safe: `chunk_text` copies it with `dict(...)` |
| Semantic strategy, no embeddings key | Fails at runtime inside the strategy (see Limitations) |

Manual check from the plan, with the AI service running (`cd AI; ..\.venv\Scripts\python run_ai.py`). I did not start a server for this report. The same call through `TestClient` is covered by the tests:

```powershell
$body = @{ text = (Get-Content -Raw AI\tests\test-assets\p3-chunking\tables_workshop.md); strategy = "table_text" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8002/ai/chunk -ContentType "application/json" -Body $body |
  Select-Object -ExpandProperty chunks | ForEach-Object { $_.metadata.content_type }
# text, table, text, table, text
```

Running the same strategy on that file through the dispatcher gave `['text', 'table', 'text', 'table', 'text']`, matching the plan.

## Limitations

- ⚠️ **The `semantic` strategy needs a real embeddings call.** It uses `get_embeddings()` (configured by `EMBEDDING_API_KEY`). Without a key, the call fails inside the strategy. The route only catches `TypeError` and `ValueError`, so other errors give a 500. The route test replaces `get_embeddings` with `FakeEmbeddings`
- ⚠️ **Any `TypeError` or `ValueError` becomes 400**, even one raised by a bug deep inside a strategy. The message is returned as-is
- The route chunks **raw text only**. It does not read files or call parsers. A caller who has a file parses it first ([Phase 2](Phase2_Overall_report.md))
- `metadata` values must be flat (str, int, float, bool), so they stay safe for Chroma
- There is no limit on `text` size and no timeout in the route
- `params` values are JSON only. A caller cannot pass a Python object such as a custom `embeddings` instance

## Detailed Design

### 1. Test

**Strategy.** The dispatcher tests call Python directly. The route tests use FastAPI `TestClient`, so the full request path (pydantic, thread pool, error mapping) is exercised without a server.

| File | Test | What it exercises |
|------|------|-------------------|
| `test_chunk_dispatcher.py` | `test_registry_matches_phase0_contract` | `STRATEGIES` keys equal the 8 contract names |
| | `test_chunk_routes_to_the_named_strategy` | `chunk(..., "table_text")` returns `text, table, text` |
| | `test_chunk_text_wraps_raw_text_with_metadata` | `chunk_text` keeps `source`, finds `language == python`, passes `chunk_size` |
| | `test_unknown_strategy_raises` | `ValueError` with the message `unknown strategy 'sentences'` |
| `test_routes_chunk.py` | `test_post_chunk_returns_chunks_with_metadata` | 200, content types, `image_src`, `source` kept, `chunk.done` log line (via `caplog`) |
| | `test_post_chunk_passes_params` | `params` reach the strategy: `token_count` is `[3, 3]` |
| | `test_post_chunk_semantic_uses_get_embeddings` | `get_embeddings` is monkeypatched to `FakeEmbeddings`; 200 and 1 chunk |
| | `test_unknown_strategy_is_422_and_bad_param_is_400` | 422 for a bad name, 400 for a bad parameter |

The app is built in a **fixture**, not in the test body. `create_app()` calls `setup_logging(force=True)`, which would remove the `caplog` handler if it ran inside the test.

**How to run** (PowerShell, from `AI-Harness\AI`):

```powershell
cd AI
..\.venv\Scripts\python -m pytest tests/test-scripts/test_chunk_dispatcher.py tests/test-scripts/test_routes_chunk.py -s -v
```

`-v` lists each test. `-s` shows the chunks printed by `format_chunks` and the JSON responses printed by the route tests.

**Result:** `8 passed, 2 warnings` (the warnings are library deprecations from `langchain_experimental` and `chromadb`).

### 2. Implementation

#### Part A — the dispatcher (`dispatcher.py`)

**Step 1. Import every strategy and build the registry.**

```python
STRATEGIES = {
    "recursive_paragraph": chunk_by_paragraph,
    "recursive_section": chunk_by_section,
    "text_image": chunk_text_and_images,
    "table_text": chunk_tables_and_text,
    "token": chunk_by_tokens,
    "code_language": chunk_by_language,
    "code_mixed": chunk_code_and_text,
    "semantic": chunk_semantic,
}
```

The names are the Phase 0 contract. All strategies share one signature, `(documents, **params) -> list[Document]`, so a dict lookup is enough. Adding a ninth strategy means one import and one line here.

**Step 2. `chunk()` checks the name.**

```python
if strategy not in STRATEGIES:
    raise ValueError(f"unknown strategy {strategy!r}; choose one of {sorted(STRATEGIES)}")
```

The message lists the valid names in sorted order, so a typo is easy to fix.

**Step 3. `chunk()` calls the strategy.**

```python
return STRATEGIES[strategy](documents, **params)
```

> **Main API call.** `STRATEGIES[strategy](documents, **params)`: a dict lookup then a call with keyword arguments. It returns `list[Document]`, each with `page_content` and flat metadata. A wrong keyword makes Python raise `TypeError`. This is plain Python dispatch, not a library call.

**Step 4. `chunk_text()` wraps raw text.**

```python
return chunk([Document(page_content=text, metadata=dict(metadata or {}))], strategy, **params)
```

`dict(metadata or {})` handles `None` and makes a copy, so the caller's dict is not changed. `Document` is from `langchain_core.documents` (course: LangChain splitters and documents).

#### Part B — the route (`routes_chunk.py`)

**Step 1. Define the router.**

```python
router = APIRouter(prefix="/ai", tags=["chunking"])
```

With the `/chunk` path, the full URL is `/ai/chunk`, next to `/ai/health` and the parse and chat routes.

**Step 2. Define the request model.**

```python
Strategy = Literal["recursive_paragraph", ..., "semantic"]

class ChunkRequest(BaseModel):
    text: str
    strategy: Strategy
    params: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)
```

- `Literal` makes FastAPI return **422** for a wrong name, with the allowed list in the body
- `default_factory=dict` gives each request its own dict
- `metadata` is limited to flat values, to match the Chroma rule

**Step 3. Define the response models.**

```python
class ChunkOut(BaseModel):
    page_content: str
    metadata: dict[str, Any]

class ChunkResponse(BaseModel):
    chunks: list[ChunkOut]
```

`response_model=ChunkResponse` makes FastAPI check and document the output shape.

**Step 4. The handler is a plain `def`.**

```python
@router.post("/chunk", response_model=ChunkResponse)
def post_chunk(req: ChunkRequest) -> ChunkResponse:
```

> **Main API call.** `@router.post("/chunk", response_model=ChunkResponse)` on a **sync** function. FastAPI runs sync handlers in a thread pool, so the CPU work of splitting and the network call of the semantic strategy do not block other requests. It returns the pydantic `ChunkResponse` as JSON.

**Step 5. Call the dispatcher and map errors.**

```python
try:
    chunks = chunk_text(req.text, req.strategy, req.metadata, **req.params)
except (TypeError, ValueError) as exc:
    raise HTTPException(status_code=400, detail=str(exc)) from exc
```

- `req.params` is unpacked, so any strategy parameter works, including `chunk_size`, `chunk_overlap` and `encoding_name`
- `TypeError` means an unknown parameter name. `ValueError` means a bad value. Both are the caller's mistake, so 400
- `detail=str(exc)` returns the real message, as shown in Expected Output

**Step 6. Convert the result.**

```python
return ChunkResponse(chunks=[ChunkOut(page_content=c.page_content, metadata=c.metadata) for c in chunks])
```

Each `Document` becomes a `ChunkOut`. Metadata is already flat and JSON safe.

#### Part C — registration (`api/app.py`)

```python
from ai_service.api.routes_chunk import router as chunk_router
...
app.include_router(chunk_router)
```

`include_router` is the same call used for the chat and parse routers. The route is live once `create_app()` runs. The service listens on port 8002 (`run_ai.py`).

#### How the semantic strategy works through the route

`chunk_semantic` calls `get_embeddings()` from `ai_service.llm.client` when no `embeddings` object is given. That reads `EMBEDDING_API_KEY` from settings and calls the embeddings API at run time. The route test patches `ai_service.chunking.semantic.get_embeddings` to return `FakeEmbeddings`, so the test needs no key and no network. See the [Semantic report](Phase3_2_Semantic_report.md).

## Code Breakdown

### `ai_service/chunking/dispatcher.py`

| Symbol | Kind | Purpose |
|--------|------|---------|
| `STRATEGIES` | dict | Name to strategy function, 8 entries |
| `chunk(documents, strategy, **params)` | function | Check name, call strategy |
| `chunk_text(text, strategy, metadata=None, **params)` | function | Wrap text in one `Document`, call `chunk` |

### `ai_service/api/routes_chunk.py`

| Symbol | Kind | Purpose |
|--------|------|---------|
| `router` | `APIRouter` | Prefix `/ai`, tag `chunking` |
| `Strategy` | `Literal` | The 8 allowed names |
| `ChunkRequest` | pydantic model | `text`, `strategy`, `params`, `metadata` |
| `ChunkOut` / `ChunkResponse` | pydantic models | Response shape |
| `post_chunk` | sync handler | Call `chunk_text`, map errors, build response |

### Design rules enforced by the code

- One registry, one signature: every strategy is `(documents, **params) -> list[Document]`
- The registry names and the `Literal` list are the same 8 names (the test checks the registry; pydantic checks the route)
- Errors in the caller's input are 4xx: 422 for a bad name, 400 for a bad parameter
- The input `metadata` dict is copied, never changed
- The route is thin: no chunk logic, only wiring
- Plain `def` handler, so work runs off the event loop

## Test Coverage

| File | Tests |
|------|-------|
| `test_chunk_dispatcher.py` | 4 |
| `test_routes_chunk.py` | 4 |
| **Total** | **8** |

**Not tested:**
- ⏳ The semantic strategy with a real embeddings key (only `FakeEmbeddings`)
- ⏳ A 500 from an unexpected exception type
- ⏳ A real running server with `Invoke-RestMethod` (manual step above)
- ⏳ Very large `text` bodies

**Run:** `..\.venv\Scripts\python -m pytest tests/test-scripts/test_chunk_dispatcher.py tests/test-scripts/test_routes_chunk.py -s -v` (from `AI-Harness\AI`)

**Result:** `8 passed, 2 warnings`

## Integration with Other Phases

**Inputs used:**
- The 8 strategy functions from Phase 3.2 and 3.3 ([Paragraph](Phase3_2_Paragraph_report.md), [Section](Phase3_2_Section_report.md), [Text/Image](Phase3_2_Text_Image_report.md), [Table/Text](Phase3_2_Table_Text_report.md), [Token](Phase3_2_Token_report.md), [Code language](Phase3_2_Code_Language_report.md), [Semantic](Phase3_2_Semantic_report.md), [Code mixed](Phase3_3_Composite_Code_Mixed_report.md))
- `create_app()` and `get_settings()` from Phase 1B and Phase 2 (same app, same logging)
- `get_embeddings()` from `ai_service.llm.client`, for the semantic strategy

**Consumers:**
- **Phase 4 (embedding and storage)** calls `chunk(documents, strategy, **params)` directly after a parser, and stores the chunks in Chroma
- **The Node backend / any HTTP client** can call `POST /ai/chunk` to preview how a strategy splits text
- **Phase 3.5 (strategy per file type)** uses `chunk` and the names in `STRATEGIES`

## Commits

### TASK-M1-P3-11 — Dispatcher
- **Commit:** `a333956`
- **Files created:** `AI/ai_service/chunking/dispatcher.py`, `AI/tests/test-scripts/test_chunk_dispatcher.py`

### TASK-M1-P3-12 — `POST /ai/chunk`
- **Commit:** `8e14f5c`
- **Files created:** `AI/ai_service/api/routes_chunk.py`, `AI/tests/test-scripts/test_routes_chunk.py`
- **Files changed:** `AI/ai_service/api/app.py` (2 lines: import and `include_router`)

## Objectives Achieved

✅ One Python entry point, `chunk()`, for all 8 strategies
✅ `chunk_text()` for raw text with caller metadata
✅ Registry names match the Phase 0 contract (tested)
✅ `POST /ai/chunk` registered in the app and returning `{chunks:[{page_content, metadata}]}`
✅ Unknown strategy gives 422 with the allowed names
✅ Bad parameter name or value gives 400 with the real message
✅ `params` pass through, so `encoding_name` (P3-13) works over HTTP
✅ Semantic strategy works through the route using `get_embeddings`
✅ 8 tests pass

**Key principles:** one signature for all strategies, validate at the edge (pydantic), a thin route with no chunk logic, and a sync handler so the thread pool does the work.

## Summary

Phase 3.4 adds the front door to chunking. `chunk()` and `chunk_text()` look up one of 8 strategies in `STRATEGIES` and call it with the caller's parameters. `POST /ai/chunk` wraps that in a pydantic request and response, returns 422 for an unknown strategy and 400 for a bad parameter, and runs in the thread pool. Real runs produced the JSON shown above, and all 8 tests pass. The semantic strategy still needs `EMBEDDING_API_KEY` at run time, and the manual `Invoke-RestMethod` check needs a running service.
