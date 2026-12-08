# TASK-506 Breakdown — Close-Session Event and Save-Context Prompt

**Task list entry:** `TASK-506` Close-session event + consent popup (Phase 5,
03/10/2026, deliverable: *Close-Session Event & Save-Context Prompt*,
Minh Pham Ngoc). Follow-up to `TASK-408`, which delivered the backend
storage logic and explicitly left the API route and the consent UI open.

# Introduction

## What this is

A "close chat session" event in the frontend, plus the one API route it
calls. The event fires in two situations:

- the user clicks the **New Chat** button, or
- the user closes the browser (tab/window).

Either way the user is asked, in a popup, whether the session's condensed
context may be saved. Only an explicit *Save* reaches disk, through the
existing consent-gated `close_session()`.

```
New Chat click ─┐
                ├─> closeChatSession() -> consent popup -> POST /api/sessions/close
browser close ──┘                                          -> close_session(consent)
```

## What it delivers

- `backend/app/api/routes_sessions.py` — `POST /api/sessions/close`, wired
  into `create_app`.
- Request/response schemas in `backend/app/api/schemas.py`.
- Tests under `backend/tests/api/`.
- `frontend/index.html` / `frontend/app.js` — turn tracking, the
  save-context popup, the New Chat trigger, and the browser-close trigger.

## What it does not do

- **No viewer for saved sessions.** The popup only saves; listing or
  reloading saved context is a separate task.
- **No scheduler for the 24h purge.** Unchanged from `TASK-408`.
- **No custom popup at the moment of browser close.** Browsers do not allow
  a custom dialog or an async request-with-answer inside `beforeunload`
  (see *Design decisions*).

# Design decisions

- **Consent stays a request field, defaulting to nothing written.** The
  route forwards `consent` straight to `close_session()`; `false` is a
  successful no-op (`saved: false`), so *Don't save* and *dismissed* share
  one path and nothing is written before the user answers.
- **Browser close cannot ask on the spot.** `beforeunload` may only show
  the browser's own generic "leave site?" prompt. So on close the page
  keeps the unsaved session's turns in `localStorage` as a pending
  snapshot (no network call, nothing on the server), and the save-context
  popup is shown on the next page load; the snapshot is cleared once the
  user answers. This keeps "stored only with consent" literal.
- **Turns are tracked client-side per session.** The UI already holds each
  question/answer/sources; it records them in `state.turns` and sends them
  on close, so the backend needs no per-turn persistence.
- **One close function for both triggers.** `closeChatSession()` owns
  prompt → request → reset, so the two triggers cannot drift apart.

# Subtasks

Each subtask = one objective = one commit, `Task-ID: TASK-506`.

## ✅ [x] Subtask 1 — Docs: plan and tasklist entry

- This document and the `TASK-506` row in `tasklist.md`.

## ✅ [x] Subtask 2 — Close-session API route

- `schemas.py`: `CloseSessionTurn` (`question`, `answer`, `sources`),
  `CloseSessionRequest` (`workspace_id`, `session_id`, `consent`, `turns`),
  `CloseSessionResponse` (`saved`, `session_id`, `expires_at`).
- `routes_sessions.py`: `POST /api/sessions/close` → `close_session()` into
  `data_dir/session_contexts`; registered in `app.py`.

## ✅ [x] Subtask 3 — Route tests

- Consent `false` writes nothing; consent `true` persists a folder and
  returns `saved: true`; empty turns is a no-op; bad workspace id → 400.

## ✅ [x] Subtask 4 — Save-context popup and turn tracking

- Modal markup/styles in `index.html`; `state.turns` recording in
  `app.js`; `openSaveContextModal()` resolving `"save"` / `"discard"`;
  `closeChatSession()`.

## ✅ [x] Subtask 5 — Trigger: New Chat button

- `newChatBtn` handler calls `closeChatSession()` before resetting.

## ✅ [x] Subtask 6 — Trigger: browser close

- `beforeunload` guard and pending snapshot in `localStorage`; on load,
  show the popup for a leftover snapshot.

## ✅ [x] Subtask 7 — Docs: mark complete

- Update this document and `tasklist.md`.

# Known limitations

- A browser crash or killed process before `beforeunload` loses the
  snapshot; nothing is saved, which is the safe side of the consent rule.
- The snapshot is per browser profile; a session closed in one browser is
  not offered in another.
- Condensing remains extractive, as in `TASK-408`.

# Suggested order and commits

1 → 2 → 3 → 4 → 5 → 6 → 7, each its own commit, tagged `Task-ID: TASK-506`.
