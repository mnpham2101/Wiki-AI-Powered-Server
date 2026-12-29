# Phase 6 — Full Use-Case Integration (UC-1, UC-2)

Plan: `m1-answer-questions-from-uploaded-and-replaced-documents`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

---

## 1. Introduction

### What this phase does

Phase 6 connects all the earlier phases into the two Milestone 1 use cases:

- **M1-R18, UC-1.** A user uploads a document, approves it for embedding, asks a question, and the answer contains the facts from **v1**.
- **M1-R19, UC-2.** The user replaces the document with v2, approves it again, and asks the **same** question. The answer contains the **v2** facts and none of the v1 facts. The vector store holds only v2 chunks for that `doc_id`, and the v1 file is archived on disk.

Phase 6 adds six pieces:

1. A basic RAG chain in the AI service (`AI/ai_service/rag/`). It retrieves with Phase 5, tags each chunk `[D1]` (user document) or `[K1]` (core knowledge), runs the course LCEL chain `prompt | llm | StrOutputParser()`, and returns `{answer, sources}`.
2. `POST /ai/rag/query` (AI service) and `POST /api/ask` (backend proxy through `ai_client`).
3. **Core-KB embedding on curator accept.** When a knowledge curator accepts a document (P1A curation), the backend embeds it into `core_kb`, so every user can retrieve it (P6-16, P6-17).
4. Cross-service integration tests in `AI-Harness/integration_tests/`. Both FastAPI apps run in the same process and call each other through TestClients. Offline variants use fakes; `@pytest.mark.live` variants use the real LLM. There is also a demo script that runs against the live services.
5. Two small frontend tasks: the prompt panel calls `POST /api/ask`, and MaterialsTab gets an **Approve for embedding** button.
6. **Structured RAG guardrails via ChatPromptTemplate.** The RAG prompt uses `ChatPromptTemplate.from_messages()` with a system message that enforces strict hallucination prevention: use only context facts, cite sources with tags like `[D1]` or `[K1]`, and reply with the fixed "I don't know" message if the answer is not in the provided context. This builds on P1B's basic system prompts, evolving them into RAG-specific controls for retrieval-augmented queries.

### Core RAG concepts used

| Concept | How Phase 6 uses it |
|---|---|
| LCEL chain `prompt \| llm \| StrOutputParser()` | `build_rag_chain(llm)` |
| `ChatPromptTemplate`, `{context}` / `{question}` placeholders, "if you don't know, say you don't know" | `RAG_PROMPT` |
| `ChatPromptTemplate.from_messages([("system", …), ("human", …)])` | rules go in the system message, data goes in the human message |
| `RunnablePassthrough` carries the question beside the context | see the note below |
| Full RAG: `ChatOpenAI`, `ChatPromptTemplate`, `StrOutputParser` | — |
| Put important instructions at the start and the end; ask for citations; allow "I don't know" | rules in the system message, plus a short reminder after the question |

**The problem: Naive approach (embedding retriever in chain).**

If you embed the retriever directly in the LCEL chain, document metadata is lost:

```python
# ❌ NAIVE: Retriever embedded in chain
retriever = ...  # returns list[Document]
llm = ChatOpenAI(model="gpt-4o-mini")
prompt = ChatPromptTemplate.from_messages([
    ("system", "Answer using the context."),
    ("human", "Context:\n{context}\n\nQuestion: {question}")
])

# ⚠️ Chain embeds retriever directly
chain = {
    "context": retriever,  # Returns Document objects
    "question": RunnablePassthrough()
} | prompt | llm | StrOutputParser()

result = chain.invoke({"question": "What is the warranty?"})
print(result)
# Output: "The warranty covers parts and labor for 24 months."
# Problem: Just a string—no way to cite [D1], [K1], etc.
```

**Why this fails for [AI-08: Citation Quality Enforcement](../../requirements/3.%20requirements_AI_lvl2.md#ai-08--citation-quality-enforcement):**

- The retriever returns `Document` objects with metadata: `doc_id`, `version`, `section`, `chunk_index`.
- When the chain coerces `Document` → string for the prompt, **metadata is discarded**.
- The LLM generates an answer, then `StrOutputParser()` extracts only the text.
- **Result:** You have only the final answer text but cannot:
  - Know which document each fact came from
  - Tag citations as `[D1]`, `[K1]`, etc.
  - Return a structured `sources[]` list for the UI
  - Validate citations against retrieved sources (AI-08 enforcement)
  - Regenerate the answer if citations are invalid

**The solution: Retrieval before chain**

```python
# ✅ PHASE 6: Retrieve first, format context, then chain

# Step 1: Retrieve and keep metadata
chunks = retrieve(user_id="alice", query="What is the warranty?", k=4)
# Returns: list[RetrievedChunk] with .content and .metadata
# Example metadata:
# {
#   "doc_id": "doc_warranty", "version": 1, "source": "warranty.pdf",
#   "section": "Coverage", "owner_type": "user"
# }

# Step 2: Format context with tags and extract source metadata
context_text, sources = format_context(chunks)
# context_text: "[D1] source=warranty.pdf version=1 section=Coverage\nThe warranty covers parts..."
# sources: [{"label": "D1", "doc_id": "doc_warranty", "version": 1, ...}]

# Step 3: Build chain WITHOUT retriever
llm = ChatOpenAI(model="gpt-4o-mini")
chain = RAG_PROMPT | llm | StrOutputParser()

# Step 4: Invoke with pre-formatted strings (not Document objects)
answer_text = chain.invoke({
    "context": context_text,
    "question": "What is the warranty?"
})
# answer_text: "The warranty covers parts and labor for 24 months [D1]. ..."

# Step 5: Return structured result with sources retained
result = {
    "answer": answer_text,
    "sources": sources  # ✅ Full metadata preserved for validation
}
# Now you can:
# - Validate that cited tags [D1] exist in sources
# - Show source attribution in the UI with document info
# - Regenerate if citations don't match retrieved sources (AI-08)
```

**Key differences:**

| Step | Naive Approach | Phase 6 Approach |
|---|---|---|
| 1. Retrieval | Retriever embedded in chain | Called separately, metadata retained |
| 2. Context passing | Document objects → coerced to string | Pre-formatted string with tags |
| 3. Chain execution | Loses metadata during coercion | Works with clean strings, no coercion |
| 4. Output | Just answer text | Answer + sources metadata |
| 5. AI-08 support | ❌ Impossible | ✅ Enabled |

- Embedding a retriever inside the LCEL chain dict would prevent returning the retrieved `Document`s separately for sources (needed for [AI-08: Citation Quality Enforcement](../../requirements/3.%20requirements_AI_lvl2.md#ai-08--citation-quality-enforcement)).
- Phase 6 therefore calls Phase 5 `retrieve()` once, formats the context, and invokes the chain with `{"context": str, "question": str}`.
- The chain then applies `prompt`, `llm`, and `StrOutputParser` as normal.
- No advanced APIs like `RunnableLambda` or `with_structured_output` are needed.

**[AI-06: Structured Answer Template](../../requirements/3.%20requirements_AI_lvl2.md#ai-06--structured-answer-template) is kept basic for M1.**
- The answer is plain text with inline `[Dn]`/`[Kn]` tags plus a structured `sources[]` list.
- Full structured output with a Pydantic `AnswerModel` and `.with_structured_output()` is deferred to a later milestone.
- M1 focuses on basic guardrails and citation support; M2+ will enforce formal answer schemas.

### Inputs from other phases

| From | What P6 uses |
|---|---|
| P0 | §3.1 folder layout, including `integration_tests/` with `pytest.ini`; §3.3 / §3.4 endpoints; §3.6 log format; §3.7 metadata keys; §3.8 fakes; `create_app()` in both services |
| P1A | `POST /api/users`, `POST /api/files`, `PUT /api/files/{doc_id}` (archives the old file to `archive/v<N>/` and keeps the original filename, E11), `GET /api/files/{doc_id}`, `GET /api/files/{doc_id}/content`, the curation routes (`POST /api/files/{doc_id}/curation`, `POST /api/curation/{doc_id}/accept`), the `current_user` / `get_db` / `get_app_settings` dependencies (`app/deps.py`), and the frontend `src/api/http.ts` (`request`, `requestRaw`), `src/api/files.ts` and MaterialsTab with its Replace button |
| P1B | `get_chat_model(override=None, settings=None)` (chat model, `LLM_API_KEY`), `get_chroma_embedding_function()` (`EMBEDDING_API_KEY`; keys are model-scoped with **no fallback**; both use `LLM_BASE_URL`), `FakeEmbeddingFunction` and `make_echo_chat_model()` in `ai_service/llm/fakes.py`, and backend `app/ai_client.py` (`AIClient(base_url, http=requests, timeout=60.0)`, `_post`, `AIServiceError(status_code, detail)`, `get_ai_client()`) |
| P2 / P3 | `parse()` / `chunk()`, called inside P4's `EmbeddingService` (P6 does not call them directly) |
| P4 | `EmbeddingService` (A3) and the dependencies `get_chroma_client`, `get_backend_client` and `get_embedding_service` in `ai_service/api/deps.py`. Also `ai_service.vectorstore.client.connect(path)`, `BackendClient(base_url=None, http=requests, timeout=30)`, the in-process wiring pattern of P4-19, `POST /api/files/{doc_id}/approve-embedding` (P4-18), `AIClient.embed_document` (P4-17), `POST /ai/documents/embed` and `GET /ai/collections/{name}/items` |
| P5 | `from ai_service.retrieval import retrieve, RetrievedChunk`; `retrieve(user_id, query, strategy="dense", k=4, *, where=None, client=None, embedding_function=None) -> list[RetrievedChunk]` searches `user_<id>` plus `core_kb`; the dependency `get_embedding_function` in `ai_service/api/routes_retrieve.py` (the Chroma client dependency is P4's `get_chroma_client`, reused) |

### Contracts used (reconciled with the final upstream plans)

| # | Name / behaviour | Owner | Where P6 relies on it |
|---|---|---|---|
| A1 | `retrieve(user_id, query, strategy="dense", k=4, *, where=None, client=None, embedding_function=None) -> list[RetrievedChunk]`. `RetrievedChunk(content: str, metadata: dict, score: float)` is a frozen dataclass with `.to_dict()`. Its metadata holds the §3.7 keys plus `chunk_id`, `owner_type` and `owner_id`. Raises `ValueError` on bad input. Logs `event=retrieve.done` | P5 (P5-02, P5-05) | `ai_service/rag/chain.py`, `ai_service/rag/prompt.py` |
| A2 | The FastAPI dependency for the Chroma client is `get_chroma_client()` in `ai_service/api/deps.py` (A3). P5-06 **reuses it** and does not define a second one; `routes_retrieve.py` only re-exports the same object (`deps.get_chroma_client is routes_retrieve.get_chroma_client` is `True`). `get_embedding_function()` is defined in `ai_service/api/routes_retrieve.py`. `/ai/rag/query` reuses **the same two functions**, so one override each serves the P4, P5 and P6 routes | P5 (P5-06) | `routes_rag.py`, harness |
| A3 | `AI/ai_service/api/deps.py` (P4-16) defines `get_chroma_client()` (`lru_cache`, `connect()`), `get_backend_client()` → `BackendClient()`, and `get_embedding_service(client=Depends(get_chroma_client), backend=Depends(get_backend_client))` → `EmbeddingService(client, backend=backend)`. `routes_documents.py` uses `get_embedding_service`. `EmbeddingService(client, embedding_function=None, backend=None, parse_fn=default_parse, chunk_fn=default_chunk, strategy=DEFAULT_STRATEGY)` (`recursive_section`); its `embed_document(owner_type, owner_id, doc_id, version, filename, source_user_id=None)` replaces chunks (delete `where doc_id`, then add, D8) and verifies them. `owner_type="core"` writes to `core_kb`; `source_user_id` is the `X-User-Id` used to fetch the file. Stores (P4-10/12): `UserDocumentStore(client: ClientAPI, user_id: str, embedding_function=None)` and `CoreKBStore(client: ClientAPI, embedding_function=None)`. P6 reads them only through `GET /ai/collections/{name}/items` | P4 (P4-10, P4-12, P4-15, P4-16) | harness, P6-11, P6-17 |
| A4 | `ai_service.backend_client.BackendClient(base_url: str \| None = None, http=requests, timeout: float = 30)` calls `self.http.request("GET", url, headers={"X-User-Id": …}, timeout=…)`. A TestClient can be passed as `http=` (P4-19) | P4 (P4-14) | harness |
| A5 | `app.ai_client` (import `get_ai_client` from here, **not** `app.deps`): `AIClient(base_url, http=requests, timeout=60.0)`, `_post(path, user_id, payload)` (uses `self.http.request("POST", …)`), `AIServiceError(status_code, detail)`, `get_ai_client()`. `app.deps.current_user` returns the user row as a dict or raises 401 | P1B, P1A (P1A-01) | P6-06, P6-07, P6-16, P6-17, harness |
| A6 | `AIClient.embed_document(owner_id, doc_id, version, filename)` (P4-17) supports user documents only and already goes through `_post`. **P6-16** adds the keyword-only arguments `owner_type="user"` and `source_user_id=None`. P4-18's positional call and P4-17's tests keep working | P4 → P6-16 | P6-17 |
| A7 | Routes that call another service are plain `def`, not `async def`. They run in the threadpool, so a nested in-process call (backend → AI → backend) cannot block the event loop | P1A / P4 / P6 | P6-08 |
| A8 | `make_echo_chat_model()` in `ai_service/llm/fakes.py` is a `RunnableLambda` that replies `"ECHO:\n"` plus the content of every message it receives (system and human). The echoed text therefore contains the retrieved context | P1B | offline tests |
| A9 | Log events owned by other phases: `user.created`, `file.uploaded`, `file.replaced … archived=`, `file.embedding_approved`, `file.embedded`, `embedding.requested`, `embedding.started`, `backend.file_fetched`, `embedding.chunked`, `embedding.deleted … removed=`, `embedding.added`, `embedding.verified`, `retrieve.done`, `curation.requested`, `curation.accepted`. P6 tests assert `file.uploaded`, `embedding.added` and `curation.accepted` plus P6's own events | P1A / P4 / P5 | §4 |
| A10 | Frontend: `src/api/http.ts` exports `request<T>(path, init)` and `requestRaw`, with `API_BASE = '/api'`, `X-User-Id` from the mock login, and JSON `Content-Type` for string bodies. `src/api/files.ts` exports `DocumentOut`, `listFiles`, `uploadFile`, `replaceFile` and the rest. **No vitest** (P1A decision): frontend tasks are checked with `npm run build` plus exact manual steps | P1A (P1A-11 … 13) | P6-14, P6-15 |
| A11 | P1A curation accept route: `accept(doc_id, body, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings))` → `service.decide(...)` returns `rec = {doc_id, owner_id, filename, version, status, …}` | P1A (P1A-07, P1A-08) | P6-17 |

### Outputs of this phase

| Output | Used by |
|---|---|
| `AI/ai_service/rag/prompt.py`, `AI/ai_service/rag/chain.py` (`answer_question`) | `/ai/rag/query`; later milestones (LangGraph `generate` node) |
| `POST /ai/rag/query` (`AI/ai_service/api/routes_rag.py`) | backend `ai_client` |
| `AIClient.rag_query` and `POST /api/ask` (`backend/app/ai_proxy/routes_ask.py`) | frontend |
| `AIClient.embed_document(owner_type=, source_user_id=)` and the core embedding on curator accept (`backend/app/curation/core_embed.py`) | every user's retrieval from `core_kb` |
| `integration_tests/` harness, UC-1 / UC-2 / isolation tests, live tests, demo script | milestone acceptance |
| Frontend: `src/api/ask.ts`, ChatContext wired to it, Approve button in MaterialsTab | users |
| Test data under `Knowledge/…/usecase/` and `Knowledge/Core-KB/tests-docs/` (already created) | P6 tests, demo |

### Data flow and API calls

![Phase 6 — UC-1 and UC-2 end-to-end sequence](../../../assets/phase-6-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **6.0 Test data** | P6-01 | done during planning; commit first |
| **6.1 AI RAG** | P6-03 prompt + context → P6-04 chain → P6-05 `/ai/rag/query` (P6-02 is withdrawn: P1B ships the echo fake) | sequential |
| **6.2 Backend proxy** | P6-06 `ai_client.rag_query` → P6-07 `/api/ask` | sequential |
| **6.5 Core-KB embedding** | P6-16 `AIClient.embed_document` for core → P6-17 embed on curator accept | sequential (same client, then the route) |
| **6.3 Integration** | P6-08 harness → (P6-09 UC-1 ∥ P6-10 UC-2 ∥ P6-11 core + isolation) → P6-12 live ∥ P6-13 demo | after 6.1, 6.2 and 6.5 |
| **6.4 Frontend** | P6-14 ask wiring ∥ P6-15 Approve button | needs only the §3.3 contract |

**Parallel:** 6.1, 6.2, 6.5 and 6.4 can all start together once P5 (for 6.1), P1B and P4-17 (for 6.2, 6.5) and P1A (for 6.4, 6.5) are done. 6.3 waits for 6.1, 6.2 and 6.5. P6-06 and P6-16 both edit `backend/app/ai_client.py`, so run them one after the other (different methods, two separate commits).

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P6-01 | Use-case and core-glossary test data | M1-R18, M1-R19 | AI-16 (M1 simplification), CORE-02 |
| ~~TASK-M1-P6-02~~ | Withdrawn: P1B ships `make_echo_chat_model()` | — | — |
| TASK-M1-P6-03 | RAG prompt and context formatter | M1-R18 | AI-06 (basic), AI-08 (basic), CORE-04 |
| TASK-M1-P6-04 | RAG answer chain | M1-R18, M1-R19 | AI-06, AI-08, CORE-02 |
| TASK-M1-P6-05 | `POST /ai/rag/query` | M1-R18 | AI-06, AI-08 |
| TASK-M1-P6-06 | Backend `AIClient.rag_query` | M1-R18 | BE-05 (isolation at API layer) |
| TASK-M1-P6-07 | Backend `POST /api/ask` proxy | M1-R18 | BE-05, BE-14 (simplified), CORE-08 |
| TASK-M1-P6-08 | In-process integration harness | M1-R18, M1-R19 | CORE-02 |
| TASK-M1-P6-09 | UC-1 offline integration test | **M1-R18** | CORE-02, AI-08 |
| TASK-M1-P6-10 | UC-2 offline integration test | **M1-R19** | AI-16 (M1), CORE-02 |
| TASK-M1-P6-11 | Core-KB visibility and user isolation test | M1-R18 | Knowledge Isolation Principle, AI-23, CORE-08 |
| TASK-M1-P6-12 | Live UC-1/UC-2 tests (real LLM) | M1-R18, M1-R19 | AI-19, CORE-02 |
| TASK-M1-P6-13 | Use-case demo script | M1-R18, M1-R19 | BE-17 |
| TASK-M1-P6-14 | Frontend prompt panel → `POST /api/ask` | M1-R18 | FE-02.1, FE-03, AI-08 (citation badges) |
| TASK-M1-P6-15 | Frontend "Approve for embedding" button | M1-R18, M1-R19 | FE-06 (Materials), FE-03 |
| TASK-M1-P6-16 | `AIClient.embed_document` for core documents | M1-R03 → M1-R18 | AI-16.1 (simplified), CORE-02 |
| TASK-M1-P6-17 | Embed curator-accepted documents into `core_kb` | M1-R03 → M1-R18 | AI-16.1, AI-23 (knowledge integrity), CORE-02 |

### Test data (created during planning)

| Path (repo root) | Content |
|---|---|
| `Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v1.md` | Fictional *Falcon X2 Drone Maintenance Policy*, first edition |
| `Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v2.md` | Second edition: every concrete fact changes |
| `Knowledge/User-Workspace/test-docs/usecase/questions.json` | 5 questions with `v1_expected` / `v2_expected` (exact substrings, offline) and `live_*` keywords (real LLM); 1 core question; isolation list |
| `Knowledge/User-Workspace/test-docs/test-assets/usecase/falcon-service-loop.svg` | Diagram embedded in both editions; it has no version-specific facts |
| `Knowledge/Core-KB/tests-docs/brightwater-core-glossary.md` | Fictional core glossary (Quiet Hold, Blue Tag, Dock Sweep) |
| `Knowledge/Core-KB/tests-docs/test-assets/brightwater-glossary-map.svg` | Diagram embedded in the glossary |

| Q | Question | v1 fact | v2 fact |
|---|---|---|---|
| Q1 | How often must a Falcon X2 drone receive a routine inspection? | every 30 days | every 45 days |
| Q2 | Which team owns the Falcon X2 maintenance policy? | Team Kestrel | Team Osprey |
| Q3 | What torque must be applied to the Falcon X2 rotor bolts? | 42 Nm | 57 Nm |
| Q4 | After how many charge cycles must the battery pack be replaced? | 250 charge cycles | 380 charge cycles |
| Q5 | What is the support contact for Falcon X2 maintenance questions? | kestrel-desk@brightwater.example, extension 4410 | osprey-help@brightwater.example, extension 7720 |
| C1 | What is a Quiet Hold? (core) | 11-minute cool-down | (same for every user) |

Overlap was checked during planning: no v1 fact or keyword appears in v2 or in the glossary, and no v2 fact appears in v1 or in the glossary. The checker printed `bad 0`.

---

## 2. Design summary

```
POST /api/ask {question, strategy, k?}            backend  (user_id = X-User-Id, never from body)
  └─ AIClient.rag_query(user_id, question, strategy, k)
       └─ POST /ai/rag/query {user_id, question, strategy, k}      AI service
            └─ answer_question(..., client=, embedding_function=)    # deps: P4 deps.get_chroma_client + P5 get_embedding_function
                 1. chunks = retrieve(user_id, question, strategy, k, client=, embedding_function=)   # user_<id> + core_kb
                 2. context, sources = format_context(chunks)            # [D1]… / [K1]…
                 3. answer = (RAG_PROMPT | llm | StrOutputParser()).invoke({"context", "question"})
                 4. return {"answer", "sources"}
```

- **Isolation:** the backend takes `user_id` from the authenticated header only, and the AI service retrieves only `user_<user_id>` plus `core_kb` (P5). P6-11 checks both layers: bob never sees alice's chunks.
- **No context → no LLM call:** if retrieval returns nothing, the answer is `NOT_FOUND` = `"I don't know based on the provided documents."`.
- **`sources[]` contract:** §3.4 lists `{doc_id, version, source, chunk_index}`. P6 **adds** `label` (`"D1"`, `"K1"`) so the frontend can map badges (AI-08 / FE-02.1). The change is additive and backward-compatible.
- **`k` on `/api/ask`:** an optional extra field, default 4, range 1–20. Also additive. `strategy` defaults to `"dense"`. Phase 0 lists both extensions (coordinator decision).
- **Core KB:** `POST /api/curation/{doc_id}/accept` → `AIClient.embed_document(owner_type="core", owner_id="", …, source_user_id=<uploader>)` → `POST /ai/documents/embed` → `core_kb`. Every user's `retrieve()` then finds those chunks with the label `[Kn]`.

---

## 3. Tasks

All commands are PowerShell, run from `AI-Harness/`, using the shared `.venv` (P0-03).

### TASK-M1-P6-01 — Use-case and core-glossary test data

- **Objective:** commit the fictional v1/v2 documents, the questions file, the core glossary and their SVGs.
- **Files (already created):** the six paths in §1 "Test data".
- **Tests:** overlap check (run from repo root):

```bash
python -c "import json,pathlib as p;q=json.loads(p.Path('Knowledge/User-Workspace/test-docs/usecase/questions.json').read_text());v1,v2,c=(p.Path(q[k]).read_text() for k in ('v1_file','v2_file','core_file'));bad=[f for x in q['questions'] for f in x['v1_expected'] if f in v2 or f in c]+[f for x in q['questions'] for f in x['v2_expected'] if f in v1 or f in c];print('bad',len(bad))"
```

  Expected: `bad 0`. Both SVGs parse with `xml.etree.ElementTree`.
- **Dependencies:** none · **Parallel:** yes
- **Commit:** `test(integration): add use-case docs and core glossary [TASK-M1-P6-01]`

### TASK-M1-P6-02 — Withdrawn (echo fake is provided by P1B)

P1B ships `make_echo_chat_model()` in `AI/ai_service/llm/fakes.py` (A8): a `RunnableLambda` that replies `"ECHO:\n"` plus the content of every message it receives. P6 tests use it directly. No code and no commit. The ID stays reserved so that the later task IDs do not shift.

### TASK-M1-P6-03 — RAG prompt and context formatter

- **Objective:** one prompt template (rules first, reminder last) and a pure function that turns P5 `RetrievedChunk`s into tagged context plus a `sources` list.
- **Files:** create `AI/ai_service/rag/__init__.py`, `AI/ai_service/rag/prompt.py`; test `AI/tests/test-scripts/test_rag_prompt.py`.

```python
# AI/ai_service/rag/prompt.py
from langchain_core.prompts import ChatPromptTemplate

from ai_service.retrieval import RetrievedChunk

NOT_FOUND = "I don't know based on the provided documents."

SYSTEM = (
    "You answer questions for the AI Harness using ONLY the context in the user's message.\n"
    "Rules:\n"
    "1. Use only facts that appear in the context. Do not use outside knowledge.\n"
    "2. After each fact, cite the tag of the context block it came from, e.g. [D1] or [K1].\n"
    f"3. If the context does not contain the answer, reply exactly: {NOT_FOUND}\n"
    "Format: a short answer (1-3 sentences), then a line 'Sources:' listing the tags you used."
)

HUMAN = (
    "Context:\n{context}\n\n"
    "Question: {question}\n\n"
    f"Reminder: answer only from the context above and cite tags like [D1]. If the answer is not there, reply: {NOT_FOUND}"
)

RAG_PROMPT = ChatPromptTemplate.from_messages([("system", SYSTEM), ("human", HUMAN)])


def format_context(chunks: list[RetrievedChunk]) -> tuple[str, list[dict]]:
    """Tag each chunk [D<n>] (user document) or [K<n>] (core knowledge); return context text and sources."""
    blocks: list[str] = []
    sources: list[dict] = []
    counters = {"D": 0, "K": 0}
    for c in chunks:
        m = c.metadata
        prefix = "K" if m.get("owner_type") == "core" else "D"
        counters[prefix] += 1
        label = f"{prefix}{counters[prefix]}"
        blocks.append(
            f"[{label}] source={m.get('source', '')} version={m.get('version', 0)} section={m.get('section', '')}\n"
            f"{c.content}"
        )
        sources.append({
            "label": label,
            "doc_id": m.get("doc_id", ""),
            "version": int(m.get("version", 0)),
            "source": m.get("source", ""),
            "chunk_index": int(m.get("chunk_index", 0)),
        })
    return "\n\n".join(blocks), sources
```

- **Tests:**

```python
# AI/tests/test-scripts/test_rag_prompt.py
from ai_service.rag.prompt import NOT_FOUND, RAG_PROMPT, format_context
from ai_service.retrieval import RetrievedChunk

def _chunk(text, owner_type="user", doc_id="d1", version=1, idx=0):
    return RetrievedChunk(text, {"owner_type": owner_type, "owner_id": "alice" if owner_type == "user" else "",
                                 "doc_id": doc_id, "version": version, "source": "falcon-maintenance-policy.md",
                                 "chunk_index": idx, "chunk_id": f"{doc_id}:v{version}:{idx}",
                                 "section": "## Routine inspection interval"}, 0.8)

def test_labels_user_chunks_D_and_core_chunks_K():
    ctx, sources = format_context([_chunk("every 30 days"), _chunk("Quiet Hold", "core", "g1"), _chunk("Team Kestrel", idx=1)])
    assert [s["label"] for s in sources] == ["D1", "K1", "D2"]
    assert ctx.startswith("[D1] source=falcon-maintenance-policy.md version=1")
    assert "[K1]" in ctx and "every 30 days" in ctx

def test_sources_follow_contract_shape():
    _, sources = format_context([_chunk("x", version=2, idx=3)])
    assert sources == [{"label": "D1", "doc_id": "d1", "version": 2, "source": "falcon-maintenance-policy.md", "chunk_index": 3}]

def test_empty_chunks_give_empty_context():
    assert format_context([]) == ("", [])

def test_rules_first_and_reminder_last():
    msgs = RAG_PROMPT.format_messages(context="[D1] x", question="Q?")
    assert msgs[0].type == "system" and "ONLY" in msgs[0].content
    assert msgs[-1].type == "human" and msgs[-1].content.endswith(NOT_FOUND)
    assert "Question: Q?" in msgs[-1].content
```

  Run: `cd AI; ..\.venv\Scripts\python -m pytest tests/test-scripts/test_rag_prompt.py -v` → `4 passed`.
- **Dependencies:** P5-02 (`RetrievedChunk`) · **Parallel:** yes
- **Commit:** `feat(rag): add tagged context formatter and RAG prompt [TASK-M1-P6-03]`

### TASK-M1-P6-04 — RAG answer chain

- **Objective:** `answer_question()` retrieves (P5), formats, runs `RAG_PROMPT | llm | StrOutputParser()` and logs each step. The Chroma client and the embedding function are passed straight through to P5's `retrieve`.
- **Files:** create `AI/ai_service/rag/chain.py`; test `AI/tests/test-scripts/test_rag_chain.py`.

```python
# AI/ai_service/rag/chain.py
import logging

from langchain_core.output_parsers import StrOutputParser

from ai_service.rag.prompt import NOT_FOUND, RAG_PROMPT, format_context
from ai_service.retrieval import retrieve

log = logging.getLogger("ai.rag")


def build_rag_chain(llm):
    """Steps 2-4 of RAG: prompt | llm | StrOutputParser()."""
    return RAG_PROMPT | llm | StrOutputParser()


def _preview(text: str, n: int = 80) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= n else flat[: n - 3] + "..."


def answer_question(user_id: str, question: str, strategy: str = "dense", k: int = 4, *,
                    llm, client=None, embedding_function=None) -> dict:
    log.info("event=rag.query user=%s strategy=%s k=%d question_chars=%d", user_id, strategy, k, len(question))
    chunks = retrieve(user_id, question, strategy, k, client=client, embedding_function=embedding_function)
    if not chunks:
        log.info("event=rag.answer user=%s sources=0 reason=no_context", user_id)
        return {"answer": NOT_FOUND, "sources": []}

    context, sources = format_context(chunks)
    labels = ",".join(f"{s['label']}={c.metadata.get('chunk_id', '')}" for s, c in zip(sources, chunks))
    log.info("event=rag.context user=%s labels=%s chars=%d", user_id, labels, len(context))

    answer = build_rag_chain(llm).invoke({"context": context, "question": question})
    log.info('event=rag.answer user=%s sources=%d answer_chars=%d preview="%s"',
             user_id, len(sources), len(answer), _preview(answer))
    return {"answer": answer, "sources": sources}
```

  The question text is not logged; only its length is (same rule as P5's `retrieve.done`). The answer preview is capped at 80 characters, because the demo and the UC logs need it. Moving it to DEBUG is an AI-23.5 later-milestone item.

- **Tests** (no Chroma: `retrieve` is monkeypatched):

```python
# AI/tests/test-scripts/test_rag_chain.py
import logging
from langchain_core.language_models.fake_chat_models import FakeListChatModel
import ai_service.rag.chain as chain
from ai_service.llm.fakes import make_echo_chat_model
from ai_service.rag.prompt import NOT_FOUND
from ai_service.retrieval import RetrievedChunk

V1 = RetrievedChunk("Every Falcon X2 drone must receive a routine inspection every 30 days.",
                    {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "version": 1,
                     "source": "falcon-maintenance-policy.md", "chunk_index": 2, "chunk_id": "d1:v1:2"}, 0.81)

def _patch(monkeypatch, chunks, calls=None):
    def fake_retrieve(user_id, query, strategy="dense", k=4, *, where=None, client=None, embedding_function=None):
        if calls is not None:
            calls.append((user_id, query, strategy, k, client, embedding_function))
        return chunks
    monkeypatch.setattr(chain, "retrieve", fake_retrieve)

def test_echo_answer_contains_retrieved_v1_fact(monkeypatch):
    _patch(monkeypatch, [V1])
    out = chain.answer_question("alice", "How often is inspection?", llm=make_echo_chat_model())
    assert out["answer"].startswith("ECHO:") and "every 30 days" in out["answer"]
    assert out["sources"][0]["label"] == "D1" and out["sources"][0]["version"] == 1

def test_retrieve_scoped_to_caller_and_gets_deps(monkeypatch):
    calls = []
    _patch(monkeypatch, [V1], calls)
    chain.answer_question("alice", "Q?", strategy="sparse", k=3, llm=make_echo_chat_model(),
                          client="CLIENT", embedding_function="EF")
    assert calls == [("alice", "Q?", "sparse", 3, "CLIENT", "EF")]

def test_no_context_returns_not_found_without_calling_llm(monkeypatch):
    _patch(monkeypatch, [])
    out = chain.answer_question("bob", "Q?", llm=FakeListChatModel(responses=[]))  # would fail if called
    assert out == {"answer": NOT_FOUND, "sources": []}

def test_scripted_llm_text_is_returned(monkeypatch):
    _patch(monkeypatch, [V1])
    out = chain.answer_question("alice", "Q?", llm=FakeListChatModel(responses=["Every 30 days [D1]."]))
    assert out["answer"] == "Every 30 days [D1]."

def test_logs_query_context_answer_in_order(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="ai.rag")
    _patch(monkeypatch, [V1])
    chain.answer_question("alice", "Q?", llm=make_echo_chat_model())
    msgs = [r.getMessage() for r in caplog.records if r.name == "ai.rag"]
    assert [m.split()[0] for m in msgs] == ["event=rag.query", "event=rag.context", "event=rag.answer"]
    assert "labels=D1=d1:v1:2" in msgs[1]
```

  Run: `cd AI; ..\.venv\Scripts\python -m pytest tests/test-scripts/test_rag_chain.py -v` → `5 passed`.
- **Dependencies:** P6-03, P5-05 (`retrieve`), P1B (`make_echo_chat_model`) · **Parallel:** no
- **Commit:** `feat(rag): add LCEL answer chain with sources and logs [TASK-M1-P6-04]`

### TASK-M1-P6-05 — `POST /ai/rag/query`

- **Objective:** expose `answer_question` over HTTP (§3.4). The route reuses P5's Chroma dependencies, so the retrieve route and the RAG route always read the same store.
- **Files:** create `AI/ai_service/api/routes_rag.py`; modify `AI/ai_service/api/app.py` (`app.include_router(rag_router)`; other phases also add routers there, so merge carefully); test `AI/tests/test-scripts/test_routes_rag.py`.

```python
# AI/ai_service/api/routes_rag.py
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_service.api.deps import get_chroma_client
from ai_service.api.routes_retrieve import get_embedding_function
from ai_service.llm.client import get_chat_model
from ai_service.rag.chain import answer_question
from ai_service.retrieval.scope import USER_ID_PATTERN

log = logging.getLogger("ai.rag")
router = APIRouter(prefix="/ai", tags=["rag"])


class RagQueryIn(BaseModel):
    user_id: str = Field(pattern=USER_ID_PATTERN)
    question: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(4, ge=1, le=20)


class SourceOut(BaseModel):
    label: str
    doc_id: str
    version: int
    source: str
    chunk_index: int


class RagQueryOut(BaseModel):
    answer: str
    sources: list[SourceOut]


def chat_model_dep():
    # Wrapper: FastAPI would treat get_chat_model's override/settings args as query parameters.
    return get_chat_model()


@router.post("/rag/query", response_model=RagQueryOut)
def rag_query(body: RagQueryIn, llm=Depends(chat_model_dep), client=Depends(get_chroma_client),
              ef=Depends(get_embedding_function)):
    try:
        return answer_question(body.user_id, body.question, body.strategy, body.k,
                               llm=llm, client=client, embedding_function=ef)
    except ValueError as exc:                     # P5 input validation
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # provider/network failures become 502, not an opaque 500
        log.error("event=rag.failed user=%s error=%s", body.user_id, type(exc).__name__)
        raise HTTPException(status_code=502, detail="LLM call failed") from exc
```

- **Tests:**

```python
# AI/tests/test-scripts/test_routes_rag.py
import pytest
from fastapi.testclient import TestClient
import ai_service.api.routes_rag as routes
import ai_service.rag.chain as chain
from ai_service.api.deps import get_chroma_client
from ai_service.api.routes_retrieve import get_embedding_function
from ai_service.llm.fakes import make_echo_chat_model
from ai_service.retrieval import RetrievedChunk

HIT = RetrievedChunk("Inspect every 30 days.", {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "version": 1,
                                                "source": "policy.md", "chunk_index": 0, "chunk_id": "d1:v1:0"}, 0.9)

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    from ai_service.api.app import create_app
    monkeypatch.setattr(chain, "retrieve", lambda *a, **kw: [HIT])
    app = create_app()
    app.dependency_overrides[routes.chat_model_dep] = make_echo_chat_model
    app.dependency_overrides[get_chroma_client] = lambda: None
    app.dependency_overrides[get_embedding_function] = lambda: None
    return TestClient(app)

def test_returns_answer_and_sources(client):
    r = client.post("/ai/rag/query", json={"user_id": "alice", "question": "How often?", "strategy": "dense", "k": 4})
    assert r.status_code == 200
    assert "every 30 days" in r.json()["answer"]
    assert r.json()["sources"] == [{"label": "D1", "doc_id": "d1", "version": 1, "source": "policy.md", "chunk_index": 0}]

@pytest.mark.parametrize("body", [
    {"user_id": "alice", "question": "Q", "strategy": "hybrid"},
    {"user_id": "../bob", "question": "Q"},
    {"user_id": "alice", "question": ""},
])
def test_rejects_invalid_input(client, body):
    assert client.post("/ai/rag/query", json=body).status_code == 422

def test_llm_failure_maps_to_502(client, monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("provider down")
    monkeypatch.setattr(routes, "answer_question", boom)
    r = client.post("/ai/rag/query", json={"user_id": "alice", "question": "Q"})
    assert r.status_code == 502 and r.json() == {"detail": "LLM call failed"}
```

  Run: `cd AI; ..\.venv\Scripts\python -m pytest tests/test-scripts/test_routes_rag.py -v` → `5 passed`.
  Manual check (AI service running): `curl -X POST http://localhost:8002/ai/rag/query -H "Content-Type: application/json" -d '{\"user_id\":\"alice\",\"question\":\"How often?\"}'`.
- **Dependencies:** P6-04, P5-06 (`get_embedding_function`; the client dependency is P4's) · **Parallel:** no
- **Commit:** `feat(ai-api): add rag query endpoint [TASK-M1-P6-05]`

### TASK-M1-P6-06 — Backend `AIClient.rag_query`

- **Objective:** the backend's single outbound client (D3) can call `/ai/rag/query`. The method goes through P1B's `_post`, so an injected `http` (a fake or a TestClient) is used.
- **Files:** modify `backend/app/ai_client.py`; test `backend/tests/test_ai_client_rag.py`.

```python
# backend/app/ai_client.py  (method added to P1B's AIClient(base_url, http=requests, timeout=60.0))
    def rag_query(self, user_id: str, question: str, strategy: str = "dense", k: int = 4) -> dict:
        payload = {"user_id": user_id, "question": question, "strategy": strategy, "k": k}
        log.info("event=ai.rag_query.sent user=%s strategy=%s k=%d", user_id, strategy, k)
        return self._post("/ai/rag/query", user_id, payload)   # non-200 / network error -> AIServiceError(status, detail)
```

- **Tests** (P1B's `tests/fake_ai_http.py` helper, as P4-17 uses it):

```python
# backend/tests/test_ai_client_rag.py
import pytest
import requests
from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse

ANSWER = {"answer": "a", "sources": []}

def test_posts_contract_payload_as_caller():
    http = FakeHttp([FakeResponse(200, ANSWER)])
    out = AIClient("http://ai.test", http=http).rag_query("alice", "Q?", "sparse", 3)
    call = http.calls[0]
    assert out == ANSWER
    assert call["method"] == "POST" and call["url"] == "http://ai.test/ai/rag/query"
    assert call["json"] == {"user_id": "alice", "question": "Q?", "strategy": "sparse", "k": 3}
    assert call["headers"] == {"X-User-Id": "alice"}

def test_non_200_keeps_status():
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=FakeHttp([FakeResponse(502, {"detail": "LLM call failed"})])).rag_query("alice", "Q?")
    assert e.value.status_code == 502 and e.value.detail == "LLM call failed"

def test_network_error_is_503():
    class Down:
        def request(self, *a, **kw):
            raise requests.ConnectionError()
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=Down()).rag_query("alice", "Q?")
    assert e.value.status_code == 503
```

  Run: `cd backend; ..\.venv\Scripts\python -m pytest tests/test_ai_client_rag.py -v` → `3 passed`.
- **Dependencies:** P1B (`AIClient._post`, `AIServiceError`, `tests/fake_ai_http.py`) · **Parallel:** yes (with 6.1, 6.4); runs **before** P6-16 (same file)
- **Commit:** `feat(backend): add rag_query to AI client [TASK-M1-P6-06]`

### TASK-M1-P6-07 — Backend `POST /api/ask` proxy

- **Objective:** any authenticated user can ask. The backend always sends **the caller's** `user_id`, taken from `X-User-Id` through `current_user`.
- **Files:** create `backend/app/ai_proxy/routes_ask.py` (P1B/P4 already create `ai_proxy/__init__.py`); modify `backend/app/main.py` (`app.include_router(ask_router)`); test `backend/tests/test_routes_ask.py`.

```python
# backend/app/ai_proxy/routes_ask.py
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user

log = logging.getLogger("backend.ai_client")
router = APIRouter(prefix="/api")


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(4, ge=1, le=20)


@router.post("/ask")
def ask(body: AskIn, user=Depends(current_user), ai: AIClient = Depends(get_ai_client)):
    user_id = user["user_id"]
    log.info("event=ask.received user=%s strategy=%s k=%d question_chars=%d", user_id, body.strategy, body.k, len(body.question))
    try:
        result = ai.rag_query(user_id, body.question, body.strategy, body.k)
    except AIServiceError as exc:
        log.warning("event=ask.failed user=%s status=%d detail=%s", user_id, exc.status_code, exc.detail)
        raise HTTPException(status_code=502, detail="AI service unavailable") from exc
    log.info("event=ask.answered user=%s sources=%d", user_id, len(result.get("sources", [])))
    return result
```

- **Tests:**

```python
# backend/tests/test_routes_ask.py
import logging
import pytest
from fastapi.testclient import TestClient
from app.ai_client import AIServiceError, get_ai_client

class FakeAI:
    def __init__(self, fail=False): self.fail, self.calls = fail, []
    def rag_query(self, user_id, question, strategy="dense", k=4):
        self.calls.append((user_id, question, strategy, k))
        if self.fail: raise AIServiceError(503, "AI service unreachable")
        return {"answer": "every 30 days [D1]", "sources": [{"label": "D1", "doc_id": "d1", "version": 1, "source": "p.md", "chunk_index": 0}]}

@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    def _make(fake):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: fake
        c = TestClient(app)
        for uid in ("alice", "bob"):
            c.post("/api/users", json={"user_id": uid, "display_name": uid, "role": "editor"}, headers={"X-User-Id": "admin"})
        return c
    return _make

def test_forwards_header_user_not_body_user(make_client):
    fake = FakeAI(); c = make_client(fake)
    r = c.post("/api/ask", json={"question": "Q?", "user_id": "bob"}, headers={"X-User-Id": "alice"})
    assert r.status_code == 200 and r.json()["answer"] == "every 30 days [D1]"
    assert fake.calls == [("alice", "Q?", "dense", 4)]          # strategy defaults to dense

def test_unknown_user_is_401(make_client):
    assert make_client(FakeAI()).post("/api/ask", json={"question": "Q?"}).status_code == 401

def test_empty_question_is_422(make_client):
    assert make_client(FakeAI()).post("/api/ask", json={"question": ""}, headers={"X-User-Id": "alice"}).status_code == 422

def test_ai_down_is_502(make_client):
    r = make_client(FakeAI(fail=True)).post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "alice"})
    assert r.status_code == 502 and r.json() == {"detail": "AI service unavailable"}

def test_logs_received_and_answered(make_client, caplog):
    c = make_client(FakeAI())
    caplog.set_level(logging.INFO, logger="backend.ai_client")
    c.post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "alice"})
    assert "event=ask.received user=alice strategy=dense k=4 question_chars=2" in caplog.text
    assert "event=ask.answered user=alice sources=1" in caplog.text
```

  Run: `cd backend; ..\.venv\Scripts\python -m pytest tests/test_routes_ask.py tests/test_isolation.py -v` → `6 passed`. The P0 isolation guard still passes: `routes_ask.py` imports no AI package.
- **Dependencies:** P6-06, P1A (`current_user`, users routes) · **Parallel:** no
- **Commit:** `feat(backend): add /api/ask proxy to AI rag query [TASK-M1-P6-07]`

### TASK-M1-P6-08 — In-process integration harness

- **Objective:** one fixture that runs the backend and AI apps in the same process. They call each other through TestClients, with tmp storage and fakes (offline) or real models (live). The wiring is the same as P4-19: every client gets the other service's `TestClient` as `http=`.
- **Files:** create or modify `integration_tests/pytest.ini`; create `integration_tests/harness.py`, `integration_tests/conftest.py`, `integration_tests/test_harness_smoke.py`.

```ini
# integration_tests/pytest.ini   (P0 §3.1 + "." so tests can import harness)
[pytest]
pythonpath = . ../backend ../AI
testpaths = .
markers =
    live: calls the real LLM provider (needs LLM_BASE_URL, LLM_API_KEY, EMBEDDING_API_KEY); run with -m live
addopts = -m "not live"
```

```python
# integration_tests/harness.py
import json
from dataclasses import dataclass
from pathlib import Path

from fastapi.testclient import TestClient

HARNESS_ROOT = Path(__file__).resolve().parents[1]          # AI-Harness/
REPO_ROOT = HARNESS_ROOT.parent
USECASE = json.loads((REPO_ROOT / "Knowledge/User-Workspace/test-docs/usecase/questions.json").read_text(encoding="utf-8"))
QUESTIONS = USECASE["questions"]
V1_PATH = REPO_ROOT / USECASE["v1_file"]          # Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v1.md
V2_PATH = REPO_ROOT / USECASE["v2_file"]          # …/falcon-maintenance-policy-v2.md
CORE_GLOSSARY_PATH = REPO_ROOT / USECASE["core_file"]   # Knowledge/Core-KB/tests-docs/brightwater-core-glossary.md
UPLOAD_NAME = USECASE["upload_name"]              # both versions are uploaded under this one filename
BACKEND_URL, AI_URL = "http://backend.test", "http://ai.test"


def step(name: str, **kv) -> None:
    print(f"[step] {name} " + " ".join(f"{k}={v}" for k, v in kv.items()))


def events(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("event=")]


def assert_in_order(messages: list[str], prefixes: list[str]) -> None:
    it = iter(messages)
    for p in prefixes:
        assert any(m.startswith(p) for m in it), f"missing or out of order: {p}"


@dataclass
class Harness:
    backend: TestClient
    ai: TestClient
    chroma: object                 # the one chromadb client shared by embed, retrieve and rag
    ef: object                     # FakeEmbeddingFunction offline, real factory live
    knowledge_root: Path

    @staticmethod
    def _h(user: str) -> dict:
        return {"X-User-Id": user}

    def create_user(self, user_id: str, role: str = "editor") -> dict:
        r = self.backend.post("/api/users", json={"user_id": user_id, "display_name": user_id.title(), "role": role}, headers=self._h("admin"))
        assert r.status_code == 201, r.text
        return r.json()

    def upload(self, user: str, src: Path, name: str = UPLOAD_NAME) -> dict:
        r = self.backend.post("/api/files", files={"file": (name, src.read_bytes(), "text/markdown")}, headers=self._h(user))
        assert r.status_code == 201, r.text
        step("upload", user=user, src=src.name, doc_id=r.json()["doc_id"], version=r.json()["version"])
        return r.json()

    def replace(self, user: str, doc_id: str, src: Path) -> dict:
        r = self.backend.put(f"/api/files/{doc_id}", files={"file": (UPLOAD_NAME, src.read_bytes(), "text/markdown")}, headers=self._h(user))
        assert r.status_code == 200, r.text
        step("replace", user=user, src=src.name, doc_id=doc_id, version=r.json()["version"])
        return r.json()

    def approve(self, user: str, doc_id: str) -> dict:
        r = self.backend.post(f"/api/files/{doc_id}/approve-embedding", headers=self._h(user))
        assert r.status_code == 200, r.text
        step("approve-embedding", **r.json())
        return r.json()

    def request_review(self, user: str, doc_id: str) -> dict:
        r = self.backend.post(f"/api/files/{doc_id}/curation", headers=self._h(user))
        assert r.status_code == 201, r.text
        return r.json()

    def accept(self, curator: str, doc_id: str, reason: str = "core glossary") -> dict:
        r = self.backend.post(f"/api/curation/{doc_id}/accept", json={"reason": reason}, headers=self._h(curator))
        assert r.status_code == 200, r.text
        step("curation-accept", doc_id=doc_id, status=r.json()["status"], core_path=r.json()["core_path"])
        return r.json()

    def ask(self, user: str, question: str, strategy: str = "dense", k: int = 4) -> dict:
        r = self.backend.post("/api/ask", json={"question": question, "strategy": strategy, "k": k}, headers=self._h(user))
        assert r.status_code == 200, r.text
        step("ask", user=user, strategy=strategy, sources=[s["label"] + "=" + s["doc_id"] + ":v" + str(s["version"]) for s in r.json()["sources"]])
        return r.json()

    def items(self, collection: str, doc_id: str) -> dict:
        r = self.ai.get(f"/ai/collections/{collection}/items", params={"doc_id": doc_id})
        assert r.status_code == 200, r.text
        return r.json()


def build_harness(tmp_path: Path, monkeypatch, live: bool) -> Harness:
    knowledge = tmp_path / "Knowledge"
    env = {"KNOWLEDGE_ROOT": knowledge, "SQLITE_PATH": tmp_path / "harness.db", "CHROMA_PATH": tmp_path / "chroma",
           "SEED_ADMIN_ID": "admin", "BACKEND_URL": BACKEND_URL, "AI_SERVICE_URL": AI_URL, "LOG_LEVEL": "INFO"}
    for key, value in env.items():
        monkeypatch.setenv(key, str(value))

    # Import after env is set: both packages build an app at import time (P0-06).
    from app.ai_client import AIClient, get_ai_client
    from app.main import create_app as create_backend
    from ai_service.api import deps as ai_deps                                   # P4: get_chroma_client, get_backend_client, get_embedding_service
    from ai_service.api.app import create_app as create_ai
    from ai_service.api.routes_rag import chat_model_dep
    from ai_service.api.routes_retrieve import get_embedding_function   # P5
    from ai_service.backend_client import BackendClient
    from ai_service.llm.client import get_chat_model, get_chroma_embedding_function
    from ai_service.llm.fakes import FakeEmbeddingFunction, make_echo_chat_model
    from ai_service.vectorstore.client import connect
    from ai_service.vectorstore.service import EmbeddingService

    backend_app, ai_app = create_backend(), create_ai()
    backend_tc, ai_tc = TestClient(backend_app), TestClient(ai_app)

    chroma = connect(tmp_path / "chroma")
    ef = get_chroma_embedding_function() if live else FakeEmbeddingFunction()
    llm = get_chat_model() if live else make_echo_chat_model()
    backend_client = BackendClient(BACKEND_URL, http=backend_tc)
    svc = EmbeddingService(chroma, ef, backend_client)

    # P4-19 pattern: each client gets the other service's TestClient as http=.
    backend_app.dependency_overrides[get_ai_client] = lambda: AIClient(AI_URL, http=ai_tc)
    ai_app.dependency_overrides[ai_deps.get_chroma_client] = lambda: chroma     # one function for the P4, P5 and P6 routes
    ai_app.dependency_overrides[ai_deps.get_backend_client] = lambda: backend_client
    ai_app.dependency_overrides[ai_deps.get_embedding_service] = lambda: svc
    # P5 retrieve route and the P6 rag route read the same Chroma client (overridden above) and embedding function.
    ai_app.dependency_overrides[get_embedding_function] = lambda: ef
    ai_app.dependency_overrides[chat_model_dep] = lambda: llm

    h = Harness(backend_tc, ai_tc, chroma, ef, knowledge)
    h.create_user("alice")
    h.create_user("bob")
    h.create_user("carol", role="knowledge_curator")
    return h
```

  > P5-06 reuses P4's `ai_service.api.deps.get_chroma_client`, so one override line covers the P4, P5 and P6 routes. The embedding service gets the fake embedding function explicitly; P4's default `get_embedding_service` would build the real one.

```python
# integration_tests/conftest.py
import pytest
from harness import Harness, build_harness

@pytest.fixture
def harness(tmp_path, monkeypatch) -> Harness:
    return build_harness(tmp_path, monkeypatch, live=False)

@pytest.fixture
def live_harness(tmp_path, monkeypatch) -> Harness:
    from ai_service.config import get_settings          # loads AI-Harness/.env
    s = get_settings()
    missing = [name for name, value in (("LLM_BASE_URL", s.llm_base_url), ("LLM_API_KEY", s.llm_api_key),
                                        ("EMBEDDING_API_KEY", s.embedding_api_key)) if not value]
    if missing:
        pytest.skip(f"live tests need {', '.join(missing)} (see TASK-M1-P0-07)")
    return build_harness(tmp_path, monkeypatch, live=True)
```

  > Keys are model-scoped with **no fallback** (P0 §3.2): chat uses `LLM_API_KEY` (`gpt-4o-mini`), embeddings use `EMBEDDING_API_KEY` (`text-embedding-3-small`), and both use `LLM_BASE_URL`. The skip therefore reads the settings directly. No key values appear in code, logs or this plan.
  >
  > **Logging note:** Phase 0's `setup_logging` no longer forces a reset of the handlers, so `caplog` sees every event from both services in one ordered stream. Tests call `caplog.set_level(logging.INFO)`.

- **Tests:**

```python
# integration_tests/test_harness_smoke.py
def test_both_services_up_and_cross_wired(harness):
    assert harness.backend.get("/api/health").json()["service"] == "backend"
    assert harness.ai.get("/ai/health").json()["service"] == "ai"
    for user in ("alice", "bob", "carol"):
        assert (harness.knowledge_root / "User-Workspace" / user).is_dir()

def test_unknown_user_cannot_ask(harness):
    assert harness.backend.post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "mallory"}).status_code == 401
```

  Run: `cd integration_tests; ..\.venv\Scripts\python -m pytest test_harness_smoke.py -v` → `2 passed`.
- **Dependencies:** P6-05, P6-07, P4-16, P4-18, P5-06 · **Parallel:** no
- **Commit:** `test(integration): add in-process backend and AI harness [TASK-M1-P6-08]`

### TASK-M1-P6-09 — UC-1 offline integration test (M1-R18)

- **Objective:** prove upload → approve → ask returns the v1 facts, using both retrieval strategies.
- **Files:** create `integration_tests/test_uc1_upload_approve_ask.py`.

```python
# integration_tests/test_uc1_upload_approve_ask.py
import logging
import pytest
from harness import QUESTIONS, UPLOAD_NAME, V1_PATH, assert_in_order, events, step

@pytest.mark.parametrize("strategy", ["dense", "sparse"])
def test_uc1_answer_contains_v1_facts(harness, caplog, strategy):
    caplog.set_level(logging.INFO)

    doc = harness.upload("alice", V1_PATH)
    assert doc["version"] == 1 and doc["status"] == "uploaded"
    saved = harness.knowledge_root / "User-Workspace/alice/uploads" / UPLOAD_NAME
    assert saved.read_bytes() == V1_PATH.read_bytes()

    emb = harness.approve("alice", doc["doc_id"])
    assert emb["doc_id"] == doc["doc_id"] and emb["version"] == 1 and emb["status"] == "embedded"
    assert emb["chunk_count"] >= 1

    for q in QUESTIONS:
        res = harness.ask("alice", q["question"], strategy=strategy)
        step("answer", id=q["id"], preview=res["answer"][:80].replace("\n", " "))
        for fact in q["v1_expected"]:
            assert fact in res["answer"], (q["id"], fact)
        for fact in q["v2_expected"]:
            assert fact not in res["answer"], (q["id"], fact)
        assert any(s["doc_id"] == doc["doc_id"] and s["version"] == 1 and s["label"].startswith("D") for s in res["sources"])

    assert_in_order(events(caplog), [
        "event=file.uploaded", "event=embedding.added",
        "event=ask.received", "event=rag.query", "event=rag.context", "event=rag.answer", "event=ask.answered",
    ])
```

  Run: `cd integration_tests; ..\.venv\Scripts\python -m pytest test_uc1_upload_approve_ask.py -v -s` → `2 passed`. With `-s`, the `[step]` lines and the log sequence in §4.1 are printed.
- **Dependencies:** P6-08 · **Parallel:** yes (with P6-10, P6-11)
- **Commit:** `test(integration): add UC-1 upload approve ask test [TASK-M1-P6-09]`

### TASK-M1-P6-10 — UC-2 offline integration test (M1-R19)

- **Objective:** prove that after replace → approve, the same question returns only v2 facts, the index holds only v2 chunks for that `doc_id`, and v1 is archived on disk.
- **Files:** create `integration_tests/test_uc2_replace_approve_ask.py`.

```python
# integration_tests/test_uc2_replace_approve_ask.py
import logging
import pytest
from harness import QUESTIONS, UPLOAD_NAME, V1_PATH, V2_PATH, assert_in_order, events, step

@pytest.mark.parametrize("strategy", ["dense", "sparse"])
def test_uc2_answer_switches_to_v2(harness, caplog, strategy):
    caplog.set_level(logging.INFO)
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    before = {q["id"]: harness.ask("alice", q["question"], strategy)["answer"] for q in QUESTIONS}

    rep = harness.replace("alice", doc_id, V2_PATH)
    assert rep["doc_id"] == doc_id and rep["version"] == 2 and rep["status"] == "uploaded"
    ws = harness.knowledge_root / "User-Workspace/alice"
    assert (ws / "archive/v1" / UPLOAD_NAME).read_bytes() == V1_PATH.read_bytes()
    assert (ws / "uploads" / UPLOAD_NAME).read_bytes() == V2_PATH.read_bytes()

    # Approval gate: the index still holds v1 until the user approves v2 (D8).
    assert "every 30 days" in harness.ask("alice", QUESTIONS[0]["question"], strategy)["answer"]

    emb = harness.approve("alice", doc_id)
    assert emb["version"] == 2 and emb["status"] == "embedded"

    items = harness.items("user_alice", doc_id)
    assert len(items["ids"]) == emb["chunk_count"]
    assert all(i.startswith(f"{doc_id}:v2:") for i in items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {2}
    assert not any(f in d for d in items["documents"] for q in QUESTIONS for f in q["v1_expected"])

    for q in QUESTIONS:
        after = harness.ask("alice", q["question"], strategy)
        step("compare", id=q["id"], before=before[q["id"]][:50].replace("\n", " "), after=after["answer"][:50].replace("\n", " "))
        for fact in q["v2_expected"]:
            assert fact in after["answer"], (q["id"], fact)
        for fact in q["v1_expected"]:
            assert fact not in after["answer"], (q["id"], fact)
        assert after["answer"] != before[q["id"]]
        assert all(s["version"] == 2 for s in after["sources"] if s["doc_id"] == doc_id)

    meta = harness.backend.get(f"/api/files/{doc_id}", headers={"X-User-Id": "alice"}).json()
    assert meta["version"] == 2 and meta["status"] == "embedded"

    log = events(caplog)
    assert_in_order(log, ["event=file.uploaded", "event=embedding.added", "event=rag.answer",
                          "event=embedding.added", "event=rag.answer", "event=ask.answered"])
    assert any(m.startswith("event=embedding.added") and "version=2" in m for m in log)
    assert any(m.startswith("event=rag.context") and f"{doc_id}:v2:" in m for m in log)
    assert not any(m.startswith("event=rag.context") and f"{doc_id}:v1:" in m for m in log[-3 * len(QUESTIONS):])
```

  Run: `cd integration_tests; ..\.venv\Scripts\python -m pytest test_uc2_replace_approve_ask.py -v -s` → `2 passed` (log in §4.2).
- **Dependencies:** P6-08 · **Parallel:** yes
- **Commit:** `test(integration): add UC-2 replace approve ask test [TASK-M1-P6-10]`

### TASK-M1-P6-11 — Core-KB visibility and user isolation test

- **Objective:** a document accepted by the curator is embedded into `core_kb` and answers questions for **another** user, while one user never receives another user's private chunks (Knowledge Isolation Principle).
- **Files:** create `integration_tests/test_knowledge_isolation.py`.

```python
# integration_tests/test_knowledge_isolation.py
from harness import CORE_GLOSSARY_PATH, QUESTIONS, USECASE, V1_PATH

CORE_Q = USECASE["core_questions"][0]
MUST_NOT_SEE = USECASE["isolation"]["other_user_must_not_see"]

def _accept_glossary(h) -> str:
    doc_id = h.upload("alice", CORE_GLOSSARY_PATH, name=CORE_GLOSSARY_PATH.name)["doc_id"]
    h.request_review("alice", doc_id)
    assert h.accept("carol", doc_id)["status"] == "accepted"
    return doc_id

def test_accepted_document_is_embedded_in_core_kb(harness):
    doc_id = _accept_glossary(harness)
    items = harness.items("core_kb", doc_id)
    assert items["ids"] and all(i.startswith(f"{doc_id}:v1:") for i in items["ids"])
    assert {m["owner_type"] for m in items["metadatas"]} == {"core"}
    assert any(CORE_Q["expected"][0] in d for d in items["documents"])

def test_second_user_retrieves_accepted_document_from_core(harness):
    doc_id = _accept_glossary(harness)
    for user in ("bob", "alice"):                       # bob never uploaded it
        res = harness.ask(user, CORE_Q["question"])
        assert CORE_Q["expected"][0] in res["answer"], user
        assert any(s["label"].startswith("K") and s["doc_id"] == doc_id for s in res["sources"]), user

def test_bob_never_retrieves_alice_private_document(harness):
    _accept_glossary(harness)                            # core content exists, so bob's answers are not empty
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    for q in QUESTIONS:
        res = harness.ask("bob", q["question"])
        assert all(s["doc_id"] != doc_id for s in res["sources"]), q["id"]
        assert not any(f in res["answer"] for f in MUST_NOT_SEE), q["id"]

def test_body_user_id_is_ignored(harness):
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    r = harness.backend.post("/api/ask", json={"question": QUESTIONS[0]["question"], "user_id": "alice"}, headers={"X-User-Id": "bob"})
    assert r.status_code == 200 and "every 30 days" not in r.json()["answer"]

def test_no_context_says_i_dont_know(harness):
    assert harness.ask("bob", QUESTIONS[0]["question"])["answer"] == "I don't know based on the provided documents."
```

  Run: `cd integration_tests; ..\.venv\Scripts\python -m pytest test_knowledge_isolation.py -v` → `5 passed`.
- **Dependencies:** P6-08, P6-17 · **Parallel:** yes (with P6-09, P6-10)
- **Commit:** `test(integration): add core-kb and isolation tests [TASK-M1-P6-11]`

### TASK-M1-P6-12 — Live UC-1/UC-2 tests (real LLM)

- **Objective:** the same flow with real embeddings and the real chat model. The answer names the v1 facts, and after replacement it names the v2 facts.
- **Files:** create `integration_tests/test_use_cases_live.py`.

```python
# integration_tests/test_use_cases_live.py
import pytest
from harness import QUESTIONS, V1_PATH, V2_PATH

pytestmark = pytest.mark.live

def _has_any(text: str, words: list[str]) -> bool:
    return any(w.lower() in text.lower() for w in words)

def test_live_uc1_then_uc2(live_harness):
    h = live_harness
    doc_id = h.upload("alice", V1_PATH)["doc_id"]
    h.approve("alice", doc_id)
    for q in QUESTIONS:
        a = h.ask("alice", q["question"])["answer"]
        print(f"[live UC-1] {q['id']}: {a}")
        assert _has_any(a, q["live_v1_include"]), (q["id"], a)

    h.replace("alice", doc_id, V2_PATH)
    h.approve("alice", doc_id)
    for q in QUESTIONS:
        a = h.ask("alice", q["question"])["answer"]
        print(f"[live UC-2] {q['id']}: {a}")
        assert _has_any(a, q["live_v2_include"]), (q["id"], a)
        assert not _has_any(a, q["live_v2_exclude"]), (q["id"], a)

def test_live_out_of_context_question_says_dont_know(live_harness):
    h = live_harness
    doc_id = h.upload("alice", V1_PATH)["doc_id"]
    h.approve("alice", doc_id)
    a = h.ask("alice", "What colour is the Falcon X2 carrying case?")["answer"]
    assert "don't know" in a.lower(), a
```

  Run (needs `LLM_BASE_URL`, `LLM_API_KEY` and `EMBEDDING_API_KEY` in `AI-Harness/.env`; the P0-07 blocker is cleared on this machine): `cd integration_tests; ..\.venv\Scripts\python -m pytest -m live -v -s`.
  Expected (example):

```
[live UC-1] Q1: Falcon X2 drones must be inspected every 30 days [D1]. Sources: [D1]
…
[live UC-2] Q1: A routine inspection is required every 45 days [D1]. Sources: [D1]
[live UC-2] Q2: The policy is owned by Team Osprey [D2]. Sources: [D2]
2 passed
```

  If any of the three variables is empty: `2 skipped (live tests need LLM_BASE_URL, … )`. The default run (`-m "not live"`) deselects both tests.
- **Dependencies:** P6-08, P0-07 key · **Parallel:** yes (with P6-13)
- **Commit:** `test(integration): add live UC-1 and UC-2 tests [TASK-M1-P6-12]`

### TASK-M1-P6-13 — Use-case demo script

- **Objective:** a script that runs UC-1 then UC-2 against **running** services and prints each step, the answers and PASS/FAIL.
- **Files:** create `integration_tests/demo_use_cases.py`.

```python
"""UC-1 then UC-2 against running services (backend :8001, AI :8002).

Run from AI-Harness/ with both services started (P0-06):
    .\\.venv\\Scripts\\python integration_tests\\demo_use_cases.py --user uc_demo --strategy dense
"""
import argparse
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

HARNESS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = HARNESS_ROOT.parent
load_dotenv(HARNESS_ROOT / ".env")
USECASE = json.loads((REPO_ROOT / "Knowledge/User-Workspace/test-docs/usecase/questions.json").read_text(encoding="utf-8"))


def show(title: str, r: requests.Response) -> dict:
    print(f"\n== {title}: HTTP {r.status_code}")
    body = r.json() if r.content else {}
    print(json.dumps(body, indent=2)[:1500])
    if r.status_code >= 400:
        sys.exit(f"step failed: {title}")
    return body


def ask_all(s, backend, headers, strategy, version) -> bool:
    ok = True
    for q in USECASE["questions"]:
        body = show(f"ask {q['id']} ({version})", s.post(f"{backend}/api/ask", json={"question": q["question"], "strategy": strategy}, headers=headers))
        answer = body["answer"].lower()
        hit = any(w.lower() in answer for w in q[f"live_{version}_include"])
        miss = version == "v2" and any(w.lower() in answer for w in q["live_v2_exclude"])
        verdict = "PASS" if hit and not miss else "FAIL"
        ok &= verdict == "PASS"
        print(f"   {verdict}  question: {q['question']}")
    return ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--user", default="uc_demo")
    p.add_argument("--strategy", choices=["dense", "sparse"], default="dense")
    p.add_argument("--cleanup", action="store_true", help="delete the demo document and user at the end")
    args = p.parse_args()
    backend = os.getenv("BACKEND_URL", "http://localhost:8001")
    ai = os.getenv("AI_SERVICE_URL", "http://localhost:8002")
    admin = {"X-User-Id": os.getenv("SEED_ADMIN_ID", "admin")}
    user = {"X-User-Id": args.user}
    s = requests.Session()

    r = s.post(f"{backend}/api/users", json={"user_id": args.user, "display_name": "UC demo", "role": "editor"}, headers=admin)
    if r.status_code not in (201, 409):
        show("create user", r)
    print(f"== user {args.user} ready")

    v1, v2 = REPO_ROOT / USECASE["v1_file"], REPO_ROOT / USECASE["v2_file"]
    name = USECASE["upload_name"]
    doc = show("UC-1 upload v1", s.post(f"{backend}/api/files", files={"file": (name, v1.read_bytes(), "text/markdown")}, headers=user))
    doc_id = doc["doc_id"]
    show("UC-1 approve for embedding", s.post(f"{backend}/api/files/{doc_id}/approve-embedding", headers=user))
    ok = ask_all(s, backend, user, args.strategy, "v1")

    show("UC-2 replace with v2", s.put(f"{backend}/api/files/{doc_id}", files={"file": (name, v2.read_bytes(), "text/markdown")}, headers=user))
    show("UC-2 approve for embedding", s.post(f"{backend}/api/files/{doc_id}/approve-embedding", headers=user))
    items = s.get(f"{ai}/ai/collections/user_{args.user}/items", params={"doc_id": doc_id}).json()
    print(f"\n== vector store ids for {doc_id}: {items['ids']}")
    ok &= all(i.startswith(f"{doc_id}:v2:") for i in items["ids"])
    ok &= ask_all(s, backend, user, args.strategy, "v2")

    if args.cleanup:
        s.delete(f"{backend}/api/files/{doc_id}", headers=user)
        s.delete(f"{backend}/api/users/{args.user}", headers=admin)
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
```

- **Tests:** Compile check: `python -m py_compile integration_tests/demo_use_cases.py` (no output) and `python integration_tests/demo_use_cases.py --help` (prints usage). Manual run with both services up and a working key:

```bash
# Terminal 1 (from AI-Harness/backend)
python run_backend.py

# Terminal 2 (from AI-Harness/AI)
python run_ai.py

# Terminal 3 (from AI-Harness)
python integration_tests/demo_use_cases.py --user uc_demo --cleanup
```

  Expected tail:

```
== UC-1 approve for embedding: HTTP 200
{ "doc_id": "3f9a1c2b7d0e", "version": 1, "status": "embedded", "chunk_count": 7 }
== ask Q1 (v1): HTTP 200
{ "answer": "A routine inspection is required every 30 days [D1]. ...", "sources": [ { "label": "D1", ... "version": 1 } ] }
   PASS  question: How often must a Falcon X2 drone receive a routine inspection?
…
== vector store ids for 3f9a1c2b7d0e: ['3f9a1c2b7d0e:v2:0', …, '3f9a1c2b7d0e:v2:6']
== ask Q1 (v2): HTTP 200
{ "answer": "A routine inspection is required every 45 days [D1]. ...", … }
   PASS  question: How often must a Falcon X2 drone receive a routine inspection?
…
RESULT: PASS
```

- **Dependencies:** P6-07, P6-05 · **Parallel:** yes (with P6-12)
- **Commit:** `feat(integration): add UC-1 and UC-2 demo script [TASK-M1-P6-13]`

### TASK-M1-P6-14 — Frontend prompt panel → `POST /api/ask`

- **Objective:** the existing PromptPanel → `ChatContext.sendMessage` path calls the real backend instead of `mockApi.streamResponse`, and sources become citation badges. **Coordination:** this is the only Phase 6 change to `ChatContext.tsx`. It uses P1A's `src/api/http.ts` (`request`, A10).
- **Files:** create `frontend/lvl2/src/api/ask.ts`; modify `frontend/lvl2/src/context/ChatContext.tsx`.

```ts
// src/api/ask.ts
import { request } from './http';
import type { ChatMessage, Citation } from '@/types';

export type AskStrategy = 'dense' | 'sparse';
export interface AskSource { label: string; doc_id: string; version: number; source: string; chunk_index: number }
export interface AskResponse { answer: string; sources: AskSource[] }

// http.ts prefixes /api and sets Content-Type + X-User-Id for string bodies.
export const ask = (question: string, strategy: AskStrategy = 'dense') =>
  request<AskResponse>('/ask', { method: 'POST', body: JSON.stringify({ question, strategy }) });

export function toAssistantMessage(res: AskResponse, now: Date = new Date()): ChatMessage {
  const citations: Citation[] = res.sources.map((s) => {
    const chunkId = `${s.doc_id}:v${s.version}:${s.chunk_index}`;
    return {
      id: chunkId,
      label: s.label,
      type: s.label.startsWith('K') ? 'core' : 'user_document',
      documentId: s.doc_id,
      documentTitle: `${s.source} (v${s.version})`,
      excerpt: '',
      trustLevel: 0,
      chunkId,
    };
  });
  return { id: `msg_${now.getTime()}`, role: 'assistant', content: res.answer, timestamp: now.toISOString(), citations };
}
```

```tsx
// src/context/ChatContext.tsx — replace the mockApi.streamResponse block in sendMessage
import { ask, toAssistantMessage } from '@/api/ask';

const [isLoading, setIsLoading] = useState(false);

const sendMessage = useCallback(async (prompt: string, _detailLevel?: 'concise' | 'standard' | 'report') => {
  const userMsg: ChatMessage = { id: `msg_${Date.now()}`, role: 'user', content: prompt, timestamp: new Date().toISOString() };
  setMessages((prev) => [...prev, userMsg]);
  setIsLoading(true);
  try {
    setMessages((prev) => [...prev, toAssistantMessage(await ask(prompt))]);
  } catch (e) {
    setMessages((prev) => [...prev, {
      id: `msg_${Date.now()}`, role: 'assistant', timestamp: new Date().toISOString(),
      content: `The AI service is unavailable. Please try again. (${e instanceof Error ? e.message : String(e)})`,
    }]);
  } finally {
    setIsLoading(false);
  }
}, []);
// provider value: isStreaming: isLoading   (the detail level is ignored until AI-07)
```

- **Tests** (the P1A approach: no vitest):
  1. `Push-Location frontend\lvl2; npm run build; Pop-Location` → exits 0 (strict `tsc`, `noUnusedLocals`).
  2. Manual (backend, AI service and Vite running; mock login ids as in P1A, e.g. editor `user_003`):
     1. Log in as `editor@wiki.local` → Profile → Materials → upload `Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v1.md` → **Approve for embedding** (P6-15) → status `embedded`.
     2. In the prompt panel type `How often must a Falcon X2 drone receive a routine inspection?` and press Enter → the loading dots show, then the chat shows an answer containing `every 30 days` and a **D1** badge; its popover title is `falcon-maintenance-policy-v1.md (v1)`.
     3. Backend log: `event=ask.received user=user_003 strategy=dense k=4 …` then `event=ask.answered user=user_003 sources=…`.
     4. Stop the AI service and ask again → an assistant bubble starting `The AI service is unavailable. Please try again. (502: AI service unavailable)`.
- **Dependencies:** P1A-11 (`http.ts`), P6-07 · **Parallel:** yes
- **Commit:** `feat(frontend): wire prompt panel to /api/ask [TASK-M1-P6-14]`

### TASK-M1-P6-15 — Frontend "Approve for embedding" button

- **Objective:** in Profile → Materials, each document whose status is not `embedded` gets an **Approve for embedding** button that calls `POST /api/files/{doc_id}/approve-embedding`. No other plan adds this button (coordinator decision).
- **Files:** modify `frontend/lvl2/src/api/files.ts` (add `approveEmbedding`), `frontend/lvl2/src/components/profile/MaterialsTab.tsx`.

```ts
// src/api/files.ts  (append)
export interface ApproveEmbeddingOut { doc_id: string; version: number; status: 'embedded'; chunk_count: number }

export const approveEmbedding = (docId: string) =>
  request<ApproveEmbeddingOut>(`/files/${docId}/approve-embedding`, { method: 'POST' });
```

```tsx
// MaterialsTab.tsx — uses P1A's run(action), which reports errors and reloads listFiles()
import { approveEmbedding, deleteFile, getFileText, listFiles, replaceFile, uploadFile, type DocumentOut } from '@/api/files';
// inside MaterialsTab():
  const [approving, setApproving] = useState<string | null>(null);
  const handleApprove = (docId: string) => {
    setApproving(docId);
    void run(() => approveEmbedding(docId)).finally(() => setApproving(null));
  };
// in the actions cell, after Replace:
  {doc.status !== 'embedded' && (
    <button className={styles.btnPrimary} disabled={approving === doc.doc_id} onClick={() => handleApprove(doc.doc_id)}>
      {approving === doc.doc_id ? 'Embedding…' : 'Approve for embedding'}
    </button>
  )}
```

- **Tests** (no vitest):
  1. `Push-Location frontend\lvl2; npm run build; Pop-Location` → exits 0.
  2. Manual (backend, AI service and Vite running; log in as `editor@wiki.local`):
     1. Upload `falcon-maintenance-policy-v1.md` → the row shows `v1`, status `uploaded`, and the **Approve for embedding** button.
     2. Click it → the label changes to `Embedding…` → the row reloads with status `embedded`, and the button is gone. Backend log: `event=file.embedding_approved user=user_003 …` then `event=file.embedded user=user_003 … version=1 chunks=…`.
     3. **Replace** (P1A-13) with `falcon-maintenance-policy-v2.md` → `v2`, status `uploaded`, and the button is back.
     4. Click **Approve for embedding** again → `embedded`. AI log `event=embedding.deleted collection=user_user_003 … removed=…` then `event=embedding.added … version=2`.
     5. Ask Q1 in the prompt panel → the answer now contains `every 45 days`, not `every 30 days` (UC-2 in the UI).
     6. Stop the AI service and click Approve on an `uploaded` row → the error line shows `502: embedding failed`; after a page reload the row status is `failed` (P4-18 records it).
- **Dependencies:** P1A-12/13 (MaterialsTab, `run`, Replace), P4-18 endpoint · **Parallel:** yes (with P6-14)
- **Commit:** `feat(frontend): add approve-embedding button [TASK-M1-P6-15]`

### TASK-M1-P6-16 — `AIClient.embed_document` for core documents

- **Objective:** extend P4-17's `AIClient.embed_document` so the backend can embed into `core_kb` and fetch the file as the uploader. P4-18's positional call `embed_document(owner_id, doc_id, version, filename)` and P4-17's tests stay unchanged.
- **Files:** modify `backend/app/ai_client.py`; test `backend/tests/test_ai_client_embed_core.py`.

```python
# backend/app/ai_client.py  (replaces P4-17's method body; signature gains two keyword-only args)
    def embed_document(self, owner_id: str, doc_id: str, version: int, filename: str, *,
                       owner_type: str = "user", source_user_id: str | None = None) -> dict:
        payload = {"owner_type": owner_type, "owner_id": owner_id, "doc_id": doc_id,
                   "version": version, "filename": filename}
        if source_user_id:
            payload["source_user_id"] = source_user_id        # P4-16 EmbedRequest extension (E2)
        acting = source_user_id or owner_id
        log.info("event=embedding.requested user=%s doc_id=%s version=%d owner_type=%s", acting, doc_id, version, owner_type)
        try:
            return self._post("/ai/documents/embed", acting, payload)
        except AIServiceError as exc:
            log.warning("event=embedding.failed user=%s doc_id=%s status=%d detail=%s",
                        acting, doc_id, exc.status_code, exc.detail)
            raise
```

  The user-document payload is unchanged, and the log line starts with the same text P4-17 asserts (`event=embedding.requested user=alice doc_id=D1 version=2`).
- **Tests:**

```python
# backend/tests/test_ai_client_embed_core.py
from app.ai_client import AIClient
from tests.fake_ai_http import FakeHttp, FakeResponse

def test_core_embed_payload_and_acting_user(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, {"collection": "core_kb", "doc_id": "G1", "version": 1, "chunk_count": 3})])
    out = AIClient("http://ai.test", http=http).embed_document(
        "", "G1", 1, "brightwater-core-glossary.md", owner_type="core", source_user_id="alice")
    call = http.calls[0]
    assert call["json"] == {"owner_type": "core", "owner_id": "", "doc_id": "G1", "version": 1,
                            "filename": "brightwater-core-glossary.md", "source_user_id": "alice"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert out["collection"] == "core_kb"
    assert "event=embedding.requested user=alice doc_id=G1 version=1 owner_type=core" in caplog.text

def test_user_embed_payload_unchanged():
    http = FakeHttp([FakeResponse(200, {"collection": "user_alice", "doc_id": "D1", "version": 2, "chunk_count": 4})])
    AIClient("http://ai.test", http=http).embed_document("alice", "D1", 2, "p.md")
    assert http.calls[0]["json"] == {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 2, "filename": "p.md"}
```

  Run: `cd backend; ..\.venv\Scripts\python -m pytest tests/test_ai_client_embed_core.py tests/test_ai_client_embed.py -v` → `4 passed` (P4-17's two tests still pass).
- **Dependencies:** P4-17, P6-06 (same file, run after it) · **Parallel:** yes (with 6.1, 6.4)
- **Commit:** `feat(backend): add core owner to ai_client embed [TASK-M1-P6-16]`

### TASK-M1-P6-17 — Embed curator-accepted documents into `core_kb`

- **Objective:** when a knowledge curator accepts a document (P1A-08), the backend embeds it into `core_kb`. The file is fetched as the uploader, so every user can retrieve it afterwards.
- **Files:** create `backend/app/curation/core_embed.py`; modify `backend/app/curation/routes.py` (the `accept` route only); test `backend/tests/test_curation_core_embed.py`.

```python
# backend/app/curation/core_embed.py
import logging
import sqlite3

from app.ai_client import AIClient, AIServiceError

log = logging.getLogger("backend.curation")


def embed_accepted(db: sqlite3.Connection, ai: AIClient, rec: dict) -> dict | None:
    """Embed an accepted document into core_kb. Never raises: the curation decision is already stored."""
    row = db.execute("SELECT version FROM documents WHERE doc_id = ?", (rec["doc_id"],)).fetchone()
    if row is None or row["version"] != rec["version"]:
        # The AI service reads the CURRENT upload; if the owner replaced it after requesting review,
        # that content is not what the curator approved (P1A E3 snapshot), so it must not enter core_kb.
        log.warning("event=curation.core_embed_skipped doc_id=%s reviewed_version=%d current_version=%s reason=version_changed",
                    rec["doc_id"], rec["version"], row["version"] if row else "-")
        return None
    try:
        out = ai.embed_document("", rec["doc_id"], rec["version"], rec["filename"],
                                owner_type="core", source_user_id=rec["owner_id"])
    except AIServiceError as exc:
        log.warning("event=curation.core_embed_failed doc_id=%s status=%d detail=%s", rec["doc_id"], exc.status_code, exc.detail)
        return None
    log.info("event=curation.core_embedded doc_id=%s version=%d collection=%s chunks=%d",
             rec["doc_id"], rec["version"], out["collection"], out["chunk_count"])
    return out
```

```python
# backend/app/curation/routes.py  (accept route; the other routes are unchanged)
from app.ai_client import AIClient, get_ai_client
from app.curation.core_embed import embed_accepted

@router.post("/api/curation/{doc_id}/accept", response_model=CurationOut)
def accept(doc_id: str, body: ReviewIn, curator=Depends(curator_only), db=Depends(get_db),
           s=Depends(get_app_settings), ai: AIClient = Depends(get_ai_client)):
    rec = service.decide(db, s.knowledge_root, curator, doc_id, accept=True, reason=body.reason)
    embed_accepted(db, ai, rec)
    return rec
```

  The accept response (`CurationOut`) does not change. If the AI service is down, the accept still succeeds: the file is already in `Knowledge/Core-KB/`, and the failure is logged. P1A's existing curation tests keep passing. Without an override their real `AIClient` reaches no AI service, so they log `curation.core_embed_failed status=503`. P1A's fixture may override `get_ai_client` to keep that log quiet.
- **Tests:**

```python
# backend/tests/test_curation_core_embed.py
import pytest
from fastapi.testclient import TestClient
from app.ai_client import AIServiceError, get_ai_client

GLOSSARY = b"# Brightwater Core Glossary\n\n## Quiet Hold\n\nA Quiet Hold is the 11-minute cool-down after landing.\n"

class FakeAI:
    def __init__(self, fail=False): self.fail, self.calls = fail, []
    def embed_document(self, owner_id, doc_id, version, filename, *, owner_type="user", source_user_id=None):
        self.calls.append({"owner_id": owner_id, "doc_id": doc_id, "version": version, "filename": filename,
                           "owner_type": owner_type, "source_user_id": source_user_id})
        if self.fail: raise AIServiceError(503, "AI service unreachable")
        return {"collection": "core_kb", "doc_id": doc_id, "version": version, "chunk_count": 1}

@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    def _make(fake):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: fake
        c = TestClient(app)
        c.post("/api/users", json={"user_id": "alice", "display_name": "Alice", "role": "editor"}, headers={"X-User-Id": "admin"})
        c.post("/api/users", json={"user_id": "carol", "display_name": "Carol", "role": "knowledge_curator"}, headers={"X-User-Id": "admin"})
        doc = c.post("/api/files", files={"file": ("brightwater-core-glossary.md", GLOSSARY, "text/markdown")},
                     headers={"X-User-Id": "alice"}).json()
        assert c.post(f"/api/files/{doc['doc_id']}/curation", headers={"X-User-Id": "alice"}).status_code == 201
        return c, doc["doc_id"]
    return _make

def _accept(c, doc_id):
    return c.post(f"/api/curation/{doc_id}/accept", json={"reason": "glossary"}, headers={"X-User-Id": "carol"})

def test_accept_embeds_into_core_as_uploader(setup, caplog):
    caplog.set_level("INFO")
    fake = FakeAI(); c, doc_id = setup(fake)
    r = _accept(c, doc_id)
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert fake.calls == [{"owner_id": "", "doc_id": doc_id, "version": 1, "filename": "brightwater-core-glossary.md",
                           "owner_type": "core", "source_user_id": "alice"}]
    assert f"event=curation.core_embedded doc_id={doc_id} version=1 collection=core_kb chunks=1" in caplog.text

def test_reject_does_not_embed(setup):
    fake = FakeAI(); c, doc_id = setup(fake)
    c.post(f"/api/curation/{doc_id}/reject", json={"reason": "no"}, headers={"X-User-Id": "carol"})
    assert fake.calls == []

def test_ai_down_keeps_accept(setup, caplog):
    caplog.set_level("INFO")
    c, doc_id = setup(FakeAI(fail=True))
    r = _accept(c, doc_id)
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert f"event=curation.core_embed_failed doc_id={doc_id} status=503" in caplog.text

def test_replaced_after_review_request_is_not_embedded(setup, caplog):
    caplog.set_level("INFO")
    fake = FakeAI(); c, doc_id = setup(fake)
    c.put(f"/api/files/{doc_id}", files={"file": ("brightwater-core-glossary.md", GLOSSARY + b"\nunreviewed edit\n", "text/markdown")},
          headers={"X-User-Id": "alice"})
    assert _accept(c, doc_id).status_code == 200
    assert fake.calls == []
    assert f"event=curation.core_embed_skipped doc_id={doc_id} reviewed_version=1 current_version=2" in caplog.text
```

  Run: `cd backend; ..\.venv\Scripts\python -m pytest tests/test_curation_core_embed.py tests/test_curation_api.py tests/test_isolation.py -v` → all pass (4 new tests).
  Expected log (accept):

```
… | INFO  | backend.curation  | event=curation.accepted reviewer=carol doc_id=9c0d… owner=alice version=1 core_path=Knowledge/Core-KB/brightwater-core-glossary.md
… | INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=9c0d… version=1 owner_type=core
… | INFO  | ai.vectorstore    | event=embedding.started collection=core_kb doc_id=9c0d… version=1 filename=brightwater-core-glossary.md
… | INFO  | ai.backend_client | event=backend.file_fetched doc_id=9c0d… user=alice bytes=…
… | INFO  | ai.vectorstore    | event=embedding.added collection=core_kb doc_id=9c0d… version=1 chunks=4
… | INFO  | backend.curation  | event=curation.core_embedded doc_id=9c0d… version=1 collection=core_kb chunks=4
```

- **Dependencies:** P6-16, P1A-08 (accept route), P4-16 (`owner_type="core"`, `source_user_id`) · **Parallel:** no
- **Commit:** `feat(curation): embed accepted documents into core_kb [TASK-M1-P6-17]`

---

## 4. Full expected log sequence

Run `cd integration_tests; ..\.venv\Scripts\python -m pytest test_uc2_replace_approve_ask.py -k dense -s -o log_cli=true -o log_cli_level=INFO`. Timestamps are elided. Lines marked † come from other phases (P1A, P4, P5); their exact wording belongs to those phases (A9). Lines without † are asserted by the P6 tests. Event names match the final P1A, P4 (§5 / P4-19) and P5 plans.

### 4.1 UC-1 — upload → approve → ask (M1-R18)

```
| INFO  | backend.users     | event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice   †
| INFO  | backend.files     | event=file.uploaded user=alice doc_id=3f9a1c2b7d0e filename=falcon-maintenance-policy.md version=1 size=1093 path=Knowledge/User-Workspace/alice/uploads/falcon-maintenance-policy.md
[step] upload user=alice src=falcon-maintenance-policy-v1.md doc_id=3f9a1c2b7d0e version=1
| INFO  | backend.files     | event=file.embedding_approved user=alice doc_id=3f9a1c2b7d0e version=1                             †
| INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=3f9a1c2b7d0e version=1 owner_type=user                †
| INFO  | ai.vectorstore    | event=embedding.started collection=user_alice doc_id=3f9a1c2b7d0e version=1 filename=falcon-maintenance-policy.md   †
| INFO  | ai.backend_client | event=backend.file_fetched doc_id=3f9a1c2b7d0e user=alice bytes=1093                               †
| INFO  | ai.vectorstore    | event=embedding.chunked doc_id=3f9a1c2b7d0e strategy=recursive_section chunks=7                    †
| INFO  | ai.vectorstore    | event=embedding.deleted collection=user_alice doc_id=3f9a1c2b7d0e removed=0                       †
| INFO  | ai.vectorstore    | event=embedding.added collection=user_alice doc_id=3f9a1c2b7d0e version=1 chunks=7
| INFO  | ai.vectorstore    | event=embedding.verified collection=user_alice doc_id=3f9a1c2b7d0e count=7 versions=[1] ids=3f9a1c2b7d0e:v1:0,…,3f9a1c2b7d0e:v1:6   †
| INFO  | backend.files     | event=file.embedded user=alice doc_id=3f9a1c2b7d0e version=1 chunks=7                              †
[step] approve-embedding doc_id=3f9a1c2b7d0e version=1 status=embedded chunk_count=7
| INFO  | backend.ai_client | event=ask.received user=alice strategy=dense k=4 question_chars=62
| INFO  | backend.ai_client | event=ai.rag_query.sent user=alice strategy=dense k=4
| INFO  | ai.rag            | event=rag.query user=alice strategy=dense k=4 question_chars=62
| INFO  | ai.retrieval      | event=retrieve.done strategy=dense user=alice k=4 results=4 user_hits=4 core_hits=0 top=3f9a1c2b7d0e:v1:2 top_score=0.810   †
| INFO  | ai.rag            | event=rag.context user=alice labels=D1=3f9a1c2b7d0e:v1:2,D2=3f9a1c2b7d0e:v1:0,D3=3f9a1c2b7d0e:v1:3,D4=3f9a1c2b7d0e:v1:1 chars=812
| INFO  | ai.rag            | event=rag.answer user=alice sources=4 answer_chars=1415 preview="ECHO: You answer questions for the AI Harness using ONLY the context in the..."
| INFO  | backend.ai_client | event=ask.answered user=alice sources=4
[step] ask user=alice strategy=dense sources=['D1=3f9a1c2b7d0e:v1', 'D2=3f9a1c2b7d0e:v1', 'D3=3f9a1c2b7d0e:v1', 'D4=3f9a1c2b7d0e:v1']
[step] answer id=Q1 preview=ECHO: You answer questions for the AI Harness using ONLY the context in the
          (Q2–Q5 repeat ask.received … ask.answered)
```

The echo model (P1B) replies `"ECHO:\n"` plus every message it received. The `[D1]` block in its reply therefore contains `every 30 days`, which is what the test asserts. With the real LLM (P6-12) the preview reads `preview="A routine inspection is required every 30 days [D1]. Sources: [D1]"`.

### 4.2 UC-2 — replace → (ask before approval) → approve → ask (M1-R19)

```
| INFO  | backend.files     | event=file.replaced user=alice doc_id=3f9a1c2b7d0e filename=falcon-maintenance-policy.md version=2 archived=Knowledge/User-Workspace/alice/archive/v1/falcon-maintenance-policy.md source_name=falcon-maintenance-policy.md   †
[step] replace user=alice src=falcon-maintenance-policy-v2.md doc_id=3f9a1c2b7d0e version=2
| INFO  | ai.rag            | event=rag.context user=alice labels=D1=3f9a1c2b7d0e:v1:2,… chars=812          ← still v1: not approved yet (intended)
| INFO  | backend.files     | event=file.embedding_approved user=alice doc_id=3f9a1c2b7d0e version=2                             †
| INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=3f9a1c2b7d0e version=2 owner_type=user                †
| INFO  | ai.vectorstore    | event=embedding.started collection=user_alice doc_id=3f9a1c2b7d0e version=2 filename=falcon-maintenance-policy.md   †
| INFO  | ai.backend_client | event=backend.file_fetched doc_id=3f9a1c2b7d0e user=alice bytes=1124                               †
| INFO  | ai.vectorstore    | event=embedding.chunked doc_id=3f9a1c2b7d0e strategy=recursive_section chunks=7                    †
| INFO  | ai.vectorstore    | event=embedding.deleted collection=user_alice doc_id=3f9a1c2b7d0e removed=7                       †  ← D8: all v1 chunks removed
| INFO  | ai.vectorstore    | event=embedding.added collection=user_alice doc_id=3f9a1c2b7d0e version=2 chunks=7
| INFO  | ai.vectorstore    | event=embedding.verified collection=user_alice doc_id=3f9a1c2b7d0e count=7 versions=[2] ids=3f9a1c2b7d0e:v2:0,…   †
| INFO  | backend.files     | event=file.embedded user=alice doc_id=3f9a1c2b7d0e version=2 chunks=7                              †
[step] approve-embedding doc_id=3f9a1c2b7d0e version=2 status=embedded chunk_count=7
| INFO  | backend.ai_client | event=ask.received user=alice strategy=dense k=4 question_chars=62
| INFO  | ai.rag            | event=rag.query user=alice strategy=dense k=4 question_chars=62
| INFO  | ai.retrieval      | event=retrieve.done strategy=dense user=alice k=4 results=4 user_hits=4 core_hits=0 top=3f9a1c2b7d0e:v2:2 top_score=0.810   †
| INFO  | ai.rag            | event=rag.context user=alice labels=D1=3f9a1c2b7d0e:v2:2,D2=3f9a1c2b7d0e:v2:0,D3=3f9a1c2b7d0e:v2:3,D4=3f9a1c2b7d0e:v2:1 chars=817
| INFO  | ai.rag            | event=rag.answer user=alice sources=4 answer_chars=1420 preview="ECHO: You answer questions for the AI Harness using ONLY the context in the..."
| INFO  | backend.ai_client | event=ask.answered user=alice sources=4
[step] compare id=Q1 before=ECHO: You answer questions for the AI Harness usi after=ECHO: You answer questions for the AI Harness usi
          (Q2–Q5 repeat)
PASSED
```

Real LLM (P6-12): `preview="A routine inspection is required every 45 days [D1]. Sources: [D1]"`.

### 4.3 Core KB — curator accept → another user asks (P6-11, P6-17)

```
| INFO  | backend.curation  | event=curation.requested user=alice doc_id=9c0d1e2f3a4b filename=brightwater-core-glossary.md version=1 folder=Knowledge/User-Workspace/alice/curation/9c0d1e2f3a4b   †
| INFO  | backend.curation  | event=curation.accepted reviewer=carol doc_id=9c0d1e2f3a4b owner=alice version=1 core_path=Knowledge/Core-KB/brightwater-core-glossary.md
| INFO  | backend.ai_client | event=embedding.requested user=alice doc_id=9c0d1e2f3a4b version=1 owner_type=core
| INFO  | ai.vectorstore    | event=embedding.started collection=core_kb doc_id=9c0d1e2f3a4b version=1 filename=brightwater-core-glossary.md   †
| INFO  | ai.vectorstore    | event=embedding.added collection=core_kb doc_id=9c0d1e2f3a4b version=1 chunks=4
| INFO  | backend.curation  | event=curation.core_embedded doc_id=9c0d1e2f3a4b version=1 collection=core_kb chunks=4
| INFO  | backend.ai_client | event=ask.received user=bob strategy=dense k=4 question_chars=20
| INFO  | ai.retrieval      | event=retrieve.done strategy=dense user=bob k=4 results=4 user_hits=0 core_hits=4 top=9c0d1e2f3a4b:v1:1 top_score=…   †
| INFO  | ai.rag            | event=rag.context user=bob labels=K1=9c0d1e2f3a4b:v1:1,K2=…,K3=…,K4=… chars=…
| INFO  | backend.ai_client | event=ask.answered user=bob sources=4
```

---

## 5. Phase 6 done when

- [x] `cd AI; ..\.venv\Scripts\python -m pytest` passes, including `test_rag_prompt`, `test_rag_chain` and `test_routes_rag` (14 P6 tests).
- [x] `cd backend; ..\.venv\Scripts\python -m pytest` passes, including `test_ai_client_rag`, `test_routes_ask`, `test_ai_client_embed_core`, `test_curation_core_embed`, P4-17's `test_ai_client_embed`, P1A's `test_curation_api` and P0's `test_isolation`.
- [x] `cd integration_tests; ..\.venv\Scripts\python -m pytest -v` reports **12 passed, 2 deselected**. P6 contributes 11: smoke 2, UC-1 2 (dense/sparse), UC-2 2 (dense/sparse), core + isolation 5. P4-19's flow test adds 1. The 2 deselected are the live tests.
- [x] UC-2 test shows: the v1 file exists in `archive/v1/`, every `user_alice` id for the doc starts with `<doc_id>:v2:`, each answer has the v2 facts and no v1 facts, and before approval the answer was still v1.
- [x] Core: after carol accepts alice's glossary, `core_kb` holds its chunks (`owner_type=core`), and bob's answer to "What is a Quiet Hold?" contains `11-minute cool-down` with a `K` source. Bob never receives alice's private `doc_id`.
- [ ] With `LLM_BASE_URL`, `LLM_API_KEY` and `EMBEDDING_API_KEY` set: `pytest -m live` reports `2 passed`, and `demo_use_cases.py` prints `RESULT: PASS`.
- [ ] Frontend: `npm run build` exits 0. The manual steps of P6-14 and P6-15 pass, including the UC-2 walk-through in the browser (the answer changes from `every 30 days` to `every 45 days` after Replace → Approve).
- [x] Every commit matches `<type>(<scope>): … [TASK-M1-P6-nn]` and is ≤ 72 characters. P6-02 has no commit.

---

## 6. Decisions

Each decision states the choice, what it means in practice, and where it is checked.

| # | Topic | Decision | What it means | Checked by |
|---|---|---|---|---|
| 1 | Replace without Approve | The answer keeps using the **old version** until the owner approves the replacement | After a user replaces a file (v2), the vector store still holds v1 chunks. A question asked at that moment gets a v1 answer. Only **Approve for embedding** swaps the chunks to v2 (Phase 0 D8) | P6-10 |
| 2 | Where core knowledge is embedded | The backend embeds a document into `core_kb` **when a curator accepts it** | Accepting copies the file to `Knowledge/Core-KB/` and then calls the AI service with `owner_type=core`. Phase 4 had only user documents. P6-16 adds the parameter to `AIClient.embed_document`; P6-17 makes the accept route call it | P6-11: a second user finds the accepted document |
| 3 | `/api/ask` request and response | `k` is optional, `strategy` defaults to `dense`, and each source carries a `label` | `k` is how many chunks to retrieve (`retrieve()` defaults to 4). `label` is the tag used in the answer text: `D1` for a user document, `K1` for core knowledge. Phase 0 §3.4 already lists both fields | P6-07 (the `/api/ask` proxy), P6-09 (UC-1 test) |
| 4 | Approve button | Phase 6 adds the **Approve for embedding** button to the Materials tab (P6-15) | No earlier plan adds it, and without it a user can only approve through the API. The frontend has no unit-test setup, so P6-14 and P6-15 are verified by `npm run build` and manual steps | `npm run build`, manual walk-through |
| 5 | Chroma client dependency | There is **one** `get_chroma_client`: the Phase 4 function in `ai_service/api/deps.py` | The retrieve route (Phase 5) and the RAG route (Phase 6) reuse it, so a test overrides it once for all routes | integration harness |

---

## 7. Known limitations

Both limitations are accepted for Milestone 1.

### 7.1 A failed core embed is invisible and not retried

#### 7.1.1 What happens

When the AI service is down or the gateway fails at the moment a curator accepts a document:

1. The curator accepts the document. `decide()` copies the file to `Knowledge/Core-KB/`, writes `registry.json` and stores `status=accepted`.
2. The backend calls the AI service to embed the document into `core_kb` (P6-17). The call fails (for example `status=503`).
3. The backend only logs `event=curation.core_embed_failed doc_id=… status=503 detail=…`. The accept route still returns the normal response: `CurationOut` has no embedding field, so it shows `status: "accepted"` and a `core_path` and looks like full success.
4. The curator sees "accepted" and has no sign of the failure. Only someone reading the backend log can see it.
5. The document is in `Core-KB/` but has **no chunks in `core_kb`**. When any user asks a question about it, retrieval cannot find it and the answer cannot use it.
6. The curator cannot repair it from the UI. Accepting again returns 409 (P1A: the review is no longer `pending`), and there is no re-embed action.

#### 7.1.2 Workaround and later fix

Workaround: call the AI route `POST /ai/documents/embed` directly with `owner_type=core`, the `doc_id`, `version`, `filename` and `source_user_id` of the owner (the route exists since Phase 4).

Possible later fixes, smallest first: (a) add an `embedding` field (`embedded`, `failed`, `skipped`) and a short error text to the accept response so the UI can warn the curator; (b) store the embedding status on the review record so the curator list can show "accepted, not embedded"; (c) add a curator "re-embed" action, or embed from `Knowledge/Core-KB/registry.json` at startup. Today `decide()` in `backend/app/curation/service.py` makes no embed call, and `AIClient.embed_document` sends `owner_type: "user"` only; P6-16 and P6-17 add the call.

### 7.2 Old core versions stay searchable and are not tracked

#### 7.2.1 What happens

Core files and registry entries are tracked by filename, but `core_kb` chunks are tracked by `doc_id` (chunk id `<doc_id>:v<n>:<i>`). Phase 4 only deletes old chunks when the **same** `doc_id` gets a new version.

1. A curator accepts a document as `glossary_v1.md` (`doc_id` A). `core_kb` gets the chunks `A:v1:0..n`.
2. Later a curator accepts another upload (`doc_id` B) under the same base name. This is either `glossary_v2.md` (a new core version) or `glossary_v1.md` again (the same core filename).
3. The registry changes: for `glossary_v2.md` it marks v1 `current: false`; for the same filename it replaces the entry and the file on disk.
4. `core_kb` is not changed for A. The chunks of A stay next to the chunks of B. Retrieval has no "active version only" filter and does not read the `current` flag.
5. A user's question can therefore return chunks of both versions, so an answer may mix old and new content. In the same-filename case, the old chunks describe a file that no longer exists on disk.

#### 7.2.2 Requirement and future implementation

This belongs to requirement **AI-16 (Knowledge Versioning and Incremental Updates)** in the AI requirements: a canonical id per core document, side-by-side versions marked `is_active`, and version-aware retrieval. It is **future implementation**: no task in the current plans covers it.
