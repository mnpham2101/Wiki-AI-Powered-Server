# Milestone 2 — Migration Plans: Milestone 1 → capstone parity (AI Harness Level 2)

Source prompt: [`.claude/prompts/milestone-2-planning.md`](../../../../../.claude/prompts/milestone-2-planning.md)
Migrates from: [Milestone 1 plans](../milestone_1/README.md), the course-only design.
Migrates to: the capstone described in [*Curriculum vs Capstone — Gap Analysis*](Curriculum%20vs%20Capstone%20—%20Gap%20Analysis.html). Its code is archived in [`backend-backup/`](../../../../backend-backup/).

These are **migration plans, not task plans**. Each phase has an introduction, a from → to migration table with the reason each change is better, and diagrams comparing the old and new data paths. Tasks and subphases will be added once Milestone 1 is implemented and a codebase exists.

![Milestone 2 roadmap](../../../assets/m2-roadmap.svg)

## Phases

| Phase | Plan | Gap-analysis sections | Theme |
|---|---|---|---|
| 1 | [phase-1-setup-and-tool-use.md](phase-1-setup-and-tool-use.md) | §1.1 Setup & auth · §1.3 Tool use | Settings, provider auto-detect, ports & adapters, httpx, function calling, MCP server |
| 2 | [phase-2-chat-prompts-conversation.md](phase-2-chat-prompts-conversation.md) | §1.2 Chat completions · §1.9 Prompt templates · §1.10 Continuous chatbot | LLM adapters (gateway/Gemini), SSE streaming, versioned prompt registry, session context |
| 3 | [phase-3-parsing-and-splitting.md](phase-3-parsing-and-splitting.md) | §1.4 Chunking · §1.11 loaders | Format detection, canonical Markdown, structure-aware typed chunking, coverage verify, chunk-review gate |
| 4 | [phase-4-qdrant-embeddings.md](phase-4-qdrant-embeddings.md) | §1.5 Embeddings · §1.6 Vector DB | Embedder adapters, batching/backoff/cache, Chroma → Qdrant |
| 5 | [phase-5-hybrid-retrieval.md](phase-5-hybrid-retrieval.md) | §1.8 Retriever | Dense + BM25 → RRF → reranker, LangChain retriever adapter |
| 6 | [phase-6-rag-pipeline-and-evaluation.md](phase-6-rag-pipeline-and-evaluation.md) | §1.11 Full RAG · §1.12 Evaluation | Citation validation, feedback memory, streaming answers, reviewer agents, ragas |
| — | *not migrated* | §1.7 Graph RAG | Out of scope (see below) |

How this differs from the suggested grouping: "phase 3" was listed twice ("Pinecone → Qdrant" and "Qdrant + splitting strategy"), so it became P3 (vector DB) and P4 (splitting). Milestone 1 uses **Chroma**, not Pinecone, so the vector-store migration is **Chroma → Qdrant**.

**Execution order:** P4 must precede P3 (P4 defines chunks, P3 stores them). P2 runs in parallel. The critical path is M1 → P1 → P4 → P3 → P5 → P6.

![Phase execution order](../../../assets/phase-order.svg)

## Shared decisions (apply to every phase)

| # | Decision | Reason |
|---|---|---|
| D1 | The three processes stay: frontend → **backend** (`backend/app`, the only public API) → **AI service** (`AI/ai`). Capstone AI modules go to `AI/ai/<pkg>`; controller and storage concerns go to `backend/app`. | Keeps M1's clear separation and transparency; the capstone was one monolith. |
| D2 | **SQLite stays** (`sqlite3`), with new tables for sessions, feedback, review records and agent runs. | The capstone stored state in JSON files, which have no transactions, no queries and are prone to races. M1 is already better here. |
| D3 | **Ports and adapters**: `LLM`, `Embedder`, `VectorIndex`, `Retriever`, `Reranker` Protocols with dependency injection. The course implementations remain as selectable adapters. | Advanced and course APIs stay demonstrable side by side, as the gap analysis §2 advises, and tests use fakes. |
| D4 | **Qdrant** in local mode, with **one collection `harness_chunks`**, filtered by payload (`owner_type`, `owner_id`, `doc_id`, `version`) and indexed. Per-document delete or replace is a filter delete. The Chroma adapter is kept. | Matches the Level-2 single-collection requirement and avoids many small HNSW indexes. M1's per-document replace, which the capstone lacked, is preserved. |
| D5 | **Providers**: the course OpenAI-compatible gateway is the default, with model-scoped keys `LLM_API_KEY` and `EMBEDDING_API_KEY`. Gemini and local sentence-transformers are optional and auto-detected. | Parity with the capstone's multi-provider and offline modes without losing the verified gateway setup. |
| D6 | **Milestone 3, not M2**: Graph RAG / Neo4j, HF transformers/datasets, LangSmith, matplotlib/TSNE, PostgreSQL + RLS, JWT/OAuth, Redis/Celery, LangGraph, FastMCP, Docker compose. | These go beyond the capstone (Level-2 requirements) or are not recommended by the gap analysis. |
| D7 | Tests stay offline with fakes; live tests are marked `@pytest.mark.live`. | Same as M1. |

## Cross-phase contracts (reconciled after the phase plans were written)

| # | Contract | Owner → users | Resolution |
|---|---|---|---|
| C1 | Function calling | P1 → P2 | `LLM` has no `tools` parameter. P1 declares a separate `ToolCallingLLM` Protocol (`complete_with_tools(messages, tools, tool_choice, timeout) -> AssistantTurn`). P2's `OpenAIChatLLM` implements it; `GeminiChatLLM` declares `supports_tools = False`, so `/api/assistant` answers 501. |
| C2 | Chunk-type metadata key | P3 → P4, P5, P6 | Keep M1's `content_type`, which gains the value `diagram`. `chunk_type` (the capstone name) is accepted only as a filter alias. |
| C3 | `VectorIndex` methods | P4 → P1, P5, P6 | `upsert(records)`, `delete(filters)`, `search(vector, k, scope, filters=None)`, `iter_chunks(scope, filters=None)`, `count(filters)`, `stats()`, `ping()`. `scope` is required, so there is no unscoped search. The indexer bumps a per-owner revision after each write so P5 can invalidate its BM25 cache. |
| C4 | Point identity | P4 → P3 | Qdrant id = uuid5 of `{owner_type}:{owner_id}:{chunk_id}`. The chunk id stays M1's `{doc_id}:v{version}:{chunk_index}` and is kept in the payload. |
| C5 | Token counting | P2 → P3, P6 | One tiktoken `count_tokens`, M1 P1B's helper unchanged. |
| C6 | Retrieval call | P5 → P1, P6 | `Retriever.retrieve(user_id, query, k, *, strategy="hybrid", filters=None)`. `/api/ask` defaults to `hybrid`, replacing M1 decision X2 (dense). |
| C7 | Backend `AIClient` (httpx) | P1 → P6 | `ask(user_id, body)` replaces M1's `rag_query`. Adds `ask_stream` (async, SSE relay) and `retrieve` (reverses M1 X14). |
| C8 | Settings | P1 → all | P1's `Settings.from_env` owns every new variable, including P3's `VECTOR_BACKEND` / `QDRANT_PATH` / `EMBEDDING_PROVIDER`, P4's `PDF_PARSER` / `CHUNK_*`, and P5's `RERANKER_MODEL`. |
| C9 | Citation labels | P2 → P6 | M1's `[D<n>]` (user doc) and `[K<n>]` (core KB) labels stay. The capstone's integer `[n]` is not adopted. |

## Gap-analysis coverage

| § | Section | Phase | Notes |
|---|---|---|---|
| 1.1 | Basic setup & authentication | 1 | Pinecone, Neo4j and HF clients are not adopted (D6). |
| 1.2 | API calls (chat completions) | 2 | |
| 1.3 | Tool use (function calling) | 1 | Function calling and MCP. The capstone had only MCP. |
| 1.4 | Chunking | 3 | The LangChain splitters stay as selectable strategies. |
| 1.5 | Embeddings | 4 | |
| 1.6 | Vector database | 4 | |
| 1.7 | Graph DB & Graph RAG | — | Not migrated: the capstone has none, and the gap analysis judges it "forced" for document QA. |
| 1.8 | Retriever | 5 | |
| 1.9 | Prompt templates | 2 | |
| 1.10 | Continuous chatbot | 2 | M1's tiktoken history trimming is kept; the capstone lacked it. |
| 1.11 | Full RAG pipeline | 6 (loaders → 3) | |
| 1.12 | RAG evaluation | 6 | ragas is added beyond the capstone (gap §2.1 #7). |

## Diagrams

Each phase plan embeds its own diagrams comparing the Milestone 1 path (top band) with the Milestone 2 path (bottom band). Changed or new nodes are highlighted. Files are in [`assets/`](../../../assets/).

## Open items

These are the decisions that most change the M2 design. Each plan's §4 has the full list (P1 5 · P2 6 · P3 5 · P4 7 · P5 6 · P6 7).

| # | Question | Proposed default | Plan |
|---|---|---|---|
| 1 | Default reranker: lexical (capstone, offline) or cross-encoder (L2 AI-03; ~1 GB model download)? Should the lexical score be blended with the RRF score instead of replacing it? | Lexical, blended with RRF; cross-encoder available by setting | P5 |
| 2 | Should `/api/ask` default to `hybrid`? | Yes (C6) | P5, P6 |
| 3 | When citations fail validation: refuse, or answer with a flag? | Grounded refusal; the draft can be viewed | P6 |
| 4 | Moving M1's Chroma data: copy the vectors, or re-ingest through P3's new chunking? | Re-ingest, since the chunk model changes | P4 |
| 5 | Keep the capstone's ASPICE prompt modes and reviewer personas? | Generalise *general* and *verifiability*; ASPICE stays an optional pack | P2, P6 |
| 6 | Which tools may the LLM call via function calling? Should MCP clients need an `MCP_TOKEN` until JWT? | Read-only tools; optional token | P1 |
| 7 | Keep the file of a rejected upload? Can a trusted role skip the chunk-review gate? | Keep the file; no skip | P3 |
| 8 | Golden-set size for evaluation: 6 cases now, or AI-04's 50+? | 6 now, grow in M3 | P6 |

## Capstone defects found while planning (not shown in the gap analysis)

The phase agents read `backend-backup/` directly. The M2 plans fix or avoid these defects instead of copying them:

- **Gateway and providers**
  - `OpenAIEmbedder` sets no `base_url`, so it cannot reach the course gateway.
  - The default vector size is 3072 even for 1536-dimension models.
  - `GeminiEmbedder` silently returns fake hash vectors on any error.
  - Retry/backoff runs only on a test-injected path.
- **Indexing**
  - The indexer deletes a document's old points *before* embedding the new ones, so a failure leaves the document missing.
  - There is no per-document delete, and chunk ids are hashed from content only.
- **Parsing**
  - The PDF parser loses page numbers.
  - There is no HTML, URL or SVG ingestion.
- **MCP and health**
  - MCP `list_workspaces` lists every workspace to any caller.
  - `health_check` hard-codes the vector store as OK.
  - The three API-key validity checks contradict each other.
  - `httpx` is listed in the capstone's requirements but never used, so the M2 service clients are new design, not a port.
- **Retrieval**
  - The lexical reranker replaces the fusion score, so a dense-only match can be dropped.
  - The tokenizer splits hyphenated codes such as `ZX-4471`.
- **RAG and evaluation**
  - Answers that fail grounding are returned with `grounded=false` instead of being refused.
  - The streaming route never saves feedback.
  - `RunnablePassthrough` is imported but unused.
  - `TestAgent` skips citation checks.
