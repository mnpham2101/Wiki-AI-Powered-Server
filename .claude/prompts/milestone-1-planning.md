# Prompt — Milestone 1 Planning (AI Harness Level 2)

> Optimized restatement of the original request (2026-12-11). The literal API key is deliberately
> NOT stored here: this folder is tracked by git. The key lives in `AI-Harness/.env` (git-ignored).

## Role

You are the **architecture-agent** (see `.claude/agents/architecture-agent.md`). Your output for this
prompt is **planning documents and mock test assets only** — no production code is implemented and
no dev-agents are spawned. You may spawn further `architecture-agent` subagents to write independent
phase plans in parallel.

## Inputs to read

| Input | Path |
|---|---|
| Requirements | `AI-Harness/docs/requirements/*.md` (overall, frontend, AI, backend, feature_limitation) |
| Course scope | `C:/Users/MinhP/Documents/Work/AI_Study_Notes/document/study-notes/markdowns/curriculum-reference.md` and the other `*.md` notes in that folder |
| Project rules | `CLAUDE.md` (commit format, atomic tasks) |
| Existing frontend | `AI-Harness/frontend/lvl2` (React + Vite + TS, currently mock data only) |
| Previous backend | `AI-Harness/backend-backup` (reference only; Level-1 code, not reused as-is) |

## Hard constraints

1. **Milestone 1 only.** Plans cover Phases 0–6 below; nothing from later milestones (LangGraph, Qdrant, PostgreSQL RLS, JWT/OAuth, Docker, guardrails, RAGAS) unless a phase explicitly asks.
2. **Course scope only — keep it basic.** AI code may use only the libraries *and the specific APIs* taught in the course notes (`openai`, `langchain-openai`, `langchain-core`, `langchain-text-splitters`, `langchain-experimental` `SemanticChunker`, `langchain-community` loaders + `BM25Retriever`, `chromadb`, `tiktoken`, `requests`, `numpy`/`scipy`) plus the Python standard library. If a needed API is not taught, say so in the plan and choose the simplest taught alternative.
3. **Isolation.** Controller/UI logic (backend) never imports AI internals; AI never imports backend internals. They talk only through documented HTTP APIs.
4. **Transparency.** Plain folders and files; no encryption, hidden folders or locked folders.
5. **Tests use mocked data in every phase.** Unit tests must run offline (fake LLM / fake embeddings). Tests that hit the real LLM are opt-in (`pytest -m live`).
6. **Secrets.** API keys live only in `AI-Harness/.env` (git-ignored). `.env.example` holds placeholders.

## Architecture (Phase 0 decides details)

```
AI-Harness/backend/   controller logic + UI-facing logic (users, files, curation, AI proxy)  — FastAPI :8001
AI-Harness/AI/        AI logic + AI settings (LLM, parsers, chunking, Chroma, retrieval, RAG) — FastAPI :8002
AI-Harness/frontend/lvl2/   React UI; calls ONLY backend /api/*
Knowledge/User-Workspace/<user_id>/   each user's workspace (uploads, records)
Knowledge/Core-KB/                    curated core knowledge
```

## Phases (one plan file each)

Output folder: `AI-Harness/docs/planning/AI_lvl2/milestone_1/`

| Phase | Title | Scope |
|---|---|---|
| **0** | Architecture & environment | Folder architecture above; SVG of overall architecture and of API calls FE↔BE↔AI; Python env + dependencies; SQL database (SQLite, file-based, no server); API keys in `.env`; key smoke test. |
| **1A** | Backend controller & UI flows (no AI) | **M1-R01** user uploads / views / **replaces** a file → saved in the user's folder; log prints each action; frontend task to **add the missing Replace button**. **M1-R02** admin adds / removes a user → profile created and stored on server; log prints each action. **M1-R03** an uploaded document triggers a knowledge-curator review; on accept it is added to Core KB; test shows **2 files** in `Knowledge/User-Workspace/<child-folder>`. **M1-R04** CRUD + other wrapper APIs so the AI service and the frontend only call APIs. |
| **1B** | Basic AI connection (parallel to 1A) | **M1-R05** code to connect to the AI service (LLM). **M1-R06** single prompt chat and continuous (multi-turn) chat; tests prove the AI service works. |
| **2** | Parsers / loaders | **M1-R07** read and parse Markdown containing images and SVG, SVG files, PDF, HTML, and fetch a website — course libraries only. |
| **3** | Chunking strategies | **M1-R08** recursive text chunking by paragraph and by section patterns. **M1-R09** text vs images chunked separately. **M1-R10** tables vs text chunked separately. **M1-R11** token chunking. **M1-R12** chunking by programming language, plus a splitter that separates code snippets from text and images. **M1-R13** semantic chunking. Every test prints chunk content and metadata. |
| **4** | Chroma vector store | **M1-R14** step by step: install, connect, create collection, persist/manage/delete collections, inspect & retrieve, add, update & delete, query, metadata filters. **M1-R15** one collection per user + one Core-KB collection readable by all; class `UserDocumentStore`. **M1-R16** backend-facing wrappers for UC-1 (upload → approve for embedding) and UC-2 (replace → approve for embedding); logs show upload → embedding event → a query of the stored embeddings. |
| **5** | Retrieval | **M1-R17** functions + APIs for **dense** (vector similarity) and **sparse** (BM25 keyword) retrieval. |
| **6** | End-to-end integration | **M1-R18** UC-1: upload → approve for embedding → ask → answer from doc v1. **M1-R19** UC-2: replace with v2 → approve → ask the same question → answer shows the **updated** information. |

## Required content of every phase file

1. **Introduction:** what the phase does; inputs from other phases; outputs of this phase; an SVG of the data-flow path and the major API calls; subphases (groups of related, sequential tasks); which subphases can run in parallel; table mapping Task IDs → `M1-Rxx` and requirement IDs (BE-xx / AI-xx / FE-xx / CORE-xx).
2. **Per task:** files to create/modify with code snippets; test files with test code snippets; how to run the tests; expected log output.
3. **Task ID format:** `TASK-M1-P<phase>-<nn>` (e.g. `TASK-M1-P1A-03`), usable directly in commit subjects `[TASK-M1-P1A-03]`.

## Test-asset locations (mock data, created now by agents)

| Folder | Purpose |
|---|---|
| `AI-Harness/AI/tests/test-assets/` | AI-module-only tests: mock documents, diagrams, SVG. No dependency on backend/UI. |
| `AI-Harness/AI/tests/test-scripts/` | AI-module-only test code (`test_*.py`) and sample source-code files used as chunking input (`samples/`). |
| `Knowledge/Core-KB/tests-docs/` | Integration tests: Core-KB documents (md, html, pdf). |
| `Knowledge/Core-KB/tests-docs/test-assets/` | Integration tests: Core-KB diagrams / SVG. |
| `Knowledge/User-Workspace/test-docs/` | Integration tests: per-user documents (md, html, pdf). |
| `Knowledge/User-Workspace/test-docs/test-assets/` | Integration tests: per-user diagrams / SVG. |

Test documents must carry enough distinctive detail to make results unambiguous. For UC-2 the v2 document must differ clearly from v1 (different numbers/names), so the answer after replacement visibly changes.

## Resolved interpretations of the original wording

- "plants" = plans; "parse retrieval" = **sparse** retrieval; "continuous chat" = multi-turn chat with history.
- The original listed two "phase 1" items → split into **Phase 1A** (backend) and **Phase 1B** (AI connection), which run in parallel.
- "Install necessary SQL server" → **SQLite** via Python's `sqlite3` (no server process; a transparent `.db` file). This is the only SQL code the course teaches (`sqlite3.connect` in the Lvl2 cost-monitoring PDF); PostgreSQL appears there only as a named example. Confirmed by the user on 2026-12-11. PostgreSQL stays a later milestone (BE-04).
- **Guiding rule (user, 2026-12-11):** Milestone 1 keeps everything the same as the course materials. Chroma with multiple collections (one per user + `core_kb`) is course-taught and is the M1 design.
- LLM access: course LiteLLM gateway (`LLM_BASE_URL`), one key per model (`LLM_API_KEY` for `gpt-4o-mini`, `EMBEDDING_API_KEY` for `text-embedding-3-small`), values only in `AI-Harness/.env`.
- The original swapped the comments of the two `test-assets` folders; the table above uses the consistent meaning (Core-KB assets for core knowledge, User-Workspace assets per user).
- M1-R03 "2 files in `Knowledge/User-Workspace/<child-folder>`" → the uploaded document and its curation-review record are both stored in the uploader's workspace folder; on accept a copy is also placed in `Knowledge/Core-KB/`.
- Requirements specify Qdrant single-collection; this milestone uses **Chroma with per-user collections** as explicitly requested. Deviation is recorded in Phase 0.
- Auth for Milestone 1 is a simple `X-User-Id` header with roles checked in the backend; JWT/OAuth (BE-05 §5.6) is deferred.
