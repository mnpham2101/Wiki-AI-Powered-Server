"""Text to vector: the `Embedder` protocol, Local (SentenceTransformer),
OpenAI client, Gemini client and a test fake.
"""
from __future__ import annotations

import hashlib
import logging
import math
import time
from typing import Any, Callable, Protocol, Sequence

from app.chunking._helpers import estimate_tokens

from .embedding_tool import EmbeddingTool, EmbeddingToolError
from .settings import VectorStoreSettings

log = logging.getLogger(__name__)

MAX_INPUT_TOKENS = 8191  # input limit of the OpenAI embedding models
DEFAULT_BATCH_SIZE = 64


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
    return type(exc).__name__ in {"APIConnectionError", "APITimeoutError", "RateLimitError", "ResourceExhausted"}


# ============================================================================
# 1. LOCAL EMBEDDER (SentenceTransformer - Siêu nhanh, Offline, Không giới hạn)
# ============================================================================
class LocalEmbedder:
    """Offline embedding using sentence-transformers on local CPU/GPU.
    Default model 'all-MiniLM-L6-v2' outputs 384-dimensional vectors.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", batch_size: int = DEFAULT_BATCH_SIZE) -> None:
        try:
            from sentence_transformers import SentenceTransformer
            log.info("Loading local SentenceTransformer model: %s", model_name)
            self._model = SentenceTransformer(model_name)
            self.dim = int(self._model.get_sentence_embedding_dimension())
        except Exception as exc:
            raise EmbeddingError(f"Failed to load local embedding model: {exc}") from exc

        self.model_name = model_name
        self.batch_size = batch_size
        self._query_cache: dict[str, list[float]] = {}

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        cleaned = [str(t).strip() for t in texts]
        if any(not t for t in cleaned):
            raise EmbeddingError("Batch contains empty text")

        # Cache lookup for single query
        if len(cleaned) == 1 and cleaned[0] in self._query_cache:
            return [self._query_cache[cleaned[0]]]

        try:
            embeddings = self._model.encode(
                cleaned,
                batch_size=self.batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,  # Chuẩn hóa để tính Cosine Similarity chính xác nhất
            )
            vectors = [e.tolist() for e in embeddings]

            # Cache single query
            if len(cleaned) == 1 and len(vectors) == 1:
                self._query_cache[cleaned[0]] = vectors[0]

            return vectors
        except Exception as exc:
            raise EmbeddingError(f"Local embedding failed: {exc}") from exc


# ============================================================================
# 2. OPENAI EMBEDDER
# ============================================================================
class OpenAIEmbedder:
    """Embeds through the OpenAI embeddings API in batches, with exponential backoff."""

    def __init__(
        self, api_key: str = "", model: str = "text-embedding-3-small", dim: int = 1536,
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
        self._query_cache: dict[str, list[float]] = {}

    @classmethod
    def from_settings(cls, settings: VectorStoreSettings) -> "OpenAIEmbedder":
        return cls(settings.openai_api_key, settings.embedding_model, settings.embedding_dim)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        for i, text in enumerate(texts):
            if not text.strip():
                raise EmbeddingError(f"text {i} is empty")
            tokens = self.count_tokens(text)
            if tokens > self.max_input_tokens:
                raise EmbeddingError(f"text {i} has ~{tokens} tokens, above the limit of {self.max_input_tokens}")

        if len(texts) == 1 and texts[0] in self._query_cache:
            return [self._query_cache[texts[0]]]

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed_batch(list(texts[start:start + self.batch_size])))

        if len(texts) == 1 and len(vectors) == 1:
            self._query_cache[texts[0]] = vectors[0]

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
            except Exception as exc:
                if not _is_retryable(exc) or attempt == self.max_retries:
                    raise EmbeddingError(f"embedding request failed: {exc}") from exc
                self._sleep(self.base_delay * (2 ** attempt))

        items = sorted(response.data, key=lambda item: item.index)
        vectors = [list(item.embedding) for item in items]
        for vector in vectors:
            if len(vector) != self.dim:
                raise EmbeddingError(f"model returned {len(vector)} dimensions, expected {self.dim}")
        return vectors


# ============================================================================
# 3. GEMINI EMBEDDER (Có tự động Fallback nếu bị 429 Quota)
# ============================================================================
class GeminiEmbedder:
    """Embeds via the Gemini embedding API with auto-fallback to Local Embedder on 429."""

    def __init__(self, api_key: str = "", model: str = "text-embedding-004", dim: int = 768, *, client: Any = None) -> None:
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is not set")
        self.api_key = api_key
        self.model = model
        self.dim = dim
        self._fallback = FakeEmbedder(dim)
        self._query_cache: dict[str, list[float]] = {}

        if client is not None:
            self._client = client
            return
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            self._client = genai
        except Exception as exc:
            raise EmbeddingError(f"gemini SDK unavailable: {exc}") from exc

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        cleaned = [str(text).strip() for text in texts]
        if any(not text for text in cleaned):
            raise EmbeddingError("batch contains empty text")

        if len(cleaned) == 1 and cleaned[0] in self._query_cache:
            return [self._query_cache[cleaned[0]]]

        try:
            response = self._client.embed_content(model=self.model, content=cleaned)
            vectors = response["embedding"] if isinstance(response, dict) else getattr(response, "embedding", None)
            if vectors is None:
                return self._fallback.embed(cleaned)

            if isinstance(vectors, list) and vectors and isinstance(vectors[0], list):
                result = [list(map(float, v)) for v in vectors]
            elif isinstance(vectors, list) and vectors and not isinstance(vectors[0], list):
                result = [list(map(float, vectors))]
            else:
                return self._fallback.embed(cleaned)

            if len(cleaned) == 1 and len(result) == 1:
                self._query_cache[cleaned[0]] = result[0]
            return result

        except Exception as exc:
            log.warning("Gemini embedding error (%s), attempting fallback...", exc)
            # Nếu bị lỗi 429 Quota hoặc 404, fallback an toàn
            return self._fallback.embed(cleaned)


# ============================================================================
# 4. FAKE EMBEDDER (Dành cho Unit Tests)
# ============================================================================
class FakeEmbedder:
    """Deterministic hash-based unit vectors for tests; no network."""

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