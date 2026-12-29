# Phase 6 — Full Use-Case Integration (Overall Report)

## Objective

Phase 6 connects the earlier phases into a working question-and-answer feature. A user asks a question, the AI service finds the relevant chunks, a language model answers from those chunks only, and the answer comes back with its sources.

It serves the two Milestone 1 use cases:

- **UC-1 (upload and ask):** a user uploads a document, approves it for embedding, asks a question, and gets an answer from that document.
- **UC-2 (replace and ask again):** the user replaces the document with a new version, approves it again, asks the same question, and gets an answer from the new version.

---

## What Phase 6 Adds

**AI service (the focus of this phase)**

- [rag/prompt.py](../../AI/ai_service/rag/prompt.py): `SYSTEM`, `HUMAN`, `RAG_PROMPT`, `NOT_FOUND` and `format_context()`
- [rag/chain.py](../../AI/ai_service/rag/chain.py): `build_rag_chain()` and `answer_question()`
- [api/routes_rag.py](../../AI/ai_service/api/routes_rag.py): `POST /ai/rag/query` and its `BaseModel` classes
- Details: [Phase6_1_RAG_report.md](Phase6_1_RAG_report.md)

**Backend**

- `POST /api/ask`, which forwards the question to the AI service with the caller's `user_id`
- `AIClient.rag_query()`, and core-knowledge support in `AIClient.embed_document()`
- Embedding into `core_kb` when a curator accepts a document

**Frontend**

- The prompt panel calls `POST /api/ask` and shows the sources as citation badges
- An **Approve for embedding** button in the Materials tab

---

## Architecture: AI View

![Phase 6 AI view](../assets/phase-6-report-system.svg)

The backend and frontend are drawn as single boxes on purpose. The diagram focuses on the AI code.

| Step | From | To | What happens |
|---|---|---|---|
| 1 | Frontend | `POST /api/ask` | Sends the question |
| 2 | Backend | `POST /ai/rag/query` | Sends `{user_id, question, strategy, k}`. `user_id` comes from the authenticated header, never from the browser's body |
| 3 | `rag_query()` | `answer_question()` | Passes the question, the chat model, the Chroma client and the embedding function |
| 4 | `answer_question()` | `retrieve()` | Gets the top-`k` chunks from `user_<id>` and `core_kb` |
| 5 | `answer_question()` | `prompt.py` | `format_context()` tags the chunks; `RAG_PROMPT` receives the context and the question |
| 6 | RAG chain | Chat model | `build_rag_chain(llm).invoke(...)` |
| 7 | AI service | Backend, then frontend | `{answer, sources}` |

---

## Key AI Ideas

- **RAG (retrieval-augmented generation):** find the relevant text first, then let the model answer from that text.
- **Retrieval happens before the chain, not inside it.**
  - `answer_question()` calls `retrieve()` itself and keeps the chunk metadata.
  - The chain only receives two strings, `context` and `question`.
  - This is what makes the `sources` list possible.
- **Guardrails against hallucination:**
  - The system message limits the model to the context and asks for citations.
  - A short reminder is repeated after the question.
  - The model is given one fixed sentence for "not found": `I don't know based on the provided documents.`
  - If retrieval returns nothing, the code returns that sentence **without calling the model**.
  - The chat model runs with temperature 0.
- **Citations:** each chunk is tagged `[D1]` (the user's document) or `[K1]` (core knowledge). The same tags appear in `sources`.

---

## The Two Use Cases

- **UC-1:** upload → **Approve for embedding** → ask. The chunks land in `user_<id>`, and `retrieve()` finds them.
- **UC-2:** replace → **Approve** → ask. Approval deletes the old chunks of that `doc_id` and adds the new ones.
  - Between replace and approve, answers still come from the **old** version. This is intended: nothing changes in the index without approval.
- **Core knowledge:** curator accepts a document → it is embedded into `core_kb` → every user can retrieve it, tagged `[K<n>]`.

---

## Known Limitations

- **No conversation memory.** Each question is answered on its own: earlier questions and answers are not sent to the model or to retrieval. A follow-up that refers to an earlier turn is therefore not guaranteed to be answered correctly. See [Limitations in the Phase 6.1 report](Phase6_1_RAG_report.md#limitations) for details.
- **A citation is not verified.** Nothing checks that a tag written by the model exists in `sources` or supports the sentence.
- **`sources` lists every retrieved chunk**, including chunks the answer did not use.
- **Guardrails are instructions, not enforcement.** The model is asked to follow the rules; the code does not check that it did.
- **No authentication on `/ai/rag/query`.** The AI service trusts the `user_id` in the body, so port 8002 must stay internal.
- **A failed core embedding is invisible to the curator.** The accept still succeeds, the failure is only logged, and there is no retry.
- **Old core versions stay searchable.** A second accepted upload with a new `doc_id` does not remove the chunks of the first one, so an answer can mix old and new core content.

---

## Outputs for Later Milestones

- `answer_question()` can become the "generate" step of a larger agent workflow.
- The `label` in each source can drive citation checking: compare the tags in the answer with the tags in `sources`.
- A formal answer schema (structured output) is deferred; Milestone 1 returns plain text with inline tags.
