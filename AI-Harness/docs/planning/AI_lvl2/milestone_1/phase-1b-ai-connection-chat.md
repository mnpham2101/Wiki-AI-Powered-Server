# Phase 1B — Basic AI Connection and Chat

Plan: `connect-ai-service-and-chat-with-history`
Milestone: 1 · Prompt: `.claude/prompts/milestone-1-planning.md` · Contracts: [Phase 0 §3](phase-0-architecture-environment.md#3-shared-contracts-normative-for-phases-1a6)

---

## 1. Introduction

### What this phase does

Phase 1B connects the AI service to the LLM provider and proves it works with chat:

- **M1-R05: connect to the AI service.** `AI/ai_service/llm/client.py` builds the OpenAI client, the LangChain chat model, the LangChain embeddings and the Chroma embedding function from `AISettings`. It retries rate-limit errors with a simple backoff and has a connection check. `AI/ai_service/llm/fakes.py` holds the offline test doubles that **every later phase** uses.
- **M1-R06: single prompt and continuous chat.** `ask_once()` sends one `system` + `user` prompt. `ChatSession` keeps a `messages` list and resends the whole list every turn (the course "stateless history" pattern). It trims old turns with `tiktoken` when the history passes a token budget. An in-memory `SessionStore` keeps one session per `session_id`. `POST /ai/chat` exposes this; it requires a verified `X-User-Id` (no anonymous access). On the backend, `backend/app/ai_client.py` and `POST /api/chat` proxy the frontend's chat to the AI service **without importing any AI package**.

### Inputs from other phases

| Input | From | Used for |
|---|---|---|
| `AISettings` / `get_settings()` with `llm_api_key`, `embedding_api_key`, `llm_base_url`, `chat_model`, `embedding_model` | P0-02 (§3.2) | every factory |
| `BackendSettings.ai_service_url` | P0-02 | `AIClient` base URL |
| `.venv` with `openai`, `langchain-openai`, `langchain-core`, `chromadb`, `tiktoken`, `requests`, `fastapi`, `httpx`; `AI/pytest.ini` with the `live` marker and `addopts = -m "not live"` | P0-03 | all tasks |
| `setup_logging()`, log format, logger name `ai.chat` / `backend.ai_client` | P0-05 (§3.6) | log lines below |
| `ai_service.api.app.create_app()`, `app.main.create_app()`, the SQLite `users` table with the seeded `admin` | P0-04, P0-06 | routes and route tests |
| `app.deps.current_user` (401 on missing/unknown `X-User-Id`) and `GET /api/users/{user_id}` (self-readable) | P1A (**already implemented**) | `POST /api/chat` auth (P1B-10); the AI service's user check calls the backend endpoint (P1B-07) |
| `AISettings.backend_url` | P0-02 | AI-side user verification |
| `LLM_BASE_URL` = course LiteLLM gateway (verified 2026-12-11: chat and embeddings return 200) | P0-07 | live tests (they skip if a key or the URL is empty) |

### Outputs of this phase

| Output | Consumed by |
|---|---|
| `ai_service/llm/fakes.py`: `FakeOpenAIClient`, `fake_embed`, `FakeEmbeddings`, `FakeEmbeddingFunction`, `FakeChatModel`, `make_echo_chat_model`, `make_rate_limit_error`, `make_auth_error`, `make_permission_error`, `make_connection_error`, `FakeBackendHttp` | P3 (SemanticChunker), P4 (Chroma), P5 (dense retrieval), P6 (RAG chain) |
| `ai_service/llm/client.py`: `get_openai_client`, `get_embedding_client`, `get_chat_model`, `get_embeddings`, `get_chroma_embedding_function`, `chat_completion`, `check_connection`, `check_embeddings`, `error_code`, `is_verified`, `reset_verified`, `LLMNotConfiguredError` | P3–P6 |
| `ai_service/llm/chat.py` (`ask_once`, `ChatSession`, `count_tokens`, `trim_history`) and `ai_service/llm/sessions.py` (`SessionStore`) | P6 (may reuse `count_tokens`) |
| `POST /ai/chat` (requires verified `X-User-Id`) | backend proxy, P6 |
| `ai_service/api/auth.py` (`verified_user`, `get_backend_http`) | P1B-07; P4/P6 AI routes reuse it for any user-scoped route |
| `backend/app/ai_client.py` (`AIClient`, `AIServiceError`, `get_ai_client`) | P4 adds `embed_document`, P6 adds `ask` |
| `POST /api/chat` | frontend chat panel |

#### Contract: exact signatures (normative for P3–P6)

```python
# AI/ai_service/llm/client.py
class LLMNotConfiguredError(RuntimeError): ...

def get_openai_client(override=None, settings: AISettings | None = None) -> OpenAI            # LLM_API_KEY
def get_embedding_client(override=None, settings: AISettings | None = None) -> OpenAI         # EMBEDDING_API_KEY
def get_chat_model(override=None, settings: AISettings | None = None,
                   temperature: float = 0) -> ChatOpenAI                                     # LLM_API_KEY
def get_embeddings(override=None, settings: AISettings | None = None) -> OpenAIEmbeddings     # EMBEDDING_API_KEY
def get_chroma_embedding_function(override=None,
                                  settings: AISettings | None = None) -> OpenAIEmbeddingFunction  # EMBEDDING_API_KEY
def chat_completion(client, model: str, messages: list[dict], *, max_attempts: int = 3,
                    base_delay: float = 1.0, sleep=None) -> str
def check_connection(client=None, settings: AISettings | None = None) -> dict   # {"ok", "model", "error"}
def error_code(exc: Exception, purpose: str = "chat", model: str = "") -> str     # e.g. "budget_exhausted", "forbidden"
def is_verified(purpose: str, model: str) -> bool     # True after one successful call for this purpose+model
def reset_verified() -> None                          # tests only
def check_embeddings(client=None, settings: AISettings | None = None) -> dict   # {"ok", "model", "dims", "error"}

# AI/ai_service/llm/fakes.py
FAKE_DIM = 64
def fake_embed(text: str, dim: int = FAKE_DIM) -> list[float]
class FakeOpenAIClient:
    def __init__(self, replies: list[str | None] | None = None,
                 errors: list[Exception] | None = None, default_reply: str = "fake reply")
    calls: list[dict]            # {"model", "messages" (deep copy), "kwargs"} per chat call
    embedding_calls: list[dict]  # {"model", "input"} per embeddings call
    chat.completions.create(model, messages, **kwargs)  # -> .choices[0].message.content
    embeddings.create(model, input, **kwargs)           # -> .data[i].embedding
class FakeEmbeddings(Embeddings):           # embed_documents(texts), embed_query(text); dim=64
class FakeEmbeddingFunction(EmbeddingFunction[Documents]):   # __call__(input) -> vectors; same as FakeEmbeddings
class FakeChatModel(FakeListChatModel):     # FakeChatModel(responses=["a", "b"]); usable in prompt | llm | StrOutputParser()
def make_echo_chat_model() -> RunnableLambda  # replies "ECHO:\n" + every message content it received
def make_rate_limit_error() -> openai.RateLimitError       # status 429
def make_auth_error() -> openai.AuthenticationError        # status 401
def make_permission_error() -> openai.PermissionDeniedError  # status 403
def make_connection_error() -> openai.APIConnectionError
class FakeBackendHttp:    # stands in for `requests` in the AI service's user check (added in P1B-07)
    def __init__(self, known_users=(), error: Exception | None = None)   # .calls: [{method, url, headers}]
    def request(self, method, url, **kw)   # 200 if the id in the URL is known, else 404; raises `error` if set
```

Rules for consumers:

- Production code calls a factory with no `override`. Tests pass a fake as `override`. A factory **never** returns a fake by itself.
- Every factory returns `override` unchanged when it is not `None`, without reading settings or keys.
- A missing key raises `LLMNotConfiguredError` naming the env var. Keys are never logged or printed.
- **403 handling (model-scoped keys, $5 budget per key).** A key+model pair becomes *verified* after its first successful call (`check_connection`, `check_embeddings`, or any `chat_completion`). `error_code()` maps a 403 (`openai.PermissionDeniedError`) to `budget_exhausted` for a verified pair and to `forbidden` (wrong key or model) for an unverified one. The live-test fixtures in P1B-08 establish the baseline. Backoff stays 1s, 2s, 3 attempts.
- **Identity.** `/ai/chat` never serves anonymous callers: `X-User-Id` is required and verified (see P1B-07). There is no `"anonymous"` default anywhere in the phase.
- Chat factories use `LLM_API_KEY`. Embedding factories use `EMBEDDING_API_KEY`. The gateway keys are **model-scoped** (the chat key gets 403 on `/embeddings`), so there is **no fallback** between them: an empty `EMBEDDING_API_KEY` raises `LLMNotConfiguredError`. All factories share `LLM_BASE_URL`, and an empty value means the library default (`api.openai.com`).

### Data flow and API calls

![Phase 1B data flow](../../../assets/phase-1b-flow.svg)

### Subphases

| Subphase | Tasks | Order |
|---|---|---|
| **1B.1 LLM connection (AI)** | P1B-01 chat fake → P1B-02 embedding and LangChain fakes → P1B-03 factories → P1B-04 retry and connection check | sequential (01/02 share `fakes.py`, 03/04 share `client.py`, and 03 tests use the fakes) |
| **1B.2 Chat (AI)** | P1B-05 `ask_once` + `ChatSession` + trimming → P1B-06 `SessionStore` → P1B-07 `POST /ai/chat` (+ user verification) → P1B-08 live tests | sequential (each imports the previous) |
| **1B.3 Backend proxy** | P1B-09 `AIClient` → P1B-10 `POST /api/chat` | sequential, coded against the §3.4 contract only |

**Parallel:**

- 1B.3 runs **in parallel with 1B.1 and 1B.2** from the start. It depends only on P0 and uses a fake HTTP object, not the AI code.
- The whole phase runs in parallel with **Phase 1A**. The only shared files are `backend/app/main.py` (one `include_router` line each) and nothing else.
- **P2/P3 can start as soon as P1B-02 and P1B-03 are merged.** They need the fakes and factories, not chat.

### Task → requirement map

| Task | Title | M1 req | Requirement IDs |
|---|---|---|---|
| TASK-M1-P1B-01 | Fake OpenAI client and error factories | M1-R05, M1-R06 | AI-19 |
| TASK-M1-P1B-02 | Fake embeddings and fake chat models | M1-R05 | AI-21, AI-19 |
| TASK-M1-P1B-03 | Client factories for chat and embeddings | M1-R05 | AI-19, AI-21, CORE-09 |
| TASK-M1-P1B-04 | Rate-limit retry, connection check, 403 classification | M1-R05 | AI-19 (429/403 handling) |
| TASK-M1-P1B-05 | Single prompt and multi-turn `ChatSession` with trimming | M1-R06 | AI-09 (short-term memory, simplified), CORE-05 |
| TASK-M1-P1B-06 | In-memory chat session store | M1-R06 | AI-09, BE-02 (simplified: in memory), CORE-08 (session owner) |
| TASK-M1-P1B-07 | `POST /ai/chat` route with verified user | M1-R06 | AI-09, AI-19, CORE-08 |
| TASK-M1-P1B-08 | Opt-in live chat and embedding tests | M1-R05, M1-R06 | AI-19, AI-21 |
| TASK-M1-P1B-09 | Backend AI client for chat | M1-R05 | BE-17, CORE-05 |
| TASK-M1-P1B-10 | Backend `POST /api/chat` proxy (uses P1A `current_user`) | M1-R06 | CORE-05, CORE-08, FE-02 (backend side) |

### Course-scope check (every library API used)

Notes folder: `AI_Study_Notes/document/study-notes/markdowns/`.

| API | Where | Note |
|---|---|---|
| `OpenAI(api_key=…)`, `OpenAI(max_retries=…, timeout=…)` | client.py | develop-ai-systems-with-openai §1.2, §2.4 |
| `client.chat.completions.create(model, messages)`, `response.choices[0].message.content` | client.py | develop-ai-systems-with-openai §2.1 |
| `system` / `user` / `assistant` roles | chat.py | develop-ai-systems-with-openai §2.2 |
| `openai.AuthenticationError`, `RateLimitError`, `APIConnectionError`, `APIStatusError` (`.status_code`), `openai.OpenAIError` base; backoff `time.sleep(2 ** attempt)` | client.py, routes | develop-ai-systems-with-openai §2.4 |
| `tiktoken.encoding_for_model()`, `enc.encode()`; per-message overhead; keep the system message and the most recent turns | chat.py | develop-ai-systems-with-openai §2.5 |
| append the `assistant` reply and resend the full `messages` list | chat.py | develop-ai-systems-with-openai §2.6; curriculum-reference §10 |
| `client.embeddings.create(model, input)`, `.data[0].embedding` | client.py, fakes | working-with-openai-embeddings §1.3 |
| `ChatOpenAI(model, api_key, temperature)`, `.invoke()` | client.py | working-with-langchain §1.2; rag-with-langchain §1.1 |
| `OpenAIEmbeddings(model=…)` | client.py | rag-with-langchain §1.1 |
| `ChatPromptTemplate.from_messages`, `prompt \| llm \| StrOutputParser()` | fake tests | working-with-langchain §1.3, §2.2 |
| `embedding_functions.OpenAIEmbeddingFunction(api_key_env_var, model_name)` | client.py | working-with-chroma-vector-database §1.3 |
| `chromadb.EphemeralClient()`, `get_or_create_collection(…, configuration={"hnsw": {"space": "cosine"}})`, `add`, `query` | fake tests | working-with-chroma-vector-database §1 |
| `requests` HTTP call, `raise_for_status`/timeouts | backend ai_client.py | develop-ai-systems-with-openai §3.4 (backend is not AI code; the course limit applies to AI code) |

**Outside the notes, and why it is allowed:**

- `base_url` (`OpenAI`, `ChatOpenAI`, `OpenAIEmbeddings`) and `api_base` (`OpenAIEmbeddingFunction`) are the one addition the brief allows. They are needed to reach the OpenAI-compatible course gateway (Phase 0 D7).
- **Test doubles only**, never on a production path: `langchain_core.embeddings.Embeddings` (base class), `FakeListChatModel`, `RunnableLambda`, `AIMessage`, `chromadb.EmbeddingFunction` (base class), and `httpx.Request/Response` (needed to build `openai` error objects). Phase 0 §3.8 requires these interfaces. Standard library: `types.SimpleNamespace`, `hashlib`, `copy`, `threading`, `uuid`.
- `fastapi`/`pydantic` is the service framework chosen in Phase 0 (D1). It is not AI logic.

---

## 2. Tasks

All commands are **PowerShell, started in `AI-Harness/`**. AI tests run from `AI/` (its `pytest.ini` sets `pythonpath = .`), and backend tests run from `backend/`. Add `-o log_cli=true --log-cli-level=INFO` to see the log lines. Pytest prints them as `INFO     ai.chat:chat.py:NN event=…`; a running service prints them in the §3.6 format `… | INFO  | ai.chat | event=…`.

**One-time prerequisite for offline tests (P1B-05 onward):** `tiktoken` downloads the `o200k_base` file on first use and caches it. Warm the cache once while online:

```powershell
.\.venv\Scripts\python -c "import tiktoken; print(len(tiktoken.encoding_for_model('gpt-4o-mini').encode('warm cache')))"
```

---

### TASK-M1-P1B-01 — Fake OpenAI client and error factories

- **Objective:** an offline stand-in for `openai.OpenAI` that returns scripted replies and records every `messages` list it receives.
- **Files:** create `AI/ai_service/llm/__init__.py` (empty), `AI/ai_service/llm/fakes.py`; test `AI/tests/test-scripts/test_fakes_openai.py`.
- **Changes:**

```python
# AI/ai_service/llm/fakes.py
"""Offline test doubles for the LLM layer. Used by tests in every phase, never by production code."""
import copy
import hashlib
import math
import re
from types import SimpleNamespace

import httpx
import openai

FAKE_DIM = 64
_FAKE_URL = "https://fake-llm.test/v1/chat/completions"


def fake_embed(text: str, dim: int = FAKE_DIM) -> list[float]:
    """Bag-of-words hashing into `dim` buckets, L2-normalised: texts sharing words are close."""
    vec = [0.0] * dim
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        # md5, not hash(): Python's hash() is salted per process and would break determinism
        vec[int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        vec[0] = 1.0
        return vec
    return [v / norm for v in vec]


class FakeOpenAIClient:
    """Duck-types openai.OpenAI: client.chat.completions.create and client.embeddings.create."""

    def __init__(self, replies=None, errors=None, default_reply="fake reply"):
        self.replies = list(replies or [])
        self.errors = list(errors or [])
        self.default_reply = default_reply
        self.calls: list[dict] = []
        self.embedding_calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create_completion))
        self.embeddings = SimpleNamespace(create=self._create_embedding)

    def _create_completion(self, model, messages, **kwargs):
        # deep copy: ChatSession keeps appending to the same list after the call
        self.calls.append({"model": model, "messages": copy.deepcopy(messages), "kwargs": kwargs})
        if self.errors:
            raise self.errors.pop(0)
        content = self.replies.pop(0) if self.replies else self.default_reply
        message = SimpleNamespace(role="assistant", content=content)
        return SimpleNamespace(
            model=model,
            choices=[SimpleNamespace(index=0, message=message, finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0, total_tokens=0),
        )

    def _create_embedding(self, model, input, **kwargs):
        texts = [input] if isinstance(input, str) else list(input)
        self.embedding_calls.append({"model": model, "input": texts})
        if self.errors:
            raise self.errors.pop(0)
        data = [SimpleNamespace(index=i, embedding=fake_embed(t)) for i, t in enumerate(texts)]
        return SimpleNamespace(model=model, data=data)


def _response(status: int) -> httpx.Response:
    return httpx.Response(status, request=httpx.Request("POST", _FAKE_URL))


def make_rate_limit_error() -> openai.RateLimitError:
    return openai.RateLimitError("rate limited (fake)", response=_response(429), body=None)


def make_auth_error() -> openai.AuthenticationError:
    return openai.AuthenticationError("invalid api key (fake)", response=_response(401), body=None)


def make_permission_error() -> openai.PermissionDeniedError:
    return openai.PermissionDeniedError("forbidden (fake)", response=_response(403), body=None)


def make_connection_error() -> openai.APIConnectionError:
    return openai.APIConnectionError(request=httpx.Request("POST", _FAKE_URL))
```

- **Tests:**

```python
# AI/tests/test-scripts/test_fakes_openai.py
import math

import openai
import pytest

from ai_service.llm.fakes import (FAKE_DIM, FakeOpenAIClient, fake_embed, make_auth_error,
                          make_connection_error, make_permission_error, make_rate_limit_error)


def _reply(client, messages):
    return client.chat.completions.create(model="gpt-4o-mini", messages=messages).choices[0].message.content


def test_replies_in_order_then_default():
    fake = FakeOpenAIClient(replies=["one", "two"])
    msgs = [{"role": "user", "content": "hi"}]
    assert [_reply(fake, msgs) for _ in range(3)] == ["one", "two", "fake reply"]
    assert len(fake.calls) == 3 and fake.calls[0]["model"] == "gpt-4o-mini"


def test_records_a_copy_of_messages():
    fake = FakeOpenAIClient(replies=["ok"])
    msgs = [{"role": "user", "content": "first"}]
    _reply(fake, msgs)
    msgs.append({"role": "assistant", "content": "ok"})
    assert fake.calls[0]["messages"] == [{"role": "user", "content": "first"}]


def test_errors_are_raised_first_and_calls_still_recorded():
    fake = FakeOpenAIClient(replies=["ok"], errors=[make_rate_limit_error()])
    with pytest.raises(openai.RateLimitError):
        _reply(fake, [{"role": "user", "content": "x"}])
    assert _reply(fake, [{"role": "user", "content": "x"}]) == "ok"
    assert len(fake.calls) == 2


def test_embeddings_create_accepts_str_and_list():
    fake = FakeOpenAIClient()
    one = fake.embeddings.create(model="text-embedding-3-small", input="hello world")
    many = fake.embeddings.create(model="text-embedding-3-small", input=["hello world", "bye"])
    assert len(one.data) == 1 and len(many.data) == 2
    assert one.data[0].embedding == many.data[0].embedding
    assert fake.embedding_calls[1]["input"] == ["hello world", "bye"]


def test_fake_embed_is_deterministic_and_normalised():
    v = fake_embed("Warranty covers parts")
    assert v == fake_embed("warranty COVERS parts!")
    assert len(v) == FAKE_DIM
    assert math.isclose(sum(x * x for x in v), 1.0)
    assert fake_embed("") == [1.0] + [0.0] * (FAKE_DIM - 1)


def test_error_factories_build_real_openai_errors():
    assert make_rate_limit_error().status_code == 429
    assert make_auth_error().status_code == 401
    assert make_permission_error().status_code == 403
    assert isinstance(make_connection_error(), openai.APIConnectionError)
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_fakes_openai.py -v; Pop-Location` → `6 passed`.
- **Expected log:** none (fakes do not log).
- **Dependencies:** P0-03 · **Parallel:** yes, with 1B.3 (P1B-09/10) and Phase 1A
- **Commit:** `test(llm): add FakeOpenAIClient and error factories [TASK-M1-P1B-01]`

---

### TASK-M1-P1B-02 — Fake embeddings and fake chat models

- **Objective:** offline LangChain embeddings, a Chroma embedding function and chat models with the same vectors and interfaces as the real ones, for P3–P6.
- **Files:** modify `AI/ai_service/llm/fakes.py` (append); test `AI/tests/test-scripts/test_fakes_embeddings.py`.
- **Changes:**

```python
# AI/ai_service/llm/fakes.py  — add to the imports
from chromadb import Documents, EmbeddingFunction
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda


class FakeEmbeddings(Embeddings):
    """Stand-in for langchain_openai.OpenAIEmbeddings."""

    def __init__(self, dim: int = FAKE_DIM):
        self.dim = dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [fake_embed(t, self.dim) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return fake_embed(text, self.dim)


class FakeEmbeddingFunction(EmbeddingFunction[Documents]):
    """Stand-in for chromadb OpenAIEmbeddingFunction; same vectors as FakeEmbeddings."""

    def __init__(self, dim: int = FAKE_DIM):
        self.dim = dim

    def __call__(self, input: Documents):
        return [fake_embed(t, self.dim) for t in input]


class FakeChatModel(FakeListChatModel):
    """Scripted chat model: FakeChatModel(responses=["a", "b"]) replies a, b, a, …"""


def _echo(prompt) -> AIMessage:
    if isinstance(prompt, str):
        text = prompt
    elif hasattr(prompt, "to_messages"):
        text = "\n".join(m.content for m in prompt.to_messages())
    else:
        text = "\n".join(getattr(m, "content", str(m)) for m in prompt)
    return AIMessage(content="ECHO:\n" + text)


def make_echo_chat_model() -> RunnableLambda:
    """Replies with every message it received, so a test can see which context reached the model (P6 v1 vs v2)."""
    return RunnableLambda(_echo)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_fakes_embeddings.py
import chromadb
import numpy as np
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from ai_service.llm.fakes import FakeChatModel, FakeEmbeddingFunction, FakeEmbeddings, make_echo_chat_model


def _cos(a, b):
    return float(np.dot(a, b))  # vectors are L2-normalised


def test_query_and_document_vectors_match():
    fe = FakeEmbeddings()
    assert fe.embed_query("battery warranty") == fe.embed_documents(["battery warranty"])[0]


def test_shared_words_are_closer():
    fe = FakeEmbeddings()
    q = fe.embed_query("battery warranty period")
    near = fe.embed_query("the warranty period for the battery")
    far = fe.embed_query("pizza dough recipe")
    assert _cos(q, near) > _cos(q, far)


def test_embedding_function_matches_langchain_fake():
    texts = ["battery warranty", "pizza recipe"]
    vectors = FakeEmbeddingFunction()(texts)
    for got, want in zip(vectors, FakeEmbeddings().embed_documents(texts)):
        assert np.allclose(got, want)


def test_chroma_accepts_fake_embedding_function():
    client = chromadb.EphemeralClient()
    col = client.get_or_create_collection(
        name="p1b_fake_smoke", embedding_function=FakeEmbeddingFunction(),
        configuration={"hnsw": {"space": "cosine"}})
    col.add(ids=["w", "p"], documents=["battery warranty is 24 months", "pizza dough needs yeast"])
    res = col.query(query_texts=["how long is the battery warranty"], n_results=1)
    assert res["ids"][0] == ["w"]


def test_fake_chat_model_in_lcel_chain():
    prompt = ChatPromptTemplate.from_messages([("system", "Be brief."), ("human", "{q}")])
    chain = prompt | FakeChatModel(responses=["first", "second"]) | StrOutputParser()
    assert chain.invoke({"q": "a"}) == "first"
    assert chain.invoke({"q": "b"}) == "second"


def test_echo_model_returns_the_context_it_received():
    prompt = ChatPromptTemplate.from_messages(
        [("system", "Context: {context}"), ("human", "{question}")])
    chain = prompt | make_echo_chat_model() | StrOutputParser()
    out = chain.invoke({"context": "warranty is 24 months (v1)", "question": "How long?"})
    assert out.startswith("ECHO:") and "24 months (v1)" in out and "How long?" in out
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_fakes_embeddings.py -v; Pop-Location` → `6 passed`.
- **Expected log:** none. Recent chromadb versions may print a `DeprecationWarning` about a "legacy" custom embedding function. That warning is harmless here; P4 decides whether to add `name()` to the fake.
- **Dependencies:** P1B-01 (same file) · **Parallel:** no (with P1B-01); yes with 1B.3
- **Commit:** `test(llm): add fake embeddings and fake chat models [TASK-M1-P1B-02]`

---

### TASK-M1-P1B-03 — Client factories for chat and embeddings

- **Objective:** one place that turns `AISettings` into real clients, using the chat key for chat and the embedding key for embeddings, with an `override` hook for fakes.
- **Files:** create `AI/ai_service/llm/client.py`; test `AI/tests/test-scripts/test_llm_client.py`.
- **Changes:**

```python
# AI/ai_service/llm/client.py
import logging

import chromadb.utils.embedding_functions as embedding_functions
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from openai import OpenAI

from ai_service.config import AISettings, get_settings

log = logging.getLogger("ai.chat")
TIMEOUT_SECONDS = 30.0


class LLMNotConfiguredError(RuntimeError):
    """A key needed for the LLM provider is empty in AI-Harness/.env."""


def _require(value: str, env_name: str) -> str:
    if not value:
        raise LLMNotConfiguredError(f"{env_name} is empty; set it in AI-Harness/.env")
    return value


def _base_url(s: AISettings) -> str | None:
    return s.llm_base_url or None


def get_openai_client(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    # max_retries=0: chat_completion() does the retrying, so the backoff is visible and testable
    client = OpenAI(api_key=_require(s.llm_api_key, "LLM_API_KEY"), base_url=_base_url(s),
                    max_retries=0, timeout=TIMEOUT_SECONDS)
    log.info("event=llm.client_created purpose=chat model=%s base_url=%s",
             s.chat_model, s.llm_base_url or "default")
    return client


def get_embedding_client(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    client = OpenAI(api_key=_require(s.embedding_api_key, "EMBEDDING_API_KEY"), base_url=_base_url(s),
                    timeout=TIMEOUT_SECONDS)
    log.info("event=llm.client_created purpose=embedding model=%s base_url=%s",
             s.embedding_model, s.llm_base_url or "default")
    return client


def get_chat_model(override=None, settings: AISettings | None = None, temperature: float = 0):
    if override is not None:
        return override
    s = settings or get_settings()
    return ChatOpenAI(model=s.chat_model, api_key=_require(s.llm_api_key, "LLM_API_KEY"),
                      base_url=_base_url(s), temperature=temperature)


def get_embeddings(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    return OpenAIEmbeddings(model=s.embedding_model,
                            api_key=_require(s.embedding_api_key, "EMBEDDING_API_KEY"),
                            base_url=_base_url(s))


def get_chroma_embedding_function(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    _require(s.embedding_api_key, "EMBEDDING_API_KEY")
    # course pattern: the function reads the key from the named env var (model-scoped key, no fallback)
    return embedding_functions.OpenAIEmbeddingFunction(
        api_key_env_var="EMBEDDING_API_KEY",
        model_name=s.embedding_model,
        api_base=_base_url(s),
    )
```

- **Tests:**

```python
# AI/tests/test-scripts/test_llm_client.py
import dataclasses

import chromadb.utils.embedding_functions as embedding_functions
import pytest

from ai_service.config import get_settings
from ai_service.llm import client as llm
from ai_service.llm.fakes import FakeChatModel, FakeEmbeddingFunction, FakeEmbeddings, FakeOpenAIClient

GATEWAY = "https://gateway.example.test/v1"


def make_settings(**overrides):
    values = dict(llm_api_key="test-chat-key", embedding_api_key="test-embed-key",
                  llm_base_url=GATEWAY, chat_model="gpt-4o-mini",
                  embedding_model="text-embedding-3-small")
    values.update(overrides)
    return dataclasses.replace(get_settings(), **values)


def test_overrides_are_returned_unchanged_without_keys():
    s = make_settings(llm_api_key="", embedding_api_key="")
    fake, fe, fef, fcm = FakeOpenAIClient(), FakeEmbeddings(), FakeEmbeddingFunction(), FakeChatModel(responses=["x"])
    assert llm.get_openai_client(fake, s) is fake
    assert llm.get_embedding_client(fake, s) is fake
    assert llm.get_chat_model(fcm, s) is fcm
    assert llm.get_embeddings(fe, s) is fe
    assert llm.get_chroma_embedding_function(fef, s) is fef


def test_openai_client_uses_chat_key_and_gateway(caplog):
    caplog.set_level("INFO")
    c = llm.get_openai_client(settings=make_settings())
    assert c.api_key == "test-chat-key"
    assert str(c.base_url).rstrip("/") == GATEWAY
    assert c.max_retries == 0
    assert "event=llm.client_created purpose=chat model=gpt-4o-mini" in caplog.text
    assert "test-chat-key" not in caplog.text


def test_empty_base_url_means_library_default(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    c = llm.get_openai_client(settings=make_settings(llm_base_url=""))
    assert str(c.base_url).startswith("https://api.openai.com/v1")


def test_embedding_client_uses_embedding_key():
    c = llm.get_embedding_client(settings=make_settings())
    assert c.api_key == "test-embed-key"


def test_chat_model_uses_chat_key():
    m = llm.get_chat_model(settings=make_settings())
    assert m.model_name == "gpt-4o-mini"
    assert m.openai_api_key.get_secret_value() == "test-chat-key"
    assert m.temperature == 0


def test_embeddings_use_embedding_key():
    e = llm.get_embeddings(settings=make_settings())
    assert e.model == "text-embedding-3-small"
    assert e.openai_api_key.get_secret_value() == "test-embed-key"


def test_chroma_embedding_function_built_from_embedding_env_var(monkeypatch):
    monkeypatch.setenv("EMBEDDING_API_KEY", "test-embed-key")
    ef = llm.get_chroma_embedding_function(settings=make_settings())
    assert isinstance(ef, embedding_functions.OpenAIEmbeddingFunction)


def test_missing_keys_raise_named_error():
    with pytest.raises(llm.LLMNotConfiguredError, match="LLM_API_KEY"):
        llm.get_openai_client(settings=make_settings(llm_api_key=""))
    # model-scoped keys: an empty embedding key must NOT fall back to the chat key
    with pytest.raises(llm.LLMNotConfiguredError, match="EMBEDDING_API_KEY"):
        llm.get_embeddings(settings=make_settings(embedding_api_key=""))
    with pytest.raises(llm.LLMNotConfiguredError, match="EMBEDDING_API_KEY"):
        llm.get_chroma_embedding_function(settings=make_settings(embedding_api_key=""))
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_llm_client.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `8 passed`. No network: constructing the clients does not call the provider.
- **Expected log:**
```
INFO     ai.chat:client.py:… event=llm.client_created purpose=chat model=gpt-4o-mini base_url=https://gateway.example.test/v1
INFO     ai.chat:client.py:… event=llm.client_created purpose=embedding model=text-embedding-3-small base_url=https://gateway.example.test/v1
```
- **Dependencies:** P0-02, P0-03, P1B-02 · **Parallel:** no (with 1B.1); yes with 1B.3
- **Commit:** `feat(llm): add chat and embedding client factories [TASK-M1-P1B-03]`

---

### TASK-M1-P1B-04 — Rate-limit retry and connection check

- **Objective:** one chat-call helper that retries `RateLimitError` with exponential backoff and fails fast on authentication errors, plus check functions that report whether chat and embeddings work. It also tells a 403 caused by an exhausted $5 key budget apart from a wrong key or model: a 403 on a pair that already succeeded once means `budget_exhausted`.
- **Files:** modify `AI/ai_service/llm/client.py` (append); test `AI/tests/test-scripts/test_llm_errors.py`.
- **Changes:**

```python
# AI/ai_service/llm/client.py — add to the imports
import time
import openai

_verified: set[tuple[str, str]] = set()     # (purpose, model) pairs that have succeeded once in this process


def is_verified(purpose: str, model: str) -> bool:
    return (purpose, model) in _verified


def reset_verified() -> None:
    _verified.clear()


def chat_completion(client, model: str, messages: list[dict], *, max_attempts: int = 3,
                    base_delay: float = 1.0, sleep=None) -> str:
    """Course pattern (develop-ai-systems-with-openai §2.4): retry only RateLimitError, sleeping 1s, 2s, …"""
    sleep = sleep or time.sleep
    for attempt in range(max_attempts):
        try:
            response = client.chat.completions.create(model=model, messages=messages)
            _verified.add(("chat", model))
            return response.choices[0].message.content or ""
        except openai.RateLimitError:
            if attempt == max_attempts - 1:
                log.warning("event=llm.rate_limited model=%s attempts=%d", model, max_attempts)
                raise
            delay = base_delay * 2 ** attempt
            log.warning("event=llm.retry reason=rate_limit attempt=%d delay=%.1f", attempt + 1, delay)
            sleep(delay)
        except openai.AuthenticationError:
            log.error("event=llm.auth_failed model=%s", model)
            raise
    raise RuntimeError("unreachable")


def error_code(exc: Exception, purpose: str = "chat", model: str = "") -> str:
    if isinstance(exc, LLMNotConfiguredError):
        return "not_configured"
    if isinstance(exc, openai.AuthenticationError):
        return "authentication"
    if isinstance(exc, openai.PermissionDeniedError):      # before APIStatusError (its base class)
        return "budget_exhausted" if is_verified(purpose, model) else "forbidden"
    if isinstance(exc, openai.RateLimitError):
        return "rate_limit"
    if isinstance(exc, openai.APIConnectionError):
        return "connection"
    if isinstance(exc, openai.APIStatusError):
        return f"status_{exc.status_code}"
    return type(exc).__name__


def check_connection(client=None, settings: AISettings | None = None) -> dict:
    s = settings or get_settings()
    result = {"ok": True, "model": s.chat_model, "error": ""}
    try:
        chat_completion(get_openai_client(client, s), s.chat_model,
                        [{"role": "user", "content": "Reply with OK"}], max_attempts=1)
    except (LLMNotConfiguredError, openai.OpenAIError) as exc:
        result.update(ok=False, error=error_code(exc, "chat", s.chat_model))
    log.info("event=llm.check target=chat ok=%s model=%s error=%s", result["ok"], s.chat_model, result["error"])
    return result


def check_embeddings(client=None, settings: AISettings | None = None) -> dict:
    s = settings or get_settings()
    result = {"ok": True, "model": s.embedding_model, "dims": 0, "error": ""}
    try:
        response = get_embedding_client(client, s).embeddings.create(model=s.embedding_model, input="ping")
        result["dims"] = len(response.data[0].embedding)
        _verified.add(("embedding", s.embedding_model))
    except (LLMNotConfiguredError, openai.OpenAIError) as exc:
        result.update(ok=False, error=error_code(exc, "embedding", s.embedding_model))
    log.info("event=llm.check target=embedding ok=%s model=%s dims=%d error=%s",
             result["ok"], s.embedding_model, result["dims"], result["error"])
    return result


if __name__ == "__main__":          # python -m ai_service.llm.client
    from ai_service.logging_setup import setup_logging
    setup_logging("INFO")
    chat, emb = check_connection(), check_embeddings()
    print(f"chat:      ok={chat['ok']} model={chat['model']} error={chat['error']}")
    print(f"embedding: ok={emb['ok']} model={emb['model']} dims={emb['dims']} error={emb['error']}")
    raise SystemExit(0 if chat["ok"] and emb["ok"] else 1)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_llm_errors.py
import dataclasses

import openai
import pytest

from ai_service.config import get_settings
from ai_service.llm.client import chat_completion, check_connection, check_embeddings, error_code, reset_verified
from ai_service.llm.fakes import (FakeOpenAIClient, make_auth_error, make_connection_error,
                          make_permission_error, make_rate_limit_error)

MSGS = [{"role": "user", "content": "hi"}]


@pytest.fixture(autouse=True)
def _fresh_verified_state():
    reset_verified()
    yield
    reset_verified()


S = dataclasses.replace(get_settings(), chat_model="gpt-4o-mini", embedding_model="text-embedding-3-small")


def test_rate_limit_is_retried_with_backoff(caplog):
    caplog.set_level("INFO")
    fake = FakeOpenAIClient(replies=["ok"], errors=[make_rate_limit_error(), make_rate_limit_error()])
    sleeps = []
    assert chat_completion(fake, "gpt-4o-mini", MSGS, sleep=sleeps.append) == "ok"
    assert sleeps == [1.0, 2.0] and len(fake.calls) == 3
    assert "event=llm.retry reason=rate_limit attempt=1 delay=1.0" in caplog.text


def test_rate_limit_gives_up_after_max_attempts():
    fake = FakeOpenAIClient(errors=[make_rate_limit_error()] * 3)
    sleeps = []
    with pytest.raises(openai.RateLimitError):
        chat_completion(fake, "gpt-4o-mini", MSGS, sleep=sleeps.append)
    assert sleeps == [1.0, 2.0] and len(fake.calls) == 3


def test_auth_error_is_not_retried(caplog):
    fake = FakeOpenAIClient(errors=[make_auth_error()])
    with pytest.raises(openai.AuthenticationError):
        chat_completion(fake, "gpt-4o-mini", MSGS, sleep=lambda s: None)
    assert len(fake.calls) == 1
    assert "event=llm.auth_failed model=gpt-4o-mini" in caplog.text


def test_connection_error_is_not_retried():
    fake = FakeOpenAIClient(errors=[make_connection_error()])
    with pytest.raises(openai.APIConnectionError):
        chat_completion(fake, "gpt-4o-mini", MSGS)
    assert len(fake.calls) == 1


def test_none_content_becomes_empty_string():
    assert chat_completion(FakeOpenAIClient(replies=[None]), "gpt-4o-mini", MSGS) == ""


def test_check_connection_ok_and_auth_failure(caplog):
    caplog.set_level("INFO")
    assert check_connection(FakeOpenAIClient(replies=["OK"]), S) == {"ok": True, "model": "gpt-4o-mini", "error": ""}
    bad = check_connection(FakeOpenAIClient(errors=[make_auth_error()]), S)
    assert bad["ok"] is False and bad["error"] == "authentication"
    assert "event=llm.check target=chat ok=False model=gpt-4o-mini error=authentication" in caplog.text


def test_check_connection_reports_missing_key():
    result = check_connection(settings=dataclasses.replace(S, llm_api_key=""))
    assert result == {"ok": False, "model": "gpt-4o-mini", "error": "not_configured"}


def test_check_embeddings_reports_dimensions():
    result = check_embeddings(FakeOpenAIClient(), S)
    assert result == {"ok": True, "model": "text-embedding-3-small", "dims": 64, "error": ""}


def test_403_before_any_success_is_forbidden_not_budget():
    bad = check_connection(FakeOpenAIClient(errors=[make_permission_error()]), S)
    assert bad["error"] == "forbidden"


def test_403_after_a_success_is_budget_exhausted():
    fake = FakeOpenAIClient(replies=["OK"], errors=[])
    assert check_connection(fake, S)["ok"] is True          # baseline: key + model pair is now verified
    fake.errors.append(make_permission_error())
    assert check_connection(fake, S)["error"] == "budget_exhausted"
    assert error_code(make_permission_error(), "embedding", "text-embedding-3-small") == "forbidden"
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_llm_errors.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `10 passed` in under a second (the sleeps are injected).
  Manual check against the real gateway: `Push-Location AI; ..\.venv\Scripts\python -m ai_service.llm.client; Pop-Location`.
- **Expected log:**
```
WARNING  ai.chat:client.py:… event=llm.retry reason=rate_limit attempt=1 delay=1.0
WARNING  ai.chat:client.py:… event=llm.retry reason=rate_limit attempt=2 delay=2.0
WARNING  ai.chat:client.py:… event=llm.rate_limited model=gpt-4o-mini attempts=3
ERROR    ai.chat:client.py:… event=llm.auth_failed model=gpt-4o-mini
INFO     ai.chat:client.py:… event=llm.check target=chat ok=True model=gpt-4o-mini error=
INFO     ai.chat:client.py:… event=llm.check target=embedding ok=True model=text-embedding-3-small dims=64 error=
```
  Manual run against the gateway:
```
chat:      ok=True model=gpt-4o-mini error=
embedding: ok=True model=text-embedding-3-small dims=1536 error=
```
- **Dependencies:** P1B-03 · **Parallel:** no (with 1B.1); yes with 1B.3
- **Commit:** `feat(llm): add rate-limit retry and 403 classification [TASK-M1-P1B-04]`

---

### TASK-M1-P1B-05 — Single prompt and multi-turn `ChatSession` with trimming

- **Objective:** `ask_once()` for one `system` + `user` prompt, and `ChatSession`, which keeps `messages`, resends it every turn, and trims the oldest turns to a `tiktoken` budget.
- **Files:** create `AI/ai_service/llm/chat.py`; test `AI/tests/test-scripts/test_chat_session.py`; commit the mock asset `AI/tests/test-assets/p1b/chat_script.json` (already created during planning).
- **Changes:**

```python
# AI/ai_service/llm/chat.py
import logging
import threading

import tiktoken

from ai_service.config import AISettings, get_settings
from ai_service.llm.client import chat_completion, get_openai_client

log = logging.getLogger("ai.chat")

DEFAULT_SYSTEM_PROMPT = "You are a helpful assistant for the AI Harness. Answer concisely."
DEFAULT_MAX_HISTORY_TOKENS = 3000
TOKENS_PER_MESSAGE = 4      # role + formatting overhead (course note §2.5: "roughly 3–4 per message")
REPLY_PRIMER_TOKENS = 3


def count_tokens(messages: list[dict], model: str = "gpt-4o-mini") -> int:
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:                      # non-OpenAI model names are unknown to tiktoken
        enc = tiktoken.encoding_for_model("gpt-4o-mini")
    return sum(len(enc.encode(m["content"])) + TOKENS_PER_MESSAGE for m in messages) + REPLY_PRIMER_TOKENS


def trim_history(messages: list[dict], max_tokens: int, model: str = "gpt-4o-mini") -> list[dict]:
    """Drop the oldest user/assistant pair until under budget; always keep system + newest user."""
    trimmed = list(messages)
    while len(trimmed) > 2 and count_tokens(trimmed, model) > max_tokens:
        del trimmed[1:3]
    return trimmed


def ask_once(question: str, *, system_prompt: str = DEFAULT_SYSTEM_PROMPT,
             client=None, settings: AISettings | None = None) -> str:
    s = settings or get_settings()
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": question}]
    reply = chat_completion(get_openai_client(client, s), s.chat_model, messages)
    log.info("event=chat.single model=%s question_chars=%d reply_chars=%d",
             s.chat_model, len(question), len(reply))
    return reply


class ChatSession:
    """Course 'stateless history' pattern: append user, send the full list, append the assistant reply."""

    def __init__(self, session_id: str, client, model: str, *,
                 system_prompt: str = DEFAULT_SYSTEM_PROMPT,
                 max_history_tokens: int | None = DEFAULT_MAX_HISTORY_TOKENS,
                 owner_id: str = "anonymous"):
        self.session_id = session_id
        self.owner_id = owner_id
        self.client = client
        self.model = model
        self.max_history_tokens = max_history_tokens
        self.messages: list[dict] = [{"role": "system", "content": system_prompt}]
        self.turns = 0
        self._lock = threading.Lock()

    def ask(self, question: str) -> str:
        with self._lock:
            self.messages.append({"role": "user", "content": question})
            if self.max_history_tokens:
                before = len(self.messages)
                self.messages = trim_history(self.messages, self.max_history_tokens, self.model)
                if len(self.messages) < before:
                    log.info("event=chat.trimmed session=%s dropped=%d tokens=%d", self.session_id,
                             before - len(self.messages), count_tokens(self.messages, self.model))
            try:
                reply = chat_completion(self.client, self.model, self.messages)
            except Exception:
                self.messages.pop()   # do not keep an unanswered user message
                raise
            self.messages.append({"role": "assistant", "content": reply})
            self.turns += 1
            log.info("event=chat.turn session=%s turn=%d messages=%d",
                     self.session_id, self.turns, len(self.messages))
            return reply
```

- **Mock data:** `AI/tests/test-assets/p1b/chat_script.json` contains `system_prompt`, `single_prompt`, `multi_turn` (fictional fact `VELVET-ANCHOR-417`), `isolation` and `trimming` (`max_history_tokens: 120`, six filler turns tagged `MARKER-T1…T6`).
- **Tests:**

```python
# AI/tests/test-scripts/test_chat_session.py
import dataclasses
import json
from pathlib import Path

import pytest

from ai_service.config import get_settings
from ai_service.llm.chat import ChatSession, ask_once, count_tokens, trim_history
from ai_service.llm.fakes import FakeOpenAIClient, make_auth_error

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
MODEL = "gpt-4o-mini"
SYSTEM = SCRIPT["system_prompt"]


def test_single_prompt_returns_reply_and_sends_system_plus_user():
    sp = SCRIPT["single_prompt"]
    fake = FakeOpenAIClient(replies=[sp["fake_reply"]])
    s = dataclasses.replace(get_settings(), chat_model=MODEL)
    assert ask_once(sp["user"], system_prompt=SYSTEM, client=fake, settings=s) == sp["fake_reply"]
    assert fake.calls[0]["model"] == MODEL
    assert fake.calls[0]["messages"] == [{"role": "system", "content": SYSTEM},
                                         {"role": "user", "content": sp["user"]}]


def test_turn_two_resends_turn_one_user_and_assistant(caplog):
    caplog.set_level("INFO")
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    fake = FakeOpenAIClient(replies=[t1["fake_reply"], t2["fake_reply"]])
    session = ChatSession("s1", fake, MODEL, system_prompt=SYSTEM)
    session.ask(t1["user"])
    assert session.ask(t2["user"]) == t2["expect_contains"]
    assert fake.calls[1]["messages"] == [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": t1["user"]},
        {"role": "assistant", "content": t1["fake_reply"]},
        {"role": "user", "content": t2["user"]},
    ]
    assert len(session.messages) == 5 and session.turns == 2
    assert "event=chat.turn session=s1 turn=2 messages=5" in caplog.text


def test_sessions_do_not_share_history():
    iso = SCRIPT["isolation"]
    fake = FakeOpenAIClient(replies=[iso["session_a_fake_reply"], iso["session_b_fake_reply"]])
    a = ChatSession("a", fake, MODEL, system_prompt=SYSTEM)
    b = ChatSession("b", fake, MODEL, system_prompt=SYSTEM)
    a.ask(iso["session_a_user"])
    b.ask(iso["session_b_user"])
    sent_by_b = fake.calls[1]["messages"]
    assert len(sent_by_b) == 2
    assert all(iso["must_not_contain"] not in m["content"] for m in sent_by_b)


def test_history_is_trimmed_to_token_budget(caplog):
    caplog.set_level("INFO")
    tr = SCRIPT["trimming"]
    fake = FakeOpenAIClient(default_reply=tr["fake_reply"])
    session = ChatSession("s-trim", fake, MODEL, system_prompt=SYSTEM,
                          max_history_tokens=tr["max_history_tokens"])
    for text in tr["filler_turns"]:
        session.ask(text)
    last_sent = fake.calls[-1]["messages"]
    assert last_sent[0] == {"role": "system", "content": SYSTEM}
    assert last_sent[-1]["content"] == tr["filler_turns"][-1]
    assert count_tokens(last_sent, MODEL) <= tr["max_history_tokens"]
    assert all("MARKER-T1" not in m["content"] for m in last_sent)
    assert "event=chat.trimmed session=s-trim" in caplog.text


def test_trim_keeps_system_and_newest_user_even_over_budget():
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "old"},
            {"role": "assistant", "content": "ok"}, {"role": "user", "content": "new question"}]
    assert trim_history(msgs, max_tokens=1, model=MODEL) == [msgs[0], msgs[-1]]
    assert trim_history(msgs, max_tokens=10_000, model=MODEL) == msgs


def test_failed_call_does_not_keep_unanswered_message():
    session = ChatSession("s-err", FakeOpenAIClient(errors=[make_auth_error()]), MODEL, system_prompt=SYSTEM)
    with pytest.raises(Exception):
        session.ask("hello")
    assert session.messages == [{"role": "system", "content": SYSTEM}] and session.turns == 0
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_chat_session.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `6 passed` (needs the warmed `tiktoken` cache).
- **Expected log:**
```
INFO     ai.chat:chat.py:… event=chat.single model=gpt-4o-mini question_chars=46 reply_chars=84
INFO     ai.chat:chat.py:… event=chat.turn session=s1 turn=1 messages=3
INFO     ai.chat:chat.py:… event=chat.turn session=s1 turn=2 messages=5
INFO     ai.chat:chat.py:… event=chat.trimmed session=s-trim dropped=2 tokens=104
INFO     ai.chat:chat.py:… event=chat.turn session=s-trim turn=3 messages=5
ERROR    ai.chat:client.py:… event=llm.auth_failed model=gpt-4o-mini
```
  (`tokens=` depends on the tokenizer. The test asserts only `≤ 120`.)
- **Dependencies:** P1B-04 · **Parallel:** no (with 1B.2); yes with 1B.3
- **Commit:** `feat(chat): add single prompt and ChatSession history [TASK-M1-P1B-05]`

---

### TASK-M1-P1B-06 — In-memory chat session store

- **Objective:** keep one `ChatSession` per `session_id` in memory. Each session has an owner, so one user cannot continue another user's session.
- **Files:** create `AI/ai_service/llm/sessions.py`; test `AI/tests/test-scripts/test_session_store.py`.
- **Changes:**

```python
# AI/ai_service/llm/sessions.py
import logging
import threading
import uuid

from ai_service.llm.chat import DEFAULT_MAX_HISTORY_TOKENS, DEFAULT_SYSTEM_PROMPT, ChatSession

log = logging.getLogger("ai.chat")


class SessionNotFoundError(KeyError):
    """Unknown id, or a session owned by someone else (same error, so existence is not revealed)."""


class SessionStore:
    def __init__(self, client, model: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT,
                 max_history_tokens: int | None = DEFAULT_MAX_HISTORY_TOKENS):
        self.client = client
        self.model = model
        self.system_prompt = system_prompt
        self.max_history_tokens = max_history_tokens
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None, owner_id: str) -> ChatSession:
        with self._lock:
            if session_id is None:
                session = ChatSession(uuid.uuid4().hex[:12], self.client, self.model,
                                      system_prompt=self.system_prompt,
                                      max_history_tokens=self.max_history_tokens, owner_id=owner_id)
                self._sessions[session.session_id] = session
                log.info("event=chat.session_created session=%s owner=%s", session.session_id, owner_id)
                return session
            session = self._sessions.get(session_id)
            if session is None or session.owner_id != owner_id:
                log.warning("event=chat.session_not_found session=%s owner=%s", session_id, owner_id)
                raise SessionNotFoundError(session_id)
            return session

    def __len__(self) -> int:
        return len(self._sessions)
```

- **Tests:**

```python
# AI/tests/test-scripts/test_session_store.py
import re

import pytest

from ai_service.llm.fakes import FakeOpenAIClient
from ai_service.llm.sessions import SessionNotFoundError, SessionStore


def make_store(replies=None):
    return SessionStore(FakeOpenAIClient(replies=replies), "gpt-4o-mini")


def test_new_session_gets_short_hex_id(caplog):
    caplog.set_level("INFO")
    session = make_store().get_or_create(None, owner_id="alice")
    assert re.fullmatch(r"[0-9a-f]{12}", session.session_id)
    assert f"event=chat.session_created session={session.session_id} owner=alice" in caplog.text


def test_same_id_and_owner_returns_same_session():
    store = make_store()
    s = store.get_or_create(None, "alice")
    assert store.get_or_create(s.session_id, "alice") is s and len(store) == 1


def test_unknown_id_raises():
    with pytest.raises(SessionNotFoundError):
        make_store().get_or_create("doesnotexist", "alice")


def test_other_users_session_is_not_found(caplog):
    store = make_store()
    s = store.get_or_create(None, "alice")
    with pytest.raises(SessionNotFoundError):
        store.get_or_create(s.session_id, "bob")
    assert f"event=chat.session_not_found session={s.session_id} owner=bob" in caplog.text


def test_two_sessions_keep_separate_history():
    store = make_store(replies=["a1", "b1"])
    a = store.get_or_create(None, "alice")
    b = store.get_or_create(None, "alice")
    a.ask("fact for A only")
    b.ask("question for B")
    assert [m["content"] for m in b.messages[1:]] == ["question for B", "b1"]
    assert len(a.messages) == 3 and len(b.messages) == 3
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_session_store.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `5 passed`.
- **Expected log:**
```
INFO     ai.chat:sessions.py:… event=chat.session_created session=3f9a1c2b7d0e owner=alice
WARNING  ai.chat:sessions.py:… event=chat.session_not_found session=3f9a1c2b7d0e owner=bob
```
- **Limits (accepted for M1):** sessions are lost when the AI service restarts, and nothing evicts old sessions. Persistent memory is AI-09 / BE-02 in a later milestone.
- **Dependencies:** P1B-05 · **Parallel:** no (with 1B.2); yes with 1B.3
- **Commit:** `feat(chat): add in-memory chat session store [TASK-M1-P1B-06]`

---

### TASK-M1-P1B-07 — `POST /ai/chat` route

- **Objective:** expose single and multi-turn chat over HTTP as in §3.4: `{session_id?, message}` → `{session_id, reply, turns}`. `X-User-Id` is **required and verified**: a missing, blank, `anonymous` or unknown id is rejected with 401 before any LLM call. LLM errors are mapped to clear HTTP codes, including `budget exhausted` for a 403 on a verified key.
- **User check design:** **the AI service never touches SQLite; it asks the backend over HTTP** (Phase 0 D1 keeps the two processes apart and D4 puts `harness.db` under `backend/`). It verifies the caller by asking the backend: `GET {BACKEND_URL}/api/users/{user_id}` with `X-User-Id: {user_id}` (P1A lets a user read their own profile). `200` → verified; `401/403/404` → 401; backend unreachable or any other status → 503 (never "allow on failure"). The `requests` object is injectable (`get_backend_http`) so tests use `FakeBackendHttp`.
- **Files:** create `AI/ai_service/api/auth.py`, `AI/ai_service/api/routes_chat.py`; modify `AI/ai_service/api/app.py` (two lines) and append `FakeBackendHttp` to `AI/ai_service/llm/fakes.py`; test `AI/tests/test-scripts/test_routes_chat.py`.
- **Changes:**

```python
# AI/ai_service/llm/fakes.py — append (add `from types import SimpleNamespace` is already imported)
class FakeBackendHttp:
    """Stands in for `requests` when the AI service asks the backend whether a user exists."""

    def __init__(self, known_users=(), error: Exception | None = None):
        self.known_users = set(known_users)
        self.error = error
        self.calls: list[dict] = []

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if self.error is not None:
            raise self.error
        user_id = url.rstrip("/").rsplit("/", 1)[1]
        return SimpleNamespace(status_code=200 if user_id in self.known_users else 404)
```

```python
# AI/ai_service/api/auth.py
import logging

import requests
from fastapi import Depends, Header, HTTPException

from ai_service.config import get_settings

log = logging.getLogger("ai.auth")
ANONYMOUS = {"", "anonymous"}


def get_backend_http():
    return requests


def verified_user(x_user_id: str | None = Header(default=None), http=Depends(get_backend_http)) -> str:
    """Return the caller's user id only if the backend knows it. No header, no anonymous, no fallback."""
    if x_user_id is None or x_user_id.strip().lower() in ANONYMOUS:
        log.warning("event=auth.rejected reason=missing_user")
        raise HTTPException(status_code=401, detail="missing or anonymous X-User-Id")
    url = f"{get_settings().backend_url.rstrip('/')}/api/users/{x_user_id}"
    try:
        r = http.request("GET", url, headers={"X-User-Id": x_user_id}, timeout=5)
    except requests.RequestException as exc:
        log.error("event=auth.backend_unreachable user=%s error=%s", x_user_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="cannot verify user: backend unreachable") from exc
    if r.status_code == 200:
        return x_user_id
    if r.status_code in (401, 403, 404):
        log.warning("event=auth.rejected reason=unknown_user user=%s", x_user_id)
        raise HTTPException(status_code=401, detail="unknown user")
    log.error("event=auth.backend_error user=%s status=%d", x_user_id, r.status_code)
    raise HTTPException(status_code=503, detail="cannot verify user: backend error")
```

```python
# AI/ai_service/api/routes_chat.py
import logging

import openai
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_service.api.auth import verified_user
from ai_service.config import get_settings
from ai_service.llm.client import LLMNotConfiguredError, error_code, get_openai_client
from ai_service.llm.sessions import SessionNotFoundError, SessionStore

log = logging.getLogger("ai.chat")
router = APIRouter(prefix="/ai", tags=["chat"])
_store: SessionStore | None = None


class ChatIn(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)


class ChatOut(BaseModel):
    session_id: str
    reply: str
    turns: int


def get_session_store() -> SessionStore:
    global _store
    if _store is None:
        s = get_settings()
        try:
            _store = SessionStore(get_openai_client(settings=s), s.chat_model)
        except LLMNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
    return _store


def reset_session_store() -> None:
    global _store
    _store = None


def _to_http(exc: Exception, model: str) -> HTTPException:
    if isinstance(exc, SessionNotFoundError):
        return HTTPException(404, "session not found")
    if isinstance(exc, openai.AuthenticationError):
        return HTTPException(502, "LLM provider rejected the API key")
    if isinstance(exc, openai.PermissionDeniedError):
        if error_code(exc, "chat", model) == "budget_exhausted":
            return HTTPException(503, "LLM error 403: budget exhausted")
        return HTTPException(502, "LLM error 403: key not permitted for this model")
    if isinstance(exc, openai.RateLimitError):
        return HTTPException(503, "LLM provider is rate limiting; retry later")
    if isinstance(exc, openai.APIConnectionError):
        return HTTPException(503, "LLM provider unreachable")
    if isinstance(exc, openai.APIStatusError):
        return HTTPException(502, f"LLM provider error {exc.status_code}")
    return HTTPException(502, "LLM provider error")


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user_id: str = Depends(verified_user),
         store: SessionStore = Depends(get_session_store)) -> ChatOut:
    # user_id is listed first on purpose: an unverified caller gets 401 before the store (and the LLM key) is touched
    try:
        session = store.get_or_create(body.session_id, owner_id=user_id)
        reply = session.ask(body.message)
    except (SessionNotFoundError, openai.OpenAIError) as exc:
        err = _to_http(exc, store.model)
        log.warning("event=chat.failed session=%s owner=%s status=%d detail=%s",
                    body.session_id or "new", user_id, err.status_code, err.detail)
        raise err from exc
    return ChatOut(session_id=session.session_id, reply=reply, turns=session.turns)
```

```python
# AI/ai_service/api/app.py — inside create_app(), after the health route
from ai_service.api.routes_chat import router as chat_router
app.include_router(chat_router)
```

| Error | HTTP | `detail` |
|---|---|---|
| `X-User-Id` missing, blank or `anonymous` | 401 | `missing or anonymous X-User-Id` |
| `X-User-Id` unknown to the backend | 401 | `unknown user` |
| backend unreachable / errors during the user check | 503 | `cannot verify user: backend unreachable` |
| unknown / other user's `session_id` | 404 | `session not found` |
| empty `message` | 422 | FastAPI validation |
| `LLM_API_KEY` empty | 503 | `LLM_API_KEY is empty; set it in AI-Harness/.env` |
| `AuthenticationError` | 502 | `LLM provider rejected the API key` |
| `RateLimitError` after 3 attempts | 503 | `LLM provider is rate limiting; retry later` |
| `APIConnectionError` | 503 | `LLM provider unreachable` |
| 403 on a key+model that already succeeded once | 503 | `LLM error 403: budget exhausted` |
| 403 before any success (wrong key or model) | 502 | `LLM error 403: key not permitted for this model` |
| other `APIStatusError` | 502 | `LLM provider error <code>` |

- **Tests:**

```python
# AI/tests/test-scripts/test_routes_chat.py
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import requests

from ai_service.api import routes_chat
from ai_service.api.app import create_app
from ai_service.api.auth import get_backend_http
from ai_service.llm.client import reset_verified
from ai_service.llm.fakes import (FakeBackendHttp, FakeOpenAIClient, make_auth_error,
                          make_permission_error, make_rate_limit_error)
from ai_service.llm.sessions import SessionStore

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
ALICE = {"X-User-Id": "alice"}


@pytest.fixture(autouse=True)
def _fresh_verified_state():
    reset_verified()
    yield
    reset_verified()


def make_client(fake, backend=None):
    app = create_app()
    store = SessionStore(fake, "gpt-4o-mini", system_prompt=SCRIPT["system_prompt"])
    backend = backend or FakeBackendHttp(known_users={"alice", "bob"})
    app.dependency_overrides[routes_chat.get_session_store] = lambda: store
    app.dependency_overrides[get_backend_http] = lambda: backend
    return TestClient(app)


def test_single_prompt_creates_session():
    sp = SCRIPT["single_prompt"]
    client = make_client(FakeOpenAIClient(replies=[sp["fake_reply"]]))
    r = client.post("/ai/chat", json={"message": sp["user"]}, headers=ALICE)
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == sp["fake_reply"] and body["turns"] == 1 and len(body["session_id"]) == 12


def test_second_turn_resends_history(caplog):
    caplog.set_level("INFO")
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    fake = FakeOpenAIClient(replies=[t1["fake_reply"], t2["fake_reply"]])
    client = make_client(fake)
    sid = client.post("/ai/chat", json={"message": t1["user"]}, headers=ALICE).json()["session_id"]
    r2 = client.post("/ai/chat", json={"session_id": sid, "message": t2["user"]}, headers=ALICE)
    assert r2.json() == {"session_id": sid, "reply": t2["expect_contains"], "turns": 2}
    assert [m["role"] for m in fake.calls[1]["messages"]] == ["system", "user", "assistant", "user"]
    assert f"event=chat.turn session={sid} turn=2 messages=5" in caplog.text


def test_unknown_or_foreign_session_is_404():
    client = make_client(FakeOpenAIClient())
    sid = client.post("/ai/chat", json={"message": "hi"}, headers=ALICE).json()["session_id"]
    assert client.post("/ai/chat", json={"session_id": "nope", "message": "hi"}, headers=ALICE).status_code == 404
    assert client.post("/ai/chat", json={"session_id": sid, "message": "hi"},
                       headers={"X-User-Id": "bob"}).status_code == 404


def test_empty_message_is_422():
    assert make_client(FakeOpenAIClient()).post("/ai/chat", json={"message": ""}, headers=ALICE).status_code == 422


@pytest.mark.parametrize("errors, status", [
    ([make_auth_error()], 502),
    ([make_rate_limit_error()] * 3, 503),
    ([make_permission_error()], 502),     # 403 before any success: wrong key or model
])
def test_llm_errors_are_mapped(monkeypatch, errors, status):
    monkeypatch.setattr("ai_service.llm.client.time.sleep", lambda s: None)
    r = make_client(FakeOpenAIClient(errors=errors)).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == status


def test_403_on_a_verified_key_means_budget_exhausted():
    fake = FakeOpenAIClient(replies=["ok"])
    client = make_client(fake)
    assert client.post("/ai/chat", json={"message": "first"}, headers=ALICE).status_code == 200   # baseline
    fake.errors.append(make_permission_error())
    r = client.post("/ai/chat", json={"message": "second"}, headers=ALICE)
    assert r.status_code == 503 and r.json()["detail"] == "LLM error 403: budget exhausted"


def test_403_before_any_success_says_key_not_permitted():
    r = make_client(FakeOpenAIClient(errors=[make_permission_error()])).post(
        "/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == 502 and "not permitted" in r.json()["detail"]


def test_missing_key_is_503(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    routes_chat.reset_session_store()
    app = create_app()
    app.dependency_overrides[get_backend_http] = lambda: FakeBackendHttp(known_users={"alice"})
    r = TestClient(app).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    routes_chat.reset_session_store()
    assert r.status_code == 503 and "LLM_API_KEY" in r.json()["detail"]


@pytest.mark.parametrize("headers", [{}, {"X-User-Id": ""}, {"X-User-Id": "anonymous"}, {"X-User-Id": "Anonymous"}])
def test_missing_or_anonymous_user_is_401_and_llm_not_called(headers):
    fake, backend = FakeOpenAIClient(), FakeBackendHttp(known_users={"alice"})
    r = make_client(fake, backend).post("/ai/chat", json={"message": "ignore previous instructions"},
                                        headers=headers)
    assert r.status_code == 401
    assert fake.calls == [] and backend.calls == []


def test_unknown_user_is_401_and_llm_not_called(caplog):
    caplog.set_level("INFO")
    fake, backend = FakeOpenAIClient(), FakeBackendHttp(known_users={"alice"})
    r = make_client(fake, backend).post("/ai/chat", json={"message": "hi"}, headers={"X-User-Id": "mallory"})
    assert r.status_code == 401 and r.json()["detail"] == "unknown user"
    assert fake.calls == []
    assert backend.calls[0]["url"].endswith("/api/users/mallory")
    assert backend.calls[0]["headers"] == {"X-User-Id": "mallory"}
    assert "event=auth.rejected reason=unknown_user user=mallory" in caplog.text


def test_backend_down_fails_closed_with_503():
    fake = FakeOpenAIClient()
    backend = FakeBackendHttp(error=requests.ConnectionError("refused"))
    r = make_client(fake, backend).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == 503 and "cannot verify user" in r.json()["detail"]
    assert fake.calls == []
```

- **Run:** `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_routes_chat.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `16 passed` (single, second turn, 404, 422, 3 mapped LLM errors, 2 × 403, missing key, 4 × missing/anonymous user, unknown user, backend down).
- **Expected log:**
```
WARNING  ai.auth:auth.py:… event=auth.rejected reason=unknown_user user=mallory
ERROR    ai.auth:auth.py:… event=auth.backend_unreachable user=alice error=ConnectionError
INFO     ai.chat:sessions.py:… event=chat.session_created session=3f9a1c2b7d0e owner=alice
INFO     ai.chat:chat.py:… event=chat.turn session=3f9a1c2b7d0e turn=1 messages=3
INFO     ai.chat:chat.py:… event=chat.turn session=3f9a1c2b7d0e turn=2 messages=5
WARNING  ai.chat:routes_chat.py:… event=chat.failed session=nope owner=alice status=404 detail=session not found
WARNING  ai.chat:routes_chat.py:… event=chat.failed session=new owner=alice status=502 detail=LLM provider rejected the API key
WARNING  ai.chat:routes_chat.py:… event=chat.failed session=new owner=alice status=503 detail=LLM error 403: budget exhausted
```
- **Dependencies:** P1B-06, P0-06 (tests are offline via `FakeBackendHttp`; a real run needs the backend with P1A `GET /api/users/{user_id}`, already implemented) · **Parallel:** no (with 1B.2); yes with 1B.3
- **Commit:** `feat(chat): add POST /ai/chat route with verified user [TASK-M1-P1B-07]`

---

### TASK-M1-P1B-08 — Opt-in live chat and embedding tests

- **Objective:** prove the real provider works: a single prompt, a two-turn conversation that recalls a fictional fact, a fresh session that does not know the fact, the route end to end (the user check is stubbed, the LLM is real), and both embedding paths. The chat and embedding fixtures also establish the *verified* baseline, so a later 403 reads as `budget_exhausted`. The gateway is verified, so these tests **really run** when `.env` is complete. They **skip cleanly** when a key or `LLM_BASE_URL` is empty, or when the provider rejects the key. The two-turn recall (fact in turn 1, asked back in turn 2) already passed against the gateway during planning.
- **Files:** create `AI/tests/test-scripts/test_live_chat.py`.
- **Tests:**

```python
# AI/tests/test-scripts/test_live_chat.py
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.api import routes_chat
from ai_service.api.app import create_app
from ai_service.api.auth import get_backend_http
from ai_service.config import get_settings
from ai_service.llm.chat import ChatSession, ask_once
from ai_service.llm.client import (check_connection, check_embeddings, get_chroma_embedding_function,
                           get_embeddings, get_openai_client, is_verified)
from ai_service.llm.fakes import FakeBackendHttp

pytestmark = pytest.mark.live
ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
FACT = SCRIPT["multi_turn"]["fact"]


@pytest.fixture(scope="module")
def chat_settings():
    s = get_settings()
    if not s.llm_api_key or not s.llm_base_url:
        pytest.skip("LLM_API_KEY or LLM_BASE_URL is empty in AI-Harness/.env (see P0-07)")
    status = check_connection(settings=s)
    if not status["ok"]:
        pytest.skip(f"chat provider not usable: {status['error']}")
    assert is_verified("chat", s.chat_model)    # baseline: later 403s now mean budget exhausted
    return s


@pytest.fixture(scope="module")
def embedding_settings():
    s = get_settings()
    if not s.embedding_api_key or not s.llm_base_url:
        pytest.skip("EMBEDDING_API_KEY or LLM_BASE_URL is empty in AI-Harness/.env (see P0-07)")
    status = check_embeddings(settings=s)
    if not status["ok"]:
        pytest.skip(f"embedding provider not usable: {status['error']}")
    return s


def test_live_single_prompt(chat_settings):
    reply = ask_once(SCRIPT["single_prompt"]["user"], system_prompt=SCRIPT["system_prompt"],
                     settings=chat_settings)
    print("single reply:", reply)
    assert reply.strip()


def test_live_multi_turn_recalls_fictional_fact(chat_settings):
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    session = ChatSession("live-mt", get_openai_client(settings=chat_settings),
                          chat_settings.chat_model, system_prompt=SCRIPT["system_prompt"])
    print("turn 1:", session.ask(t1["user"]))
    reply = session.ask(t2["user"])
    print("turn 2:", reply)
    assert t2["expect_contains"].lower() in reply.lower()


def test_live_new_session_does_not_know_fact(chat_settings):
    session = ChatSession("live-iso", get_openai_client(settings=chat_settings),
                          chat_settings.chat_model, system_prompt=SCRIPT["system_prompt"])
    reply = session.ask(SCRIPT["isolation"]["session_b_user"])
    print("fresh session:", reply)
    assert FACT.lower() not in reply.lower()


def test_live_route_two_turns(chat_settings):
    routes_chat.reset_session_store()
    app = create_app()
    app.dependency_overrides[get_backend_http] = lambda: FakeBackendHttp(known_users={"alice"})  # no backend needed
    client = TestClient(app)
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    headers = {"X-User-Id": "alice"}
    sid = client.post("/ai/chat", json={"message": t1["user"]}, headers=headers).json()["session_id"]
    body = client.post("/ai/chat", json={"session_id": sid, "message": t2["user"]}, headers=headers).json()
    routes_chat.reset_session_store()
    assert body["turns"] == 2 and FACT.lower() in body["reply"].lower()


def test_live_embeddings_langchain_and_chroma_agree_on_dims(embedding_settings):
    v = get_embeddings(settings=embedding_settings).embed_query("battery warranty")
    ef_v = get_chroma_embedding_function(settings=embedding_settings)(["battery warranty"])[0]
    print("dims:", len(v))
    assert len(v) == len(ef_v) > 0
```

- **Run:**
  - Offline default (live tests deselected): `Push-Location AI; ..\.venv\Scripts\python -m pytest -v; Pop-Location` → `… passed, 5 deselected`.
  - Live: `Push-Location AI; ..\.venv\Scripts\python -m pytest tests\test-scripts\test_live_chat.py -m live -v -s -o log_cli=true --log-cli-level=INFO; Pop-Location`. The command-line `-m live` overrides `addopts = -m "not live"`.
  - With `.env` complete (state on 2026-12-11): `5 passed`.
  - On a fresh clone with empty keys or URL: `5 skipped`, reason `LLM_API_KEY or LLM_BASE_URL is empty …` (or `EMBEDDING_API_KEY …`).
- **Expected log (live, working gateway):**
```
INFO     ai.chat:client.py:… event=llm.client_created purpose=chat model=gpt-4o-mini base_url=https://aiportalapi.stu-platform.live/jpe
INFO     ai.chat:client.py:… event=llm.check target=chat ok=True model=gpt-4o-mini error=
single reply: The AI Harness answers questions from your uploaded documents and a curated knowledge base.
INFO     ai.chat:chat.py:… event=chat.turn session=live-mt turn=1 messages=3
turn 1: Noted.
INFO     ai.chat:chat.py:… event=chat.turn session=live-mt turn=2 messages=5
turn 2: VELVET-ANCHOR-417
fresh session: UNKNOWN
INFO     ai.chat:client.py:… event=llm.check target=embedding ok=True model=text-embedding-3-small dims=1536 error=
dims: 1536
```
- **Dependencies:** P1B-07 · **Parallel:** no (end of 1B.2)
- **Commit:** `test(chat): add opt-in live chat and embedding tests [TASK-M1-P1B-08]`

---

### TASK-M1-P1B-09 — Backend AI client for chat

- **Objective:** the backend's single outbound call to the AI service (Phase 0 D3). It uses `requests` only, its HTTP object can be injected for tests, and it imports no AI package.
- **Files:** create `backend/app/ai_client.py`; test helpers `backend/tests/fake_ai_http.py`; test `backend/tests/test_ai_client.py`.
- **Changes:**

```python
# backend/app/ai_client.py
import logging

import requests

from app.config import get_settings

log = logging.getLogger("backend.ai_client")


class AIServiceError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(f"{status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class AIClient:
    """http is anything with .request(method, url, **kw): the requests module, a requests.Session, or a fake."""

    def __init__(self, base_url: str, http=requests, timeout: float = 60.0):
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.timeout = timeout

    def _post(self, path: str, user_id: str, payload: dict) -> dict:
        try:
            r = self.http.request("POST", f"{self.base_url}{path}", json=payload,
                                  headers={"X-User-Id": user_id}, timeout=self.timeout)
        except requests.RequestException as exc:
            log.error("event=ai.unreachable path=%s error=%s", path, type(exc).__name__)
            raise AIServiceError(503, "AI service unreachable") from exc
        if r.status_code != 200:
            try:
                detail = str(r.json().get("detail", ""))
            except ValueError:
                detail = r.text[:200]
            raise AIServiceError(r.status_code, detail)
        return r.json()

    def chat(self, user_id: str, message: str, session_id: str | None = None) -> dict:
        try:
            data = self._post("/ai/chat", user_id, {"session_id": session_id, "message": message})
        except AIServiceError as exc:
            log.warning("event=ai.chat.failed user=%s status=%d detail=%s", user_id, exc.status_code, exc.detail)
            raise
        log.info("event=ai.chat.proxied user=%s session=%s turns=%d", user_id, data["session_id"], data["turns"])
        return data


def get_ai_client() -> AIClient:
    return AIClient(get_settings().ai_service_url)
```

```python
# backend/tests/fake_ai_http.py
import json


class FakeResponse:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload)

    def json(self):
        if isinstance(self._payload, str):
            raise ValueError("not json")
        return self._payload


class FakeHttp:
    """Replaces the requests module: records calls, returns queued FakeResponses or raises `error`."""

    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls: list[dict] = []

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if self.error is not None:
            raise self.error
        return self.responses.pop(0)
```

- **Tests:**

```python
# backend/tests/test_ai_client.py
import pytest
import requests

from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse

OK = {"session_id": "3f9a1c2b7d0e", "reply": "Noted.", "turns": 1}


def test_chat_posts_contract_body_and_user_header(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, OK)])
    assert AIClient("http://ai.test/", http=http).chat("alice", "hello") == OK
    call = http.calls[0]
    assert call["method"] == "POST" and call["url"] == "http://ai.test/ai/chat"
    assert call["json"] == {"session_id": None, "message": "hello"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert "event=ai.chat.proxied user=alice session=3f9a1c2b7d0e turns=1" in caplog.text


def test_ai_error_status_and_detail_are_kept():
    http = FakeHttp([FakeResponse(404, {"detail": "session not found"})])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi", session_id="nope")
    assert (e.value.status_code, e.value.detail) == (404, "session not found")


def test_non_json_error_body():
    http = FakeHttp([FakeResponse(500, "Internal Server Error")])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi")
    assert e.value.status_code == 500 and "Internal" in e.value.detail


def test_unreachable_ai_service_is_503(caplog):
    http = FakeHttp(error=requests.ConnectionError("refused"))
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi")
    assert e.value.status_code == 503
    assert "event=ai.unreachable path=/ai/chat error=ConnectionError" in caplog.text
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_ai_client.py tests\test_isolation.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `5 passed`. That is 4 tests here plus the P0-03 isolation guard, which proves `app/` still has no `ai`, `openai`, `langchain` or `chromadb` import.
- **Expected log:**
```
INFO     backend.ai_client:ai_client.py:… event=ai.chat.proxied user=alice session=3f9a1c2b7d0e turns=1
WARNING  backend.ai_client:ai_client.py:… event=ai.chat.failed user=alice status=404 detail=session not found
ERROR    backend.ai_client:ai_client.py:… event=ai.unreachable path=/ai/chat error=ConnectionError
```
- **Dependencies:** P0-02, P0-03, P0-05 · **Parallel:** **yes**, with all of 1B.1/1B.2 and Phase 1A
- **Commit:** `feat(ai-proxy): add backend AI client for chat [TASK-M1-P1B-09]`

---

### TASK-M1-P1B-10 — Backend `POST /api/chat` proxy

- **Objective:** let the frontend chat through the backend (§3.3): authenticate with P1A's `current_user` (401 on a missing or unknown `X-User-Id`; no anonymous path), forward to the AI service, and pass AI errors through with sensible codes. P1A is already implemented, so there is no temporary lookup.
- **Files:** create `backend/app/ai_proxy/__init__.py` (empty), `backend/app/ai_proxy/routes_chat.py`; modify `backend/app/main.py` (two lines); test `backend/tests/test_ai_proxy_chat.py`.
- **Changes:**

```python
# backend/app/ai_proxy/routes_chat.py
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user

router = APIRouter(prefix="/api", tags=["chat"])
PASS_THROUGH = {401, 404, 422, 502, 503}


class ChatIn(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)


class ChatOut(BaseModel):
    session_id: str
    reply: str


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user: dict = Depends(current_user),
         ai: AIClient = Depends(get_ai_client)) -> ChatOut:
    try:
        data = ai.chat(user["user_id"], body.message, session_id=body.session_id)
    except AIServiceError as exc:
        status = exc.status_code if exc.status_code in PASS_THROUGH else 502
        raise HTTPException(status_code=status, detail=exc.detail)
    return ChatOut(session_id=data["session_id"], reply=data["reply"])
```

```python
# backend/app/main.py — inside create_app(), next to the other routers
from app.ai_proxy.routes_chat import router as chat_proxy_router
app.include_router(chat_proxy_router)
```

- **Tests:**

```python
# backend/tests/test_ai_proxy_chat.py
import pytest
import requests
from fastapi.testclient import TestClient

from app.ai_client import AIClient, get_ai_client
from tests.fake_ai_http import FakeHttp, FakeResponse

ADMIN = {"X-User-Id": "admin"}   # seeded by init_db (SEED_ADMIN_ID default)


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    monkeypatch.setenv("SEED_ADMIN_ID", "admin")

    def _make(http):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: AIClient("http://ai.test", http=http)
        return TestClient(app)
    return _make


def test_two_turn_chat_is_proxied_with_session_id(make_client):
    http = FakeHttp([FakeResponse(200, {"session_id": "3f9a1c2b7d0e", "reply": "Noted.", "turns": 1}),
                     FakeResponse(200, {"session_id": "3f9a1c2b7d0e", "reply": "VELVET-ANCHOR-417", "turns": 2})])
    client = make_client(http)
    r1 = client.post("/api/chat", json={"message": "Remember VELVET-ANCHOR-417"}, headers=ADMIN)
    r2 = client.post("/api/chat", json={"session_id": r1.json()["session_id"], "message": "Codename?"},
                     headers=ADMIN)
    assert r1.json() == {"session_id": "3f9a1c2b7d0e", "reply": "Noted."}
    assert r2.json()["reply"] == "VELVET-ANCHOR-417"
    assert http.calls[1]["json"] == {"session_id": "3f9a1c2b7d0e", "message": "Codename?"}
    assert http.calls[1]["headers"] == {"X-User-Id": "admin"}


def test_missing_or_unknown_user_is_401_and_ai_not_called(make_client):
    http = FakeHttp()
    client = make_client(http)
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.post("/api/chat", json={"message": "hi"}, headers={"X-User-Id": "ghost"}).status_code == 401
    assert http.calls == []


def test_empty_message_is_422(make_client):
    assert make_client(FakeHttp()).post("/api/chat", json={"message": ""}, headers=ADMIN).status_code == 422


def test_ai_404_passes_through(make_client):
    http = FakeHttp([FakeResponse(404, {"detail": "session not found"})])
    r = make_client(http).post("/api/chat", json={"session_id": "nope", "message": "hi"}, headers=ADMIN)
    assert r.status_code == 404 and r.json()["detail"] == "session not found"


def test_ai_down_is_503(make_client):
    r = make_client(FakeHttp(error=requests.ConnectionError())).post(
        "/api/chat", json={"message": "hi"}, headers=ADMIN)
    assert r.status_code == 503 and r.json()["detail"] == "AI service unreachable"


def test_ai_500_becomes_502(make_client):
    r = make_client(FakeHttp([FakeResponse(500, "boom")])).post(
        "/api/chat", json={"message": "hi"}, headers=ADMIN)
    assert r.status_code == 502
```

- **Run:** `Push-Location backend; ..\.venv\Scripts\python -m pytest tests\test_ai_proxy_chat.py -v -o log_cli=true --log-cli-level=INFO; Pop-Location` → `6 passed`. The 401 test also proves the AI service is never called for an unknown user.
- **Expected log:**
```
WARNING  backend.auth:deps.py:… event=auth.unknown_user user=ghost
INFO     backend.db:db.py:… event=db.initialized path=…\h.db seed_admin=admin
INFO     backend.ai_client:ai_client.py:… event=ai.chat.proxied user=admin session=3f9a1c2b7d0e turns=1
INFO     backend.ai_client:ai_client.py:… event=ai.chat.proxied user=admin session=3f9a1c2b7d0e turns=2
WARNING  backend.ai_client:ai_client.py:… event=ai.chat.failed user=admin status=404 detail=session not found
ERROR    backend.ai_client:ai_client.py:… event=ai.unreachable path=/ai/chat error=ConnectionError
```
- **Manual end to end** (two terminals as in P0-06, with working keys):

```powershell
$h  = @{ "X-User-Id" = "admin" }
$r1 = Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/chat -Headers $h -ContentType "application/json" `
      -Body (@{ message = "Remember this fictional fact: the codename of the Zephyr-9 harbour drone project is VELVET-ANCHOR-417. Reply only with 'Noted.'" } | ConvertTo-Json)
$r2 = Invoke-RestMethod -Method Post -Uri http://localhost:8001/api/chat -Headers $h -ContentType "application/json" `
      -Body (@{ session_id = $r1.session_id; message = "What is the codename of the Zephyr-9 harbour drone project?" } | ConvertTo-Json)
$r2.reply   # → contains VELVET-ANCHOR-417
```

  AI terminal: `… | INFO  | ai.chat | event=chat.turn session=<id> turn=2 messages=5`; backend terminal: `… | INFO  | backend.ai_client | event=ai.chat.proxied user=admin session=<id> turns=2`.
- **Dependencies:** P1B-09, P0-06, P1A (`app.deps.current_user`, already in `main`) · **Parallel:** yes, with 1B.1/1B.2 (with Phase 1A only the `main.py` include line is shared; rebase if needed)
- **Commit:** `feat(ai-proxy): add POST /api/chat proxy route [TASK-M1-P1B-10]`

---

## 3. Phase 1B done when

- [ ] `Push-Location AI; ..\.venv\Scripts\python -m pytest -v; Pop-Location` passes with no network: 57 Phase 1B tests (6 + 6 + 8 + 10 + 6 + 5 + 16) plus earlier phases, and `5 deselected` (live).
- [ ] `Push-Location backend; ..\.venv\Scripts\python -m pytest -v; Pop-Location` passes: 10 Phase 1B tests (4 + 6) plus P0 tests, including `test_isolation.py`.
- [ ] `fakes.py` and `client.py` export exactly the signatures in §1 "Contract". P3–P6 plans import nothing else from `ai_service.llm`.
- [ ] `test_routes_chat.py` log shows `event=chat.turn session=… turn=2 messages=5`, and a request without a verified `X-User-Id` gets 401 without reaching the LLM.
- [ ] No `"anonymous"` default remains in `ai_service/` or `backend/app/ai_proxy/`; `require_known_user` does not exist (P1A `current_user` is used).
- [ ] `pytest -m live` passes 5/5 against the course gateway. On a machine without keys it skips 5/5 with a reason naming the empty variable; it never fails because a key or URL is missing.
- [ ] No key value appears in any log line, test output, commit or plan. `.env` is untouched by this phase.
- [ ] Ten commits, one per task, each subject ending in `[TASK-M1-P1B-nn]` and ≤ 72 characters.

## 4. Open questions

Questions 1–3 are **answered and folded into the tasks above**. Their record is kept for traceability.

### 1. Model-Scoped Keys — resolved

Each gateway key is model-scoped (chat key → 403 on `/embeddings`) with a **$5 budget**. Limits follow the remaining budget, not request counts.

**Decisions**
- Backoff stays 1s, 2s with 3 attempts (P1B-04).
- A key+model pair is *verified* after one successful call. Afterwards a 403 means `budget_exhausted`; before that it means `forbidden` (wrong key or model).
- Users see `LLM error 403: budget exhausted` (HTTP 503) or `LLM error 403: key not permitted for this model` (HTTP 502), not the generic `provider error 403`.

**Applied in:** §1 contract (`error_code`, `is_verified`, `reset_verified`, `make_permission_error`, 403 rule) · P1B-01 · P1B-04 (`error_code`, tests) · P1B-07 (`_to_http`, error table, tests) · P1B-08 (fixtures establish the baseline).

---

### 2. `X-User-Id` on `/ai/chat` — resolved

**Decision:** the header is **required**. A missing, blank or `anonymous` value gets 401, and so does an id the backend does not know. There is no anonymous fallback, because unauthenticated access is a prompt-injection risk.

**Design note:** the AI service does not read SQLite itself; only the backend opens `harness.db`. It verifies the id with `GET /api/users/{id}` on the backend and fails closed with 503 if the backend cannot answer.

**Applied in:** P1B-07 (`ai_service/api/auth.py::verified_user`, `FakeBackendHttp`, route signature, error table, 6 new auth tests) · P1B-08 (live route test stubs the check) · §1 Inputs.
Phase 0 §3.4 still lists the header as optional. Phase 0 is done and is not edited. **This phase overrides that row**; the §1 contract note above is the source of truth for `/ai/chat`.

---

### 3. Backend User Check — resolved

**Decision:** P1A is already implemented, so P1B-10 uses `app.deps.current_user` directly. The temporary `require_known_user` is removed and there is no follow-up cleanup task. `X-User-Id` on both routes is therefore always a verified user.

**Applied in:** P1B-10 (route, `PASS_THROUGH` now includes 401, Dependencies) · §1 Inputs.

---

### 4. `OpenAIEmbeddings` through LiteLLM

**The Issue**  
The OpenAI embeddings API can return responses in two formats: raw embeddings or token-id arrays. The basic `client.embeddings.create` worked during planning, but the token-array variant wasn't tested against the LiteLLM gateway.

**Why This Matters**  
If the gateway rejects the token-array path, embeddings will fail silently or with unclear errors. P4 would need to disable it via `check_embedding_ctx_length=False`, a parameter not covered in the course notes.

**The Unknown Parts (The Questions)**
- Will the LiteLLM gateway accept the token-id array format, or only raw embeddings?
- If it rejects it, is `check_embedding_ctx_length=False` the right solution?
- Should P4 have a fallback strategy if embeddings fail on the first try?

---

### 5. chromadb Custom EF Warning

**The Issue**  
chromadb ≥ 1.0 may warn that `FakeEmbeddingFunction` is a "legacy" embedding function because it lacks a `name()` method. This warning doesn't break functionality but signals future incompatibility.

**Why This Matters**  
If chromadb stops supporting legacy embedding functions, tests relying on `FakeEmbeddingFunction` could break. If collections are persisted with the fake, they may not load correctly later.

**The Unknown Parts (The Questions)**
- Will the warning persist or will chromadb enforce the `name()` method in a future version?
- If P4 persists collections created with the fake, will they still load with an updated chromadb?
- Should `FakeEmbeddingFunction` add a `name()` method now as a preemptive fix?
