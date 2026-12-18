"""Offline test doubles for the LLM layer. Used by tests in every phase, never by production code."""
import copy
import hashlib
import math
import re
from types import SimpleNamespace

import httpx
import openai
from chromadb import Documents, EmbeddingFunction
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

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
        # 1. Record the call (deep copy!)
        self.calls.append({"model": model, "messages": copy.deepcopy(messages), "kwargs": kwargs})
        # 2. If errors queued, raise the first one
        if self.errors:
            raise self.errors.pop(0)        
        # 3. Return a scripted reply (or default)
        content = self.replies.pop(0) if self.replies else self.default_reply   
        # 4. Package as a real OpenAI response
        message = SimpleNamespace(role="assistant", content=content)
        return SimpleNamespace(
            model=model,
            choices=[SimpleNamespace(index=0, message=message, finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=0, completion_tokens=0, total_tokens=0),
        )

    def _create_embedding(self, model, input, **kwargs):
        # 1. Normalize input (string → list of strings)
        texts = [input] if isinstance(input, str) else list(input)
        self.embedding_calls.append({"model": model, "input": texts})
        # 2. If errors queued, raise first one
        if self.errors:
            raise self.errors.pop(0)
        # 3. Embed each text with fake_embed()
        data = [SimpleNamespace(index=i, embedding=fake_embed(t)) for i, t in enumerate(texts)]
        # 4. Package as real OpenAI response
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
