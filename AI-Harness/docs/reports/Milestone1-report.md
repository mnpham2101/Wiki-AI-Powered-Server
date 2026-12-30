# Milestone 1 Report — Wiki AI Server

## Introduction

This document sums up Milestone 1. It lists the major limitations and the known bugs of the AI modules, as the starting point for Milestone 2.

In Milestone 1 a user can upload a document, approve it for embedding, and ask questions that are answered from it with sources.

## System design

### Frontend, backend and AI service

![Frontend, backend and AI service](../presentation/assets/overview-architecture.svg)

The three processes talk only over HTTP. The frontend calls the backend, and the backend calls the AI service. The AI service reads file content back through the backend API.

### Backend layers

![Backend layers](../assets/backend-architecture-overview.svg)

The diagram covers the Users, Files and Curation services. It does not show the AI proxy routes ([ai_proxy/](../../backend/app/ai_proxy/): approve embedding, chat, ask), which were added later.

### Major AI modules

![AI data path](../presentation/assets/overview-data-path.svg)

| Module (`AI/ai_service/`) | Role |
|---|---|
| `parsers/` | Reads Markdown, SVG, PDF, HTML and web pages |
| `chunking/` | Cuts documents into chunks (8 strategies) |
| `vectorstore/` | Embeds and stores chunks in Chroma |
| `retrieval/` | Finds chunks by meaning (dense) or by words (sparse) |
| `rag/` | Builds the prompt from the chunks and returns the answer with sources |
| `llm/` | Chat and embedding model clients, chat sessions |
| `api/` | HTTP routes under `/ai` |

## Core Features

- **Questions about uploaded documents.** Upload (`.md`, `.pdf`, `.html`, `.svg`), approve for embedding, then ask. The answer cites its sources. If nothing relevant is found, the system is instructed to say it does not know.
- **Multiple users with separate workspaces.** A search opens only the asking user's collection and the shared one, and the file API shows a user only their own files. This separation assumes the user id is genuine: sign-in checks no password.
- **Simple chat model, single process.** One stateless LLM with client-managed history (retrieve, build the prompt, call the model) answers each question. There is no tool calling or multi-step planning, and each service runs as one process.
- **Core knowledge and user knowledge are separate.** A user's documents stay in `user_<id>`. A document accepted by a curator is copied into `core_kb`, which every user can search. Answers tag them `[D]` and `[K]`.

## Core AI Technology

Libraries and APIs are listed in order of first use along the data path: parse, chunk, embed and store, retrieve, answer. "Parsing tools" are program code; the model does not call any of them.

The first words of **Usage** say whether the running web app (upload, approve, ask) reaches the API:

- **App**: used by the web app.
- **Preview**: runs only through the chunk preview, which stores nothing.
- **Unused**: implemented, but the web app never reaches it.
- **Tests**: used only by automated tests.

| Library | API | Usage |
|---|---|---|
| **LangChain** | `Document` | **App.** Common object for text and metadata, from parser to retrieval |
| | `PyPDFLoader` | **App.** Loads a PDF as one `Document` per page |
| | `RecursiveCharacterTextSplitter` | **App.** Cuts PDF and SVG text into chunks of 1000 characters with 200 overlap |
| | `RecursiveCharacterTextSplitter.from_language`, `Language.MARKDOWN` | **App.** Cuts Markdown and HTML at section headings (1000 characters, no overlap) |
| | `from_language` with programming languages (Python, JS, TS, Java, Go, Rust, C++ and others) | **Preview.** Cuts source code along its own syntax |
| | `TokenTextSplitter` | **Preview.** Cuts by token count |
| | `SemanticChunker` | **Preview.** Cuts where the meaning of sentences changes |
| | `OpenAIEmbeddings` | **Preview.** Embeds sentences for `SemanticChunker` only; stored chunks are embedded through Chroma |
| | `BM25Retriever` | **Unused.** Sparse (keyword) retrieval; the web app always asks for dense |
| | `ChatPromptTemplate` | **App.** Prompt with the rules, the retrieved context and the question |
| | `ChatOpenAI` | **App.** Chat completion that writes the answer (default `gpt-4o-mini`) |
| | `StrOutputParser` | **App.** Turns the model reply into plain text; chained as `prompt \| llm \| parser` |
| | `FakeListChatModel` | **Tests.** Stands in for the chat model |
| **pypdf** | PDF text extraction, `PdfReadError` | **App.** Runs inside `PyPDFLoader`; the project code catches its read errors |
| **Beautiful Soup** | `BeautifulSoup` | **App.** Extracts title and text from HTML |
| | `UnicodeDammit` | **Unused.** Detects the encoding of a fetched web page |
| **Parsing and chunking tools (this project)** | `parse_pdf` | **App.** Wraps `PyPDFLoader` and adds source and page metadata |
| | `parse_markdown` (`re`, `ElementTree`) | **App.** Keeps the text and records title, images and inline SVG |
| | `parse_html` (Beautiful Soup) | **App.** Drops scripts and styles, keeps visible text |
| | `parse_svg` (`ElementTree`) | **App.** Reads title, description and text labels |
| | `parse_website` | **Unused.** Fetches a public web page and parses its HTML |
| | Table, text-and-image and mixed-code chunkers (`re`) | **Preview.** Keep tables, images and code blocks apart from prose |
| **Chroma** | `PersistentClient` | **App.** Vector database stored on disk |
| | `OpenAIEmbeddingFunction` | **App.** Embeds chunks and questions (default `text-embedding-3-small`) |
| | `get_or_create_collection` | **App.** Opens `user_<id>` or `core_kb` with cosine distance |
| | `collection.get` | **App.** Finds a document's old chunks and verifies the new ones |
| | `collection.delete` | **App.** Removes the old chunks when a document is embedded again; removing a file does not call it |
| | `collection.add` | **App.** Stores chunk text and metadata |
| | `get_collection` | **App.** Opens the collections to search, without creating them |
| | `collection.count` | **App.** Skips empty collections and limits the number of results |
| | `collection.query` | **App.** Dense retrieval: the nearest 4 chunks from `user_<id>` and `core_kb` |
| | `list_collections` | **Unused.** Inspection of stored data |
| | `create_collection`, `delete_collection`, `update`, `upsert`, `peek` | **Unused.** Wrapped in the project code only |
| | `EphemeralClient` | **Tests.** In-memory database |
| **rank_bm25** | `BM25Okapi` (`get_scores`) | **Unused.** Scores the sparse results from `BM25Retriever` |
| **OpenAI SDK** | `OpenAI`, `chat.completions.create` | **Unused.** Multi-turn chat from Phase 1B, with retry on rate limits |
| | `embeddings.create` | **Unused.** Manual connection check only |
| **tiktoken** | `encoding_for_model`, `get_encoding` | **Preview.** Counts tokens for token chunking; also trims the history of the unused multi-turn chat |
| **Pydantic** | `BaseModel`, `Field` | **App.** Validates the AI service's input and output, such as question length and `k` from 1 to 20. Not used for structured model output |
| | `model_validator` | **Unused.** Rejects a chunk overlap that is not smaller than the chunk size; the web app never sends chunk settings |

## Milestone 1 limitations

### Phase 2: parsing tools still lose information

Example: the SVG parser reads only the title, description and text labels. Lines and arrows are ignored, so the relationships between components in an architecture diagram are lost. A diagram with "Frontend → Backend → Database" becomes three unconnected labels.

### Phase 3: only 2 of 8 chunking strategies are used

Embedding picks the strategy from the file type: `recursive_section` for Markdown and HTML, `recursive_paragraph` for PDF and SVG. The user or AI cannot choose a strategy or a chunk size. The other six strategies can only be previewed through `POST /ai/chunk`, which stores nothing.

### Phase 4: ingestion and storage

| Limitation | Effect |
|---|---|
| **Embedding is synchronous** | The request waits until the file is parsed, embedded and stored. The backend gives up after 60 s and marks the file `failed`, although the AI service may still finish storing it. |
| **The backend and the vector store are not kept in step** | Deleting a file or a user leaves the chunks searchable (see bugs below). |
| **Replace is not atomic** | Old chunks are deleted before new ones are added. If adding fails, the document is gone from search. |
| **The AI service's document and parse routes need no identity** | Any program running on the same computer can call port 8002 to read or delete any user's chunks, or to parse another user's file. Other computers cannot reach the service, because it listens on `127.0.0.1` only. See [test_p4_16_routes_documents.py](../../AI/tests/test-scripts/test_p4_16_routes_documents.py). |
| **Core knowledge is hard to manage** | A failed embedding into `core_kb` is only logged; the curator sees success. Accepting a newer upload as a new document leaves the older content searchable. |
| **The embedding model is fixed in practice** | Changing it needs every document embedded again, and nothing detects a mismatch. |

### Phase 5: basic retrieval

- **Two techniques only:** dense and sparse. There is no hybrid search or reranking, and the web app always uses dense with 4 chunks.
- **No training or tuning:** an off-the-shelf embedding model and chat model, with no relevance threshold. Dense search returns the nearest chunks even when none is relevant.
- **Default answer:** "I don't know based on the provided documents." The code returns it directly only when search finds nothing. Otherwise it relies on the model following the instruction.

### Phase 6: no conversation memory

Each question is answered on its own. Earlier messages stay on screen but are not sent to the model or to search, so follow-up questions can fail. The multi-turn chat from Phase 1B keeps history, but it does not read documents and the web app does not use it. The history screens show sample data.

## Suggested Milestone 2 features

### Features already planned

From the [Milestone 2 plans](../planning/AI_lvl2/milestone_2/README.md):

| Feature | Usages | Purpose |
|---|---|---|
| [Five-layer harness refactor](../planning/AI_lvl2/milestone_2/phase-1-five-layer-refactor.md) | Each new guard, tool or limit has one place to go | A failure can be traced to one layer; base for the items below |
| [Workspace isolation guardrail](../planning/AI_lvl2/milestone_2/phase-2-workspace-isolation-guardrail.md) | Refuses "what did another user upload?"; token between backend and AI service; audit log | Protect each user's data and keep evidence of attempts |
| [Topic guardrail](../planning/AI_lvl2/milestone_2/phase-3-topic-guardrail.md) | Admin switches the allowed topic, for example embedded engineering or AUTOSAR | Keep the server on its domain and save tokens |
| [User limits, usage and tracing](../planning/AI_lvl2/milestone_2/phase-4-user-limits-and-usage.md) | Rate limits, daily quotas, cost per user, LangSmith tracing | Control cost and see what each request did |
| [MCP server and LangChain adapter](../planning/AI_lvl2/milestone_2/phase-5-mcp-server-and-adapter.md) | MCP clients and IDE agents use the wiki; the project's own agent uses the same tools | One identity-checked tool surface, defined once |
| [Tool-calling assistant](../planning/AI_lvl2/milestone_2/phase-6-advanced-tools-agent.md) | Glossary lookup, CAN bus load calculation, listing own documents; memory per session | Answers based on real data, with tools limited by role |


### Gaps the plans do not cover

| Suggestion | Usages | Purpose |
|---|---|---|
| Remove vectors when a file or user is deleted | Delete in the web app also removes the content from answers | Fix the two data bugs below; do this first |
| Background ingestion with a status | Upload large files without waiting | Remove the timeout and wrong `failed` status |
| Memory for document questions | Follow-up questions on `/api/ask` (the planned memory is in assistant mode only) | Natural conversation over documents |
| Choice of chunking strategy | Pick a strategy per document, such as table or code | Use the strategies already built |
| Hybrid search and reranking | Combine dense and sparse results | Better answers for both exact codes and paraphrases |
| Read diagram relationships | Parse SVG lines and arrows | Answer "what connects to what" |

## Bugs and failed tests

### Removing the document and user can still query the info from the document

**Reproducing steps**

1. Log in as bob.
2. Bob uploads and embeds a document successfully.
3. Bob can query it and gets an answer from the document.
4. Bob deletes the document.
5. Bob asks the same question again.

- **Found:** the AI still answers with the same information.
- **Expected:** the AI does not know the answer, because the document is removed.
- **Cause:** [files/service.py](../../backend/app/files/service.py) `delete()` removes the file and the database row but never asks the AI service to remove the chunks. The AI route `DELETE /ai/documents/{doc_id}` exists and is not called.
- **Related:** if a curator had accepted the document, its copy in `core_kb` also remains.
- **Test:** [test_bug_delete_keeps_vectors.py](../../integration_tests/test_bug_delete_keeps_vectors.py), marked as an expected failure until the bug is fixed.

### A removed user's documents reappear for a new user with the same id

**Reproducing steps**

1. Bob uploads and embeds a document.
2. The admin removes bob.
3. The admin creates a new user with the id `bob`.
4. The new bob, who has no files, asks about the document.

- **Found:** the answer cites the old bob's document.
- **Expected:** a new user starts with an empty workspace.
- **Cause:** removing a user deletes the database rows and folders, but not the Chroma collection `user_bob`.

### A `.txt` file can be uploaded but not embedded

**Reproducing steps**

1. Upload a `.txt` file (accepted).
2. Click **Approve for embedding**.

- **Found:** error "embedding failed" (502), and the file is marked `failed`.
- **Expected:** the file is embedded, or the upload is refused.
- **Cause:** the backend allows `.txt`, but the AI service has no parser for it.

### Intermittent test failures in vector search

- **Found:** some runs of the AI test suite fail in isolation and retrieval tests that pass on the next run. In 14 consecutive runs, 2 had failures (1 test and 2 tests).
- **Error:** `chromadb.errors.InternalError: ... Error creating hnsw segment reader: Nothing found on disk` (chromadb 1.5.9).
- **Cause:** not known. The [Phase 4 report](Phase4_Overall_report.md) recorded the same error. It has not been observed or ruled out in normal use of the app.

### Test results (2026-12-29, offline)

| Suite | Result |
|---|---|
| AI service | 290 passed in a clean run; see the intermittent failures above |
| Backend | 116 passed |
| Integration | 12 passed, 1 expected failure (the delete bug) |

Tests that call the real model provider were not run.
