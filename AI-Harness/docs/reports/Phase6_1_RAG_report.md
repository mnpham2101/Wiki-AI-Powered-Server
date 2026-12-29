# Phase 6.1 — RAG Answer Chain (Implementation Report)

## Introduction

This report covers the AI side of Phase 6: how a question becomes an answer with sources.

| Task | What it adds | File | Commit |
|---|---|---|---|
| TASK-M1-P6-03 | Prompt template and context formatter | [rag/prompt.py](../../AI/ai_service/rag/prompt.py) | `cfa0522` |
| TASK-M1-P6-04 | RAG answer chain | [rag/chain.py](../../AI/ai_service/rag/chain.py) | `c559be7` |
| TASK-M1-P6-05 | `POST /ai/rag/query` | [api/routes_rag.py](../../AI/ai_service/api/routes_rag.py) (registered in [app.py](../../AI/ai_service/api/app.py)) | `f1c2145` |

The diagram of the whole path is in the [overall report](Phase6_Overall_report.md#architecture-ai-view).

**The path in one line:**

```
rag_query()  →  answer_question()  →  retrieve()  →  format_context()  →  RAG_PROMPT | llm | StrOutputParser()
```

---

## 1. `retrieve()`: the Input of the Chain

`retrieve()` was built in Phase 5 ([retrieval/service.py](../../AI/ai_service/retrieval/service.py)). Phase 6.1 is its first caller outside the `/ai/retrieve` route.

```python
retrieve(user_id, query, strategy="dense", k=4, *, where=None, client=None, embedding_function=None)
```

### What it does

1. **Checks the input.** An unknown strategy, `k` outside 1 to 20, a blank query or an invalid `user_id` raise `ValueError`.
2. **Opens the scope.** Only two collections: `user_<user_id>` and `core_kb`. A missing collection is skipped, not created.
3. **Searches** with one of two strategies:
   - `dense`: search by meaning, using embeddings. Score = `1 - cosine distance`.
   - `sparse`: search by words, using BM25.
4. **Merges** user and core hits, sorts by score and keeps the best `k`.
5. **Returns** a `list[RetrievedChunk]` and logs `event=retrieve.done`.

### What it returns

| `RetrievedChunk` field | Content | Used in 6.1 for |
|---|---|---|
| `content` | The chunk text | The context block in the prompt |
| `metadata` | `source`, `version`, `section`, `doc_id`, `chunk_index`, `chunk_id`, `owner_type`, `owner_id` | The block header, the tag, the `sources` entry and the log |
| `score` | Higher is better | Only the ordering; it is not sent to the model |

### How 6.1 uses it

```python
chunks = retrieve(user_id, question, strategy, k, client=client, embedding_function=embedding_function)
```

- The user's **question is the search query**, unchanged.
- It is called **once per question**, in the same process. There is no HTTP call to `/ai/retrieve`.
- `client` and `embedding_function` come from the route's dependencies and are passed straight through.
- `where` is not used, so no metadata filter applies.
- **Empty list:** `answer_question()` returns `NOT_FOUND` and does not call the model.
- **The order is kept:** the best chunk becomes `D1` (or `K1`).

The two strategies differ on "nothing relevant":

- `sparse` returns an empty list when no chunk shares a word with the question.
- `dense` has no score threshold. It returns the nearest chunks even when they are unrelated, so the prompt rules must handle that case.

---

## 2. The Prompt Template ([prompt.py](../../AI/ai_service/rag/prompt.py))

### `SYSTEM`, `HUMAN`, `RAG_PROMPT`

- **`SYSTEM`** holds the rules:
  - Use **only** the context. No outside knowledge.
  - Cite the tag after each fact, for example `[D1]` or `[K1]`.
  - If the context does not contain the answer, reply exactly with `NOT_FOUND`.
  - Format: 1 to 3 sentences, then a `Sources:` line with the tags used.
- **`HUMAN`** holds the data:
  - `{context}`: the tagged chunks.
  - `{question}`: the user's question.
  - A short **reminder** of the main rules after the question.
- **`RAG_PROMPT`** is the `ChatPromptTemplate` that joins the two:

```python
RAG_PROMPT = ChatPromptTemplate.from_messages([("system", SYSTEM), ("human", HUMAN)])
```

**Why this layout:**

- Rules and data are in separate messages, so document text is not mixed into the instructions.
- The important rules appear at the start and again at the end of the prompt.
- The template has exactly two input variables: `context` and `question`.

`NOT_FOUND` is defined once and reused in `SYSTEM`, in `HUMAN` and in `chain.py`, so the model and the code use the same sentence.

### `format_context(chunks)`

It turns the chunks into two things at once:

| Output | Goes to | Content |
|---|---|---|
| Context text | The model, through `{context}` | One block per chunk, separated by a blank line |
| `sources` list | The caller | `label`, `doc_id`, `version`, `source`, `chunk_index` |

- A chunk with `owner_type == "core"` gets the prefix `K`; any other chunk gets `D`.
- `D` and `K` are numbered separately: `D1`, `K1`, `D2`.

One context block looks like this:

```
[D1] source=falcon-maintenance-policy.md version=1 section=## Routine inspection interval
Every Falcon X2 drone must receive a routine inspection every 30 days.
```

---

## 3. The Chain ([chain.py](../../AI/ai_service/rag/chain.py))

### `build_rag_chain(llm)`

```python
return RAG_PROMPT | llm | StrOutputParser()
```

This is LangChain Expression Language (LCEL): `|` passes the output of one step to the next.

| Step | Input | Output |
|---|---|---|
| `RAG_PROMPT` | `{"context": str, "question": str}` | A system message and a human message |
| `llm` | The two messages | A model message |
| `StrOutputParser()` | The model message | A plain `str` |

The model is a parameter, so the same chain works with the real chat model or a substitute.

### `answer_question(...)`

```python
answer_question(user_id, question, strategy="dense", k=4, *, llm, client=None, embedding_function=None) -> dict
```

| Step | What happens | Log event |
|---|---|---|
| 1 | Log the request (the question **length**, never its text) | `rag.query` |
| 2 | `retrieve()` returns the chunks | `retrieve.done` |
| 3 | No chunks: return `{"answer": NOT_FOUND, "sources": []}` | `rag.answer ... reason=no_context` |
| 4 | `format_context()` returns the context and the sources | `rag.context` (tag to `chunk_id` map) |
| 5 | Run the chain | |
| 6 | Return `{"answer", "sources"}` | `rag.answer` (80-character preview) |

The key call:

```python
answer = build_rag_chain(llm).invoke({"context": context, "question": question})
```

**Why the retriever is not inside the chain:**

- A retriever placed in the chain would hand its documents to the prompt, and the output parser would return only text.
- The metadata needed for `sources` would be lost to the caller.
- Calling `retrieve()` first keeps the metadata and uses one retrieval for both the prompt and the sources.

---

## 4. The `BaseModel` Classes and Their Users ([routes_rag.py](../../AI/ai_service/api/routes_rag.py))

A Pydantic `BaseModel` declares the fields of a piece of data and their rules. FastAPI uses it to check what comes in and what goes out.

### Who uses what

| Class | Kind | Used by |
|---|---|---|
| `RagQueryIn` | Request model | `rag_query(body: RagQueryIn, ...)` |
| `SourceOut` | One source entry | `RagQueryOut.sources` |
| `RagQueryOut` | Response model | `@router.post(..., response_model=RagQueryOut)` |

These classes exist at the **HTTP boundary** only. `answer_question()` takes plain arguments and returns a plain `dict`.

### `RagQueryIn`: the request

| Field | Rule | Default |
|---|---|---|
| `user_id` | Matches `USER_ID_RE` (the Phase 4 rule) | required |
| `question` | 1 to 2000 characters | required |
| `strategy` | `"dense"` or `"sparse"` | `"dense"` |
| `k` | 1 to `MAX_K` (20) | `4` |

- The `user_id` rule matters because it picks the collection name. A value such as `../bob` is rejected.
- `USER_ID_RE` and `MAX_K` are imported, so each limit is defined once.

### `SourceOut` and `RagQueryOut`: the response

- `SourceOut`: `label`, `doc_id`, `version`, `source`, `chunk_index`. These are the same five keys that `format_context()` builds.
- `RagQueryOut`: `answer: str` and `sources: list[SourceOut]`.
- FastAPI validates the returned `dict` against `RagQueryOut` before sending it.

### The route: `@router.post("/rag/query")`

The router has the prefix `/ai`, so the full path is `POST /ai/rag/query`.

`rag_query()` receives three objects through `Depends`:

| Argument | Provider | Why |
|---|---|---|
| `llm` | `chat_model_dep()` | Wraps `get_chat_model()`; without the wrapper, FastAPI would treat its `override` and `settings` arguments as request parameters |
| `client` | `get_chroma_client()` (Phase 4) | The same cached Chroma client as the other routes |
| `ef` | `get_embedding_function()` (Phase 5) | The same embedding function as `/ai/retrieve` |

The key call:

```python
return answer_question(body.user_id, body.question, body.strategy, body.k,
                       llm=llm, client=client, embedding_function=ef)
```

### Status codes

| Code | When |
|---|---|
| 200 | An answer, including the `NOT_FOUND` answer with empty `sources` |
| 422 | The body breaks a `RagQueryIn` rule, for example an empty question |
| 400 | `retrieve()` raises `ValueError`, for example a question made only of spaces |
| 502 | Any other error while answering, such as a model or network failure. Detail: `LLM call failed` |
| 500 | A missing API key (see Limitations) |

### Example

```json
POST /ai/rag/query
{"user_id": "alice", "question": "How often is a Falcon X2 inspected?"}
```

An illustrative response (the answer wording depends on the model):

```json
{
  "answer": "A routine inspection is required every 30 days [D1].\nSources: [D1]",
  "sources": [{"label": "D1", "doc_id": "3f9a1c2b7d0e", "version": 1,
               "source": "falcon-maintenance-policy.md", "chunk_index": 2}]
}
```

---

## Limitations

Each point was checked against the code.

- **Citations are not validated.** The code does not compare the tags in the answer with `sources`.
- **`sources` shows what was retrieved, not what was used.**
- **No score threshold.** With `dense`, weak chunks still reach the model, and only the prompt rules stop it from using them.
- **A missing key gives 500, not 502.** The chat model and the embedding function are built as dependencies, before the route's `try` block. An empty `LLM_API_KEY` or `EMBEDDING_API_KEY` raises there.
- **The 502 message can mislead.** An embedding failure inside `retrieve()` is also reported as `LLM call failed`. The log line `rag.failed` gives the error type.
- **Document text reaches the model.** Text inside an uploaded document could contain instructions. The system rules do not tell the model to ignore them.
- **No conversation memory.** Each question is handled as if it were the first one ever asked.
  - **Frontend:** `sendMessage` calls `ask(prompt)` with only the new text. Earlier messages stay on screen but are not sent.
  - **AI service:** `RagQueryIn` has no history field. `answer_question()` builds the prompt from the retrieved chunks and the current question only.
  - **Model:** each `.invoke()` is an independent call, so nothing carries over from the previous one.
  - **The `assistant` role:** a chat model receives a list of messages, each with a role. `system` holds the rules, `human` holds the user's input, and `assistant` holds a reply from the model.
    - `RAG_PROMPT` sends only a `system` and a `human` message. The `assistant` message is the model's output, which `StrOutputParser()` turns into plain text.
    - A conversation with memory would also send each earlier question as a `human` message and each earlier answer as an `assistant` message, placed before the current question. Phase 6 sends neither, so the model cannot see what it answered before.
  - **Example:** after "How often must a Falcon X2 be inspected?", the follow-up "And who owns that policy?" reaches `retrieve()` and the model without saying which policy "that" means. A correct answer is not guaranteed: it depends on whether retrieval returns a chunk from the intended document, which is less likely when several policy documents are stored.
  - **What a fix needs:** adding the history to the prompt is not enough. `retrieve()` searches with the raw question, so a follow-up also has to be rewritten into a standalone question before retrieval.
- **The answer preview is logged** (up to 80 characters) and can contain facts from a private document.
