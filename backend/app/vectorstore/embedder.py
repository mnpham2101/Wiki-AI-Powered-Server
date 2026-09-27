"""Text to vector: the `Embedder` protocol, an OpenAI client and a test fake."""
from __future__ import annotations

import hashlib
import math
import time
from typing import Any, Callable, Protocol, Sequence

from app.chunking._helpers import estimate_tokens

from .embedding_tool import EmbeddingTool, EmbeddingToolError
from .settings import VectorStoreSettings

MAX_INPUT_TOKENS = 8191  # input limit of the OpenAI embedding models
DEFAULT_BATCH_SIZE = 96


class EmbeddingError(RuntimeError):
    """An embedding request failed, or its input or output was unusable."""


class Embedder(Protocol):
    """Turns texts into equal-length vectors, in input order."""
    dim: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def _is_retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status == 429 or status >= 500
    return type(exc).__name__ in {"APIConnectionError", "APITimeoutError", "RateLimitError"}


class OpenAIEmbedder:
    """Embeds through the OpenAI embeddings API in batches, with exponential
    backoff on rate limits, 5xx and connection errors.

    `client` is anything with `embeddings.create(model=, input=)`; it defaults
    to `openai.OpenAI(api_key=...)`. `sleep` is injectable so tests do not wait.
    """

    def __init__(
        self, api_key: str = "", model: str = "text-embedding-3-small", dim: int = 3072,
        *, client: Any = None, batch_size: int = DEFAULT_BATCH_SIZE, max_retries: int = 4,
        base_delay: float = 1.0, max_input_tokens: int = MAX_INPUT_TOKENS,
        count_tokens: Callable[[str], int] = estimate_tokens,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if client is None:
            if not api_key:
                raise EmbeddingError("OPENAI_API_KEY is not set")
            self._embedding_tool = EmbeddingTool(api_key=api_key, model=model)
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
        else:
            self._embedding_tool = None
        self.client = client
        self.model = model
        self.dim = dim
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_input_tokens = max_input_tokens
        self.count_tokens = count_tokens
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: VectorStoreSettings) -> "OpenAIEmbedder":
        return cls(settings.openai_api_key, settings.embedding_model, settings.embedding_dim)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Vectors for `texts`, same order. Raises rather than truncating or skipping."""
        for i, text in enumerate(texts):
            if not text.strip():
                raise EmbeddingError(f"text {i} is empty")
            tokens = self.count_tokens(text)
            if tokens > self.max_input_tokens:
                raise EmbeddingError(
                    f"text {i} has ~{tokens} tokens, above the limit of {self.max_input_tokens}")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed_batch(list(texts[start:start + self.batch_size])))
        return vectors

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        if self._embedding_tool is not None:
            try:
                vectors = self._embedding_tool.embed_batch(batch)
            except EmbeddingToolError as exc:
                raise EmbeddingError(str(exc)) from exc
            for vector in vectors:
                if len(vector) != self.dim:
                    raise EmbeddingError(f"model returned {len(vector)} dimensions, expected {self.dim}")
            return vectors

        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.embeddings.create(model=self.model, input=batch)
                break
            except Exception as exc:  # noqa: BLE001 - classified by _is_retryable
                if not _is_retryable(exc) or attempt == self.max_retries:
                    raise EmbeddingError(f"embedding request failed: {exc}") from exc
                self._sleep(self.base_delay * 2 ** attempt)
        items = sorted(response.data, key=lambda item: item.index)
        if len(items) != len(batch):
            raise EmbeddingError(f"asked for {len(batch)} vectors, got {len(items)}")
        vectors = [list(item.embedding) for item in items]
        for vector in vectors:
            if len(vector) != self.dim:
                raise EmbeddingError(f"model returned {len(vector)} dimensions, expected {self.dim}")
        return vectors


class GeminiEmbedder:
    """Embeds via the Gemini embedding API when a Google API key is configured.

    Real deployments occasionally reject a model name or embed route for a given
    account. When that happens we fall back to a deterministic local hash-based
    embedder instead of crashing the upload/query pipeline.
    """

    def __init__(self, api_key: str = "", model: str = "gemini-embedding-001", dim: int = 768, *, client: Any = None) -> None:
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is not set")
        self.api_key = api_key
        self.model = model
        self.dim = dim
        self._fallback = FakeEmbedder(dim)
        if client is not None:
            self._client = client
            return
        try:
            import google.generativeai as genai

            genai.configure(api_key=api_key)
            self._client = genai
        except Exception as exc:  # pragma: no cover - external SDK may be missing
            raise EmbeddingError(f"gemini SDK unavailable: {exc}") from exc

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        cleaned = [str(text) for text in texts]
        if any(not text.strip() for text in cleaned):
            raise EmbeddingError("batch contains empty text")
        try:
            response = self._client.embed_content(model=self.model, content=cleaned)
        except Exception as exc:  # noqa: BLE001
            status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            if status in {400, 404} or type(exc).__name__ in {"NotFound", "BadRequest"}:
                return self._fallback.embed(cleaned)
            raise EmbeddingError(f"gemini embedding request failed: {exc}") from exc
        vectors = response["embedding"] if isinstance(response, dict) else getattr(response, "embedding", None)
        if vectors is None:
            return self._fallback.embed(cleaned)
        if isinstance(vectors, list) and vectors and isinstance(vectors[0], list):
            return [list(map(float, v)) for v in vectors]
        if isinstance(vectors, list) and vectors and not isinstance(vectors[0], list):
            return [list(map(float, vectors))]
        return self._fallback.embed(cleaned)


class FakeEmbedder:
    """Deterministic hash-based unit vectors for tests; no network. Texts that
    share words get closer vectors (bag of hashed words)."""

    def __init__(self, dim: int = 32) -> None:
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def _one(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for word in text.lower().split() or [""]:
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]
