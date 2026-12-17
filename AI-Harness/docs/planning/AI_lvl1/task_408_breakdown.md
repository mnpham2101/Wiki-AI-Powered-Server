# TASK-408 Breakdown — Session Context Storage (Backend)

**Task list entry:** `TASK-408` Session Context Storage (Phase 4,
02/10/2026, deliverable: *Session Context Storage Module*, Minh Pham Ngoc).

# Introduction

## What this is

A backend-only module that condenses one closed chat session into a short,
unambiguous record — a summary of the main points plus the AUTOSAR
resources it relied on — and persists it only when the user consented,
in its own timestamped folder, for 24 hours.

```
session turns -> sanitize (drop images/code) -> condense (summary + references)
             -> consent gate -> folder named by close time -> context.json
             -> (24h later) purge_expired_sessions removes the folder
```

This is the storage/condensing primitive only. There is no UI yet to ask
the user for consent or to show saved sessions — a later task wires an API
route and the consent prompt around the functions delivered here.

## What it delivers

- `backend/app/session_context/models.py` — `SessionChunk`, `SessionContext`,
  `SessionContextError`.
- `backend/app/session_context/sanitize.py` — `strip_images_and_code()`,
  `contains_code_or_image()`.
- `backend/app/session_context/condense.py` — `SessionTurn`, `SessionSource`,
  `build_summary_chunk()`, `extract_reference_chunks()`,
  `build_session_chunks()`.
- `backend/app/session_context/storage.py` — `session_dir()`,
  `save_session()`, `load_session()`, `list_session_dirs()`,
  `purge_expired_sessions()`.
- `backend/app/session_context/service.py` — `close_session()`, the one
  consent-gated entry point that ties condensing and storage together.
- Tests under `backend/tests/session_context/`.

## What it does not do

- **No GUI, no consent prompt UI.** `close_session()` takes a plain
  `consent: bool` argument; a future UI supplies it after asking the user.
- **No HTTP route.** This task is the logic layer only, per the task
  note ("backend logic. No GUI yet"). Wiring `POST /api/sessions/close` (or
  similar) alongside the consent-prompt UI is a follow-up task.
- **No scheduler.** `purge_expired_sessions()` is a callable a future
  cron/startup hook invokes; TASK-408 does not add that hook.
- **No LLM call.** Condensing is deterministic/extractive over the
  question/answer text already produced by the session — it does not add a
  new call to `app.api.ports.LLMClient`.

# Concept

![Session context flow: chat turns are sanitized and condensed into a summary chunk and reference chunks, then — only if the user consented after closing the session — saved into a folder named after the close time, to be purged once 24 hours have passed](../../assets/session-context-flow.svg)

## 1. Sanitize — the one gate everything passes through

`strip_images_and_code()` removes fenced code blocks, inline code spans, and
Markdown/HTML images before any text is condensed. `contains_code_or_image()`
backs a second check inside `SessionChunk` itself (see *Design decisions*),
so "no image or code snippet is ever stored" holds even if a future caller
builds a chunk without going through the condenser.

## 2. Condense — two chunk kinds, nothing else

`build_summary_chunk(turns)` joins each turn's sanitized question/answer
into one capped, ordered block — the session's main points, not a
transcript dump. `extract_reference_chunks(turns)` pulls out AUTOSAR web
URLs mentioned in the text and local-document citations (filename +
heading) carried on each turn's sources, deduplicated in first-seen order.
`build_session_chunks()` returns the summary chunk followed by every
reference chunk — the full condensed context for one session.

## 3. Consent gate — the only way anything reaches disk

`close_session(base_dir, workspace_id, turns, consent=...)` is the single
entry point. A declined or missing consent (`consent=False`) is a pure
no-op — nothing is condensed to disk, there is no "write then delete"
window. Only `consent=True` builds the chunks and calls `save_session()`.

## 4. Storage — one folder per session, named by close time

`save_session()` writes `context.json` inside
`<base_dir>/<YYYY-MM-DD_HH-MM-SS>_<short-id>/`, atomic write (`tmp` file +
`os.replace`) under a lock — the same convention `app.agents.storage` and
`app.api.storage` already use for small JSON records. The short-id suffix
keeps folder names unique when two sessions close within the same second,
while the timestamp prefix keeps them sorted by close time.

## 5. Retention — a 24-hour hard ceiling

`SessionContext.expires_at` is `created_at + 24h`. `purge_expired_sessions()`
scans every session folder and deletes those whose record has expired —
including a folder whose record fails to load at all, so a corrupt record
cannot sit on disk forever just because it can't be parsed.

## Key concepts

| Term | Meaning here |
| --- | --- |
| `SessionChunk` | One condensed, unambiguous piece of context: `chunk_type` is `"summary"` or `"reference"`; construction itself rejects text containing code or image markup. |
| `SessionContext` | One session's full persisted record: `session_id`, `workspace_id`, `created_at`, `chunks`; `expires_at`/`is_expired()` derive the 24h retention. |
| `SessionTurn` / `SessionSource` | Minimal, storage-package-local copies of one Q&A turn and one cited source — no import-time dependency on `app.api.schemas` or `app.agents.models`, same reasoning TASK-405 used for `SourceRef`. |
| Consent gate | `close_session()`'s `consent` argument; `False` or missing turns means nothing is written. |
| Retention sweep | `purge_expired_sessions()` — a callable, not a background job; something else schedules it. |

# Design decisions

- **The "no image/code" rule is enforced inside `SessionChunk`, not only in
  the condenser.** `SessionChunk.__post_init__` calls
  `contains_code_or_image()` and raises `SessionContextError` if the text
  still contains a fenced/inline code span or a Markdown/HTML image. The
  hard requirement is "no image or code snippet are stored" — trusting every
  call site to have sanitized first would make that a convention, not a
  guarantee.
- **Consent is a required argument, not a config flag.** Modelling it as a
  boolean the caller must pass (rather than, say, a default-on setting)
  keeps "stored only per user's consent after the session closes" literal:
  there is exactly one code path to disk, and it is unreachable without an
  explicit `True`.
- **Retention is a sweep over plain JSON files, not an OS-level TTL.** Flat
  files have no built-in expiry, so `purge_expired_sessions()` is the
  mechanism; it treats an unreadable/corrupt folder as expired too, so
  retention stays a hard ceiling instead of best-effort.
- **Folder name = close-time timestamp + short id**, not the session id
  alone or the timestamp alone — sortable by time (what "named after the
  date and time" asks for) while still collision-safe.
- **Independent value types (`SessionSource`, `SessionTurn`)** instead of
  importing `app.api.schemas.Source` / `app.agents.models.SourceRef` — a
  storage-only package should not import the live API/agents layer; the
  fields needed here (`source_filename`, `heading_path`, `url`) are copied
  across the boundary instead, as `app.agents.models.SourceRef` already does
  for the same reason.
- **No new dependency.** The whole package is stdlib only (`re`, `json`,
  `os`, `threading`, `dataclasses`, `datetime`, `uuid`, `shutil`,
  `pathlib`), matching every other storage module in this backend.
- **Condensing is deterministic/extractive, not LLM-based.** Scope for this
  task is the storage/consent/retention mechanics; `build_summary_chunk()`'s
  body is a drop-in replacement point if a later task wants an LLM-written
  summary instead.

# Subtasks

Each subtask = one objective = one commit-sized unit, tests alongside.

## ✅ [x] Subtask 1 — Types

**Objective:** the value types every other piece shares, with the
image/code prohibition enforced at construction.

- `models.py`: `SessionContextError`; `SessionChunk` (frozen; `chunk_type`
  restricted to `"summary"`/`"reference"`, text non-empty, text rejected if
  it still contains code/image markup); `SessionContext` (frozen;
  `session_id`, `workspace_id`, `created_at`, `chunks`; `expires_at`
  property, `is_expired(now=None)`).

## ✅ [x] Subtask 2 — Sanitizer

**Objective:** one shared gate that strips code and images, usable both by
the condenser and by `SessionChunk`'s own validation.

- `sanitize.py`: `strip_images_and_code(text)` (removes fenced code, inline
  code, Markdown images, HTML `<img>`, then collapses the whitespace holes
  left behind); `contains_code_or_image(text)` (the boolean check backing
  `SessionChunk`'s validation).

## ✅ [x] Subtask 3 — Condenser

**Objective:** turn a session's turns into the two allowed chunk kinds.

- `condense.py`: `SessionSource` (`source_filename`, `heading_path`, `url`);
  `SessionTurn` (`question`, `answer`, `sources`); `build_summary_chunk(turns)`
  (sanitized, capped, ordered main points — raises if `turns` is empty);
  `extract_reference_chunks(turns)` (AUTOSAR URLs found in the text plus
  each source's URL/local citation, deduplicated, first-seen order);
  `build_session_chunks(turns)` (summary chunk followed by every reference
  chunk).

## ✅ [x] Subtask 4 — Storage

**Objective:** one timestamped folder per session, atomic write, and the
24-hour retention sweep.

- `storage.py`: `session_folder_name(session_id, created_at)`,
  `session_dir(base_dir, session_id, created_at)`; `save_session(base_dir,
  context)` (atomic write under a lock, same convention as
  `app.agents.storage`); `load_session(folder)`; `list_session_dirs(base_dir)`;
  `purge_expired_sessions(base_dir, now=None)` (deletes expired or
  unreadable folders, returns the session ids removed).

## ✅ [x] Subtask 5 — Consent gate and service entry point

**Objective:** the single call site that decides whether anything is ever
written to disk.

- `service.py`: `close_session(base_dir, workspace_id, turns, *, consent,
  session_id="", created_at=None)` — returns the saved `SessionContext`, or
  `None` when consent was withheld or there were no turns to condense.

## ✅ [x] Subtask 6 — Tests

**Objective:** verify behaviour with no network and no filesystem outside
`tmp_path`.

- `backend/tests/session_context/`: sanitizer (fenced/inline code removed,
  Markdown/HTML images removed, plain text untouched); `SessionChunk`
  construction rejecting code/image text and an unknown `chunk_type`;
  condenser (summary ordering and cap, reference dedup across URL and local
  citations, empty-turns error); storage (folder name format, round-trip
  save/load, `is_expired` boundary just under/over 24h, purge removing only
  expired folders and leaving fresh ones, purge removing an unreadable
  folder); service (`consent=False` writes nothing, `consent=True` persists
  and returns the record, empty `turns` is a no-op regardless of consent).

# Known limitations

- **Condensing is extractive, not abstractive.** "Main points" is the
  sanitized Q&A text itself (capped and ordered), not a true LLM-generated
  summary. Swapping in an LLM summarizer later only touches
  `build_summary_chunk()`'s body.
- **Inline-code stripping is syntax-based, not semantic.** Any text wrapped
  in single backticks is removed, including a non-code identifier a user
  happened to format that way. Accepted as the safer side of the "no code
  snippet" hard constraint; revisit if it proves too aggressive once this
  runs on real sessions.
- **The retention sweep is not scheduled.** Until something (a cron job, a
  FastAPI startup hook) calls `purge_expired_sessions()` periodically,
  expired folders remain on disk until the next call.
- **No HTTP surface yet.** `close_session()` and `purge_expired_sessions()`
  are plain functions; the next task is the API route plus the GUI consent
  prompt that calls them.

# Suggested order and commits

1 → 2 → 3 → 4 → 5 → 6, each its own commit, tagged `Task-ID: TASK-408`.
