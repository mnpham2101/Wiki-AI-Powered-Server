# Milestone 2 — Migration Planning Prompt (architecture-agent)

## Role

Act as **architecture-agent** (see `.claude/agents/architecture-agent.md`). Produce **plans only**: no code, no commits. You may spawn parallel architecture-agent subagents, one per independent phase.

## Goal

Milestone 2 (M2) upgrades the Milestone 1 (M1) program so that it is **on par with the capstone program** that the gap analysis describes ("ASPICE AI Workspace").

- **M1 program:** the course-only design in `AI-Harness/docs/planning/AI_lvl2/milestone_1/`. Phase 0 §3 holds its contracts.
- **Capstone program:** the reference implementation now archived in `AI-Harness/backend-backup/`.

## Inputs

| Input | Path |
|---|---|
| Gap analysis (target definition) | `C:\Users\MinhP\Downloads\Curriculum vs Capstone — Gap Analysis.html` |
| M1 plans (migration "from") | `AI-Harness/docs/planning/AI_lvl2/milestone_1/` (README + phase-0 … phase-6) |
| Capstone code (migration "to") | `AI-Harness/backend-backup/app/` and `backend-backup/tests/` |
| Level-2 requirements (context, IDs) | `AI-Harness/docs/requirements/` |

## Rules

0. Save this prompt, optimized for clarity, to `.claude/prompts/milestone-2-planning.md` (this file) before doing anything else.
1. **One phase plan per gap-analysis section** (§1.1 Setup, §1.2 Chat completions, §1.3 Tool use, §1.4 Chunking, §1.5 Embeddings, §1.6 Vector DB, §1.7 Graph RAG, §1.8 Retriever, §1.9 Prompt templates, §1.10 Continuous chatbot, §1.11 Full RAG pipeline, §1.12 RAG evaluation). Related sections may be merged into one phase. The user's suggested grouping:
   - Phase 1: upgrade tools.
   - Phase 2: upgrade the API calls for chat completion.
   - Phase 3: replace the vector database with Qdrant.
   - Phase 4: add splitting strategies.
   - Further phases: the remaining sections.
2. Each phase plan contains, in order:
   1. **Introduction:** what the phase changes, and what it takes in and produces.
   2. **Migration table:** one row per item changed, with columns for the M1 "from", the M2 "to", and **why the change is better**.
   3. **Data-path diagrams:** where the data path changes, an SVG showing the **old (M1) path and the new (M2) path** for visual comparison.
3. **No tasks and no subphase details.** These are added once M1 is implemented and a codebase exists.
4. Files go in `AI-Harness/docs/planning/AI_lvl2/milestone_2/`, one file per phase, plus a `README.md` index. SVGs go in `milestone_2/assets/`.

## Resolved interpretations

- **"From" side:** the M1 plans (Chroma, the OpenAI SDK through the course gateway, LangChain splitters, BM25 and dense retrieval, SQLite). The gap analysis's "Curriculum Item" column describes the same course baseline.
- **"Pinecone → Qdrant":** M1 uses Chroma, not Pinecone, so the vector-store migration is **Chroma → Qdrant**.
- **The suggested "phase 3" was listed twice:** split into P3 (vector database plus embeddings) and P4 (parsing plus splitting strategies).
- **§1.7 Graph RAG:** not migrated, because the capstone has none and the gap analysis advises against it. The README records it as out of scope.
- **Keep what M1 does better than the capstone:**
  - SQLite rather than JSON-file storage.
  - Per-document delete and replace in the vector index.
  - Curator approval.
- **Keep the course APIs behind ports (adapters) instead of deleting them**, so both stay demonstrable, as the gap analysis's §2 judgement recommends.
- **Level-2 items beyond the capstone are left to Milestone 3**, e.g. PostgreSQL with RLS, JWT/OAuth, Celery/Redis, LangGraph, FastMCP. Plans may mention them only as "next step" notes.
