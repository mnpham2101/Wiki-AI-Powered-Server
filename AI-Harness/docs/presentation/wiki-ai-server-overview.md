---
title: Wiki AI Powered Server
description: Project goal, architecture, features and the next milestone
---

# Wiki AI Server

**Project Overview**

A local AI harness that answers questions from uploaded documents and a curated knowledge base.

# Project Goals

One controlled, curated knowledge platform with an AI harness that can be shipped on its own.

## Domain

### Enterprise Knowledge
- Multiple users with role-based access; separation of user workspace from shared core knowledge base. Core knowledge curated via human approval gate.
- Grounded answers drawn from retrieved passages with mandatory citations to source documents and ground verification against sources.
- Query and document guards: users cannot upload off-topic documents and system blocks unrelated questions via topic classification.
- Permission-aware retrieval with audit logging and governance dashboards; LangSmith observability and access controls to prevent cross-user leakage.
- **Technology**: LangGraph RAG with tool-calling agent for retrieval and validation; LangChain + Chroma vector store; incremental indexing for Drive/OneDrive/S3.

### Document Assessment
- AI agents assess documents against compliance rubrics (ASPICE in this Milestone) with structured numeric scores and paragraph-level evidence.
- Trainer approval gate: human-in-the-loop validation of assessment results before sign-off.
- Score consistency tracking across runs; bias and groundedness checks on assessments.
- **Technology**: LangGraph document parser with rubric compiler; MCP for document store; verification loop validates findings before release.
    

## Pain Points and Similar Products

![h:540 ](assets/overview-pain-points.svg)

## Evolution of Goals from 2 milestones

![h:540 Evolution of goals from Milestone 1 limits to Milestone 2 targets](assets/milestone-goals-evolution.svg)

# Project Architecture

Three services with clear boundaries, and a five-layer harness inside the AI service.

## Three modules: Frontend, Backend, AI

![h:540 ](assets/overview-architecture.svg)

## Milestone 1: Component Architecture

![h:700 Milestone 1 component architecture: parsing, chunking, embedding, retrieval and generation](assets/milestone-1-architecture.svg)

## Milestone 1: AI Data Path

![h:540 ](assets/overview-data-path.svg)

## Milestone 2: Five Layers of the AI Harness

![h:540 ](assets/overview-five-layers-migration.svg)

## Milestone 1: AI Features and Tools

- **Simple chain-based QA** LangChain `prompt | model | parser` chain (no agents); stateless single-turn answers via `/api/ask` with grounding and citations.
- **Parsing** LangChain `PyPDFLoader` and `UnstructuredHTMLLoader`; Python standard library for Markdown and SVG.
- **Chunking** `RecursiveCharacterTextSplitter`, `TokenTextSplitter` and `SemanticChunker`.
- **Embedding** `OpenAIEmbeddings` with `text-embedding-3-small`, stored in Chroma.
- **RAG** Vector search and `BM25Retriever`, then a grounded answer from `gpt-4o-mini`.


## Milestone 2: AI Features and Tools

**Core compliance drivers:**
- **Citation verification** LangGraph answer-validation agent; ground-check tool verifies claims against retrieved chunks; `[source]` badges link to cited passages with paragraph IDs.
- **Query & document guardrails** Semantic topic classifier blocks off-topic questions; document classifier enforces upload-time topic screening via `topic_profiles` admin gate.
- **ACL-trimmed retrieval** Service token auth on AI routes; per-user retrieval scope enforced via `user_context` in Chroma filters; cross-user leak tests in CI.
- **Governance & observability** LangSmith traces per step with `request_id`; persistent SQLite `audit_log` (append-only) for all decisions; cost ledger with token counts.
- **Document assessment** LangGraph rubric-evaluation agent; document parser outputs paragraph IDs; `trainer_approval` gate for assessment sign-off; MCP document-store for batch operations.
- **Incremental indexing** MCP connectors to Drive/OneDrive/S3 via `langchain-mcp-adapters`; re-embed on document replace; scheduler for background sync.
- **Verification loops** Answer validator checks grounding before release; assessment verifier re-runs checks on final scoring; both log to audit trail.


# Thank you!

Wiki AI Powered Server · Project Overview
