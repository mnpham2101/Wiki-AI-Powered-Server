# Milestone 1 — Implementation Plans (AI Harness Level 2)

Source prompt: [`.claude/prompts/milestone-1-planning.md`](../../../../../.claude/prompts/milestone-1-planning.md)
Shared contracts (normative): [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

![Milestone 1 roadmap](../../../assets/m1-roadmap.svg)

## Phases

| Phase | Plan | Scope | Depends on | Runs in parallel with | Status |
|---|---|---|---|---|---|
| 0 | [phase-0-architecture-environment.md](phase-0-architecture-environment.md) | Architecture, env, SQLite, keys, logging, health apps | — | — | — |
| 1A | [phase-1a-backend-controller-ui.md](phase-1a-backend-controller-ui.md) | Users, files (upload/view/replace), curation, CRUD APIs, frontend wiring — **no AI** | P0 | P1B, P2, P3 | — |
| 1B | [phase-1b-ai-connection-chat.md](phase-1b-ai-connection-chat.md) | LLM client, single + multi-turn chat, shared fakes | P0 | P1A | — |
| 2 | [phase-2-document-parsers.md](phase-2-document-parsers.md) | Markdown (images, SVG), SVG, PDF, HTML, website fetch | P0, P1B (fakes) | P1A, P3 | — |
| 3 | [phase-3-chunking-strategies.md](phase-3-chunking-strategies.md) | Recursive, text/image, table/text, token, code, semantic | P0, P1B (fakes) | P1A, P2 | — |
| 4 | [phase-4-chroma-vector-store.md](phase-4-chroma-vector-store.md) | Chroma step by step, per-user + core collections, UC-1/UC-2 embedding | P1A, P1B, P2, P3 | — | ✅ COMPLETE |
| 5 | [phase-5-retrieval-dense-sparse.md](phase-5-retrieval-dense-sparse.md) | Dense (vector) and sparse (BM25) retrieval | P4 | P6 frontend tasks | ✅ COMPLETE |
| 6 | [phase-6-integration-use-cases.md](phase-6-integration-use-cases.md) | RAG answer, UC-1 and UC-2 end to end | all | — | — |

Task counts: P0 8 · P1A 15 · P1B 10 · P2 9 · P3 12 · P4 20 · P5 8 · P6 17 (P6-02 withdrawn) — **99 tasks, 98 active**.

Critical path: **P0 → P1B → (P2 ∥ P3) → P4 → P5 → P6**. P1A runs beside P1B–P3 and must finish before P4's backend wrapper.

## Milestone requirements → phases

| M1 req | Statement | Phase |
|---|---|---|
| M1-R00 | Architecture, environment, SQL DB, API keys, diagrams | 0 |
| M1-R01 | Upload / view / replace a file in the user's folder; actions logged; Replace button task | 1A |
| M1-R02 | Admin adds / removes a user; profile stored on server; actions logged | 1A |
| M1-R03 | Document triggers curator review; accept adds to Core KB; 2 files in `User-Workspace/<child>` | 1A |
| M1-R04 | CRUD + wrapper APIs so frontend and AI only call APIs | 1A |
| M1-R05 | Connect to the AI service | 1B |
| M1-R06 | Single prompt chat and continuous chat; tests prove it works | 1B |
| M1-R07 | Parse markdown with images/SVG, SVG, PDF, HTML, fetch website | 2 |
| M1-R08 … R13 | Recursive (paragraph/section), text vs image, table vs text, token, code language + code/text/image, semantic chunking | 3 |
| M1-R14 | Chroma step by step: install → … → metadata filters | 4 |
| M1-R15 | Collection per user + one core collection; `UserDocumentStore` | 4 |
| M1-R16 | Backend wrappers for UC-1 / UC-2 embedding with logs | 4 |
| M1-R17 | Dense and sparse retrieval functions + APIs | 5 |
| M1-R18 | UC-1: upload → approve → ask | 6 |
| M1-R19 | UC-2: replace → approve → ask → updated answer | 6 |

## Task ID and commit convention

`TASK-M1-P<phase>-<nn>` (e.g. `TASK-M1-P1A-03`). Commit subject: `<type>(<scope>): <description> [TASK-M1-P1A-03]` (CLAUDE.md rules apply: atomic, ≤ 72 chars).

## Test data locations

| Folder | Holds | Phase subfolders |
|---|---|---|
| `AI-Harness/AI/tests/test-assets/` | AI-only mock docs, diagrams, SVG | `p1b/`, `p2-parsers/`, `p3-chunking/`, `p4-vectorstore/`, `p5-retrieval/` |
| `AI-Harness/AI/tests/test-scripts/` | AI tests `test_*.py`; mock source code in `samples/` | — |
| `Knowledge/User-Workspace/test-docs/` [`test-assets/`] | Per-user integration docs [diagrams] | `p1a/`, `usecase/` |
| `Knowledge/Core-KB/tests-docs/` [`test-assets/`] | Core-KB integration docs [diagrams] | — |

## Open items

1. ~~LLM gateway URL~~ **Resolved 2026-12-11.** Course gateway `https://aiportalapi.stu-platform.live/jpe` verified with both keys (`LLM_API_KEY` → `gpt-4o-mini`, `EMBEDDING_API_KEY` → `text-embedding-3-small`). Keys are model-scoped. See [P0-07](phase-0-architecture-environment.md#task-m1-p0-07--llm-key-smoke-test).
2. **M1 follows the course materials** (Phase 0 §2). Where the Level-2 requirements docs ask for more, M1 uses what the course teaches: SQLite via `sqlite3` (the course's only SQL code) instead of PostgreSQL; Chroma with one collection per user plus `core_kb` instead of a single Qdrant collection; an `X-User-Id` header instead of JWT; replaced documents' old chunks are removed from the index (files are archived). Confirmed with the user on 2026-12-11.
3. **Cross-phase decisions** that settle the phase plans' open questions are in [Phase 0 §3.9](phase-0-architecture-environment.md#39-cross-phase-decisions-resolving-the-phase-plans-open-questions).
