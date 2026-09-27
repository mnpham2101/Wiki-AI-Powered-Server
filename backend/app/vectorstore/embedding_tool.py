"""Unified Embedding Tool: Handles batch embedding for OpenAI, Gemini, and Local models.
Raises explicit errors immediately without fabricating fake vectors.
"""
from __future__ import annotations

import logging
import os
from typing import Sequence

log = logging.getLogger(__name__)


class EmbeddingToolError(RuntimeError):
    """Raised when an embedding call fails, quota is exceeded, or dimensions mismatch."""


class EmbeddingTool:
    """Standardized tool for text-to-vector embedding with strict error handling."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        provider: str = "auto",  # 'openai', 'gemini', 'local', hoặc 'auto'
        model: str = "all-MiniLM-L6-v2",
    ) -> None:
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")
        self.model = model
        self.provider = self._resolve_provider(provider)
        self._init_backend()

    def _resolve_provider(self, provider: str) -> str:
        if provider != "auto":
            return provider.lower()
        if os.getenv("OPENAI_API_KEY") and not os.getenv("OPENAI_API_KEY", "").startswith("#"):
            return "openai"
        if os.getenv("GEMINI_API_KEY") and not os.getenv("GEMINI_API_KEY", "").startswith("#"):
            return "gemini"
        return "local"

    def _init_backend(self) -> None:
        log.info("Initializing EmbeddingTool with provider: %s, model: %s", self.provider, self.model)
        
        if self.provider == "openai":
            if not self.api_key:
                raise EmbeddingToolError("OPENAI_API_KEY is required for OpenAI embedding.")
            from openai import OpenAI
            self._client = OpenAI(api_key=self.api_key)

        elif self.provider == "gemini":
            if not self.api_key:
                raise EmbeddingToolError("GEMINI_API_KEY is required for Gemini embedding.")
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self._client = genai
            except Exception as exc:
                raise EmbeddingToolError(f"Failed to initialize Gemini SDK: {exc}") from exc

        elif self.provider == "local":
            try:
                from sentence_transformers import SentenceTransformer
                self._client = SentenceTransformer(self.model)
            except Exception as exc:
                raise EmbeddingToolError(f"Failed to load local model {self.model}: {exc}") from exc
        else:
            raise EmbeddingToolError(f"Unknown embedding provider: {self.provider}")

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of texts. Raises immediately on any error."""
        if not texts:
            return []
        cleaned = [str(t).strip() for t in texts]
        if any(not t for t in cleaned):
            raise EmbeddingToolError("Batch contains empty text string.")

        try:
            if self.provider == "openai":
                response = self._client.embeddings.create(model=self.model, input=cleaned)
                items = sorted(response.data, key=lambda item: item.index)
                return [list(item.embedding) for item in items]

            elif self.provider == "gemini":
                response = self._client.embed_content(model=self.model, content=cleaned)
                vectors = response["embedding"] if isinstance(response, dict) else getattr(response, "embedding", None)
                if vectors is None:
                    raise EmbeddingToolError("Gemini API returned empty embedding payload.")
                if isinstance(vectors, list) and vectors and isinstance(vectors[0], list):
                    return [list(map(float, v)) for v in vectors]
                return [list(map(float, vectors))]

            elif self.provider == "local":
                embeddings = self._client.encode(
                    cleaned,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                )
                return [e.tolist() for e in embeddings]

        except Exception as exc:
            log.error("Embedding failed via %s: %s", self.provider, exc)
            raise EmbeddingToolError(f"Embedding request failed ({self.provider}): {exc}") from exc

    @classmethod
    def from_env(cls, *, model: str = "all-MiniLM-L6-v2") -> "EmbeddingTool":
        return cls(model=model)