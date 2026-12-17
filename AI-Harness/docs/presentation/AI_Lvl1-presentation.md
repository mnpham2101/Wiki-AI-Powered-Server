---
title: ASPICE AI Workspace
description: Features and implementation of the ASPICE AI Workspace, a retrieval-augmented assistant for AUTOSAR and ASPICE documents
---

# ASPICE AI Workspace

**Features and Implementation**

A retrieval-augmented assistant that answers questions about AUTOSAR and ASPICE documents with cited sources.

## Table of contents

1. **Main Features** — use case flow, advantages, limitations
2. **Implementation** — architecture, pipelines, design choices
3. **AI Engineering Knowledge** — concepts applied in the project

# Main Features

## Use case flow

![h:420 Figure: use case flow from upload to cited answer](../assets/usecase-flow.svg)

## Advantages of the AI features

| Feature | How it works | Benefit |
| --- | --- | --- |
| **Feedback memory** | An answer that is not grounded is saved automatically. The user can rate an answer and add a comment. A similar new question shows a warning banner. | The user sees earlier weak answers before reading a new one. |
| **Session context** | A closed session is condensed into one summary and a list of references. It is stored only with user consent and deleted after 24 hours. | The context is short, unambiguous, and private. |
| **Cited answers** | Each statement carries a marker such as [1]. The system checks every marker against the retrieved sources. | The user can verify each statement in the source document. |
| **Hybrid retrieval** | Vector search finds similar meaning. Keyword search finds exact identifiers such as `SRS_BSW_00003`. | Both paraphrased questions and exact requirement IDs are found. |
| **Human review gate** | Parsed chunks are shown to the user before embedding. The user edits, approves, or rejects. | Parser errors do not enter the knowledge base. |

## Limitations

| Limitation | Effect |
| --- | --- |
| **No design suggestion.** The AI answers information-search questions only. It cannot yet propose a high-level or low-level design. | The user must write the design manually. |
| **Local context only.** The AI uses only the uploaded documents. It cannot suggest content from outside this context. | An answer is limited to the uploaded and approved documents. |
| **Stored context is not reused.** Session context and feedback are stored. The next question does not yet use them. | Each question is answered independently. |

# Implementation

## Architecture

![h:470 Figure: system architecture](../assets/architecture.svg)

## Ingestion pipeline

**Input:** raw PDF, DOCX, Markdown, or text file. **Output:** typed chunks with metadata.

![h:420 Figure: ingestion pipeline](../assets/task-202-ingestion-pipeline.svg)

## Ingestion design choices

| Choice | Reason |
| --- | --- |
| **PyMuPDF** | It was used because one library reads font sizes, tables, and drawings from a PDF. |
| **python-docx** | It was used because it reads headings and tables in document order. |
| **Canonical Markdown** | It was used because every parser then produces one format. The chunker never changes when a parser is added. |
| **Heading, then type split** | It was used because tables and diagrams stay out of prose chunks. Each type has its own size rule. |
| **Coverage check** | It was used because lost text must fail the ingestion. Nothing is dropped silently. |
| **Review before embedding** | It was used because a parser error is cheaper to fix before the embedding cost is paid. |

## Retrieval and answer pipeline

**Input:** user question, workspace, ASPICE process. **Output:** answer with numbered source citations.

![h:350 Figure: retrieval and answer pipeline](../assets/query-flow.svg)

## Retrieval design choices

| Choice | Reason |
| --- | --- |
| **Qdrant (local mode)** | It was used because it filters by payload and runs without a server. See the next slide. |
| **Gemini or OpenAI embeddings** | They were used because the provider is selected by the available API key. The embedder interface allows a change of provider. |
| **BM25 (rank-bm25)** | It was used because exact identifiers such as `SRS_BSW_00003` are weak in vector search. |
| **Reciprocal Rank Fusion** | It was used because it merges two ranked lists by rank only. Score scales do not need normalisation. |
| **Lexical reranker** | It was used because it has no extra dependency. A cross-encoder can replace it. |
| **Prompt registry** | It was used because versioned templates make prompt changes visible in tests. |

## Qdrant compared with FAISS

| Requirement | Qdrant | FAISS |
| --- | --- | --- |
| Filter by workspace, document, chunk type, requirement ID | Built in (payload filters) | Not built in |
| Delete one document | Delete by filter | Manual index rebuild |
| Store metadata with vectors | Payload stored with each point | Vectors only |
| Run without a separate service | Local mode in a folder | Library in process |
| Isolate workspaces | One collection per workspace | Manual |

## Agent evaluation pipeline

**Input:** test question. **Output:** human-approved verdict.

![h:420 Figure: agent evaluation pipeline](../assets/task-405-agent-eval-pipeline.svg)

## Agent evaluation design choices

| Choice | Reason |
| --- | --- |
| **Test agent reuses the query path** | It was used because the test result then equals what a real user sees. |
| **LLM as judge** | It was used because a free-form answer cannot be checked by a fixed assertion. |
| **Human approval** | It was used because a judge can be wrong. Only an approved run counts as ground truth. |
| **Persona as Markdown file** | It was used because a new reviewer needs one new file and no code change. |
| **Defensive JSON parsing** | It was used because an invalid verdict must raise an error. A verdict is never invented. |
| **Isolated batch errors** | It was used because one failed case must not stop the other cases. |

## Session context pipeline

**Input:** closed chat session. **Output:** consented, expiring context record.

![h:330 Figure: session context pipeline](../assets/session-context-flow.svg)

## Session context design choices

| Choice | Reason |
| --- | --- |
| **Consent as a required argument** | It was used because nothing may be written without a decision. A declined consent writes nothing. |
| **Check inside the chunk class** | It was used because the no-code and no-image rule must hold for every caller. |
| **Extractive condensing** | It was used because it needs no extra model call. The text stays faithful to the session. |
| **24-hour retention** | It was used because stored context must expire. Unreadable records are purged too. |
| **Atomic file write** | It was used because a crash must not leave a half-written record. |

# AI Engineering Knowledge

## Retrieval concepts

| Keyword | Description | In this project |
| --- | --- | --- |
| **RAG** | Retrieval-Augmented Generation. The model answers from retrieved passages. | Answers use only approved document chunks. |
| **Embedding** | A vector that represents the meaning of a text. | Gemini or OpenAI embeds every chunk and query. |
| **Vector database** | Storage for vectors with nearest-neighbour search. | Qdrant, one collection per workspace. |
| **Hybrid search** | Vector search plus keyword search. | Vector search plus BM25. |
| **Reranking** | A second scoring pass on the top candidates. | Lexical reranker selects the final top-k. |

## Chunking concepts

| Keyword | Description | In this project |
| --- | --- | --- |
| **Chunk** | A piece of a document that is embedded and retrieved alone. | About 400 tokens for text. |
| **Structure-aware split** | The cut follows headings, not a fixed length. | Split by heading first. |
| **Typed chunk** | Text, table, and diagram have separate rules. | A large table is split by rows with the header repeated. |
| **Overlap** | Repeated text at an arbitrary cut. | 12 percent, only when a section is cut by size. |
| **Heading path** | The section path stored with each chunk. | Added to the embedded text and kept for citation. |

## Prompting and grounding concepts

| Keyword | Description | In this project |
| --- | --- | --- |
| **Prompt template** | A fixed prompt with variables. | Four versioned modes: general, traceability, consistency, verifiability. |
| **Grounding** | The answer is limited to the supplied context. | A fixed not-found sentence when evidence is missing. |
| **Citation check** | Markers in the answer are matched to sources. | An unknown marker is reported as an issue. |
| **Prompt injection** | Document text that tries to give instructions. | Context is marked as data and indented. |
| **Context budget** | A limit on prompt size. | 12,000 characters. Whole items are dropped, never cut. |

## Agent and evaluation concepts

| Keyword | Description | In this project |
| --- | --- | --- |
| **LLM as judge** | A model scores another model's answer. | The reviewer agent scores faithfulness and relevance. |
| **Faithfulness** | Every claim is supported by the sources. | A claim outside the sources fails. |
| **Relevance** | The answer addresses the question. | Scored separately from faithfulness. |
| **Human in the loop** | A person makes the final decision. | Approval turns a verdict into ground truth. |
| **Feedback memory** | Past ratings are stored and recalled. | Similar questions show a warning banner. |

## Frameworks and engineering practice

| Keyword | Description | In this project |
| --- | --- | --- |
| **LangChain** | A framework that composes retriever, prompt, and model into a chain. | Used in one optional route, over the same retriever. |
| **LangGraph** | A library for agent workflows as a graph with state, branches, and loops. | Not used. The agent flow is a fixed sequence in plain Python. |
| **MCP** | Model Context Protocol. A standard way to expose tools to an AI client. | Six tools over JSON-RPC: search, query, upload, and others. |
| **Ports and adapters** | Modules depend on interfaces, not on vendors. | Tests replace the model and the store with fakes. |
| **Snapshot test** | A test that compares output to a stored copy. | A prompt change must update the snapshot. |

# Thank you!

ASPICE AI Workspace · Features and Implementation
