---
title: Wiki AI Powered Server
description: Project goal, architecture, features and the next milestone
---

# Wiki AI Powered Server

**Project Overview**

A local AI harness that answers questions from uploaded documents and a curated knowledge base.

# Project Goal

One controlled, curated knowledge platform with an AI harness that can be shipped on its own.

## Pain Points and Similar Products

![h:540 ](assets/overview-pain-points.svg)

# Project Architecture

Three services with clear boundaries, and a five-layer harness inside the AI service.

## Three Layers: Frontend, Backend, AI

![h:540 ](assets/overview-architecture.svg)

## Five Layers of the AI Harness

![h:540 ](assets/overview-five-layers-migration.svg)

# Project Features

What Milestone 1 covers, how data flows through the AI, and what Milestone 2 adds.

## Milestone 1: AI Features and Tools

- **Single agent** Single-prompt and multi-turn chat, without the five-layer structure.
- **Parsing** LangChain `PyPDFLoader` and `UnstructuredHTMLLoader`; Python standard library for Markdown and SVG.
- **Chunking** `RecursiveCharacterTextSplitter`, `TokenTextSplitter` and `SemanticChunker`.
- **Embedding** `OpenAIEmbeddings` with `text-embedding-3-small`, stored in Chroma.
- **RAG** Vector search and `BM25Retriever`, then a grounded answer from `gpt-4o-mini`.

## Milestone 1: AI Data Path

![h:540 ](assets/overview-data-path.svg)

## Milestone 2: Six Goals

1. **Five-layer refactor.** Reorganize the AI service without changing behavior.
2. **Workspace isolation.** No user can query another user's workspace.
3. **Topic guardrail.** Answer only the topics an admin switches on.
4. **User limits and usage.** Per-user limits, a usage ledger and tracing.
5. **MCP server and adapter.** FastMCP on the backend, LangChain MCP adapter in the AI service.
6. **Advanced tools agent.** A role-aware assistant that calls domain tools.

# Thank you!

Wiki AI Powered Server · Project Overview
