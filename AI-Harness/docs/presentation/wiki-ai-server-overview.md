---
title: Wiki AI Powered Server
description: Project goal, architecture, features and the next milestone
---

# Wiki AI Server

**Project Overview**

A local AI harness that answers questions from uploaded documents and a curated knowledge base.

# Project Goals

One controlled, curated knowledge platform with an AI harness that can be shipped on its own.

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

- **Single agent** Single-prompt and multi-turn chat, without the five-layer structure.
- **Parsing** LangChain `PyPDFLoader` and `UnstructuredHTMLLoader`; Python standard library for Markdown and SVG.
- **Chunking** `RecursiveCharacterTextSplitter`, `TokenTextSplitter` and `SemanticChunker`.
- **Embedding** `OpenAIEmbeddings` with `text-embedding-3-small`, stored in Chroma.
- **RAG** Vector search and `BM25Retriever`, then a grounded answer from `gpt-4o-mini`.


## Milestone 2: AI Features and Tools

- **Advanced tools agent** LangChain `create_agent` with middleware and `ToolRuntime`; LangGraph `InMemorySaver` checkpointer per user and session.
- **MCP** FastMCP server `ai-wiki` mounted in the backend at `/mcp`; `langchain-mcp-adapters` `load_mcp_tools` in the AI service.
- **Guardrails** Workspace isolation with an append-only SQLite `audit_log`; admin-switchable `topic_profiles` table.
- **Limits and usage** In-memory rate limiter; SQLite `usage_ledger` with cost from a price table; `UsageMetadataCallbackHandler`.
- **Tracing** LangSmith, opt-in by environment variable; `wrap_openai` and `run_config` add `request_id` metadata.


# Thank you!

Wiki AI Powered Server · Project Overview
