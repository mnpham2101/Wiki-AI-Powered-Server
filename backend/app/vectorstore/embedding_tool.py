"""Thin tool wrapper for OpenAI embeddings.

This is the backend-side tool that converts text into vectors for the RAG flow.
It is intentionally small and explicit: UI never calls it directly; the upload
pipeline calls this tool, then stores the returned vectors in the workspace DB.
"""
from __future__ import annotations

import os
from typing import Sequence


class EmbeddingToolError(RuntimeError):
    """Raised when the embedding API cannot generate vectors."""


class EmbeddingTool:
    """OpenAI-backed embedding tool for the project.

    Usage:
        tool = EmbeddingTool(api_key=os.environ["OPENAI_API_KEY"])
        vector = tool.embed_text("Requirement SYS.2 ...")
        vectors = tool.embed_batch(["A", "B", "C"])
    """

    def __init__(self, api_key: str | None = None, *, model: str = "text-embedding-3-small") -> None:
        self.api_key = (api_key or os.getenv("OPENAI_API_KEY") or "").strip()
        if not self.api_key:
            raise EmbeddingToolError("OPENAI_API_KEY is not set")
        self.model = model

        from openai import OpenAI

        self.client = OpenAI(api_key=self.api_key)

    @classmethod
    def from_env(cls, *, model: str = "text-embedding-3-small") -> "EmbeddingTool":
        return cls(os.getenv("OPENAI_API_KEY"), model=model)

    def embed_text(self, text: str) -> list[float]:
        if not isinstance(text, str) or not text.strip():
            raise EmbeddingToolError("text must be a non-empty string")
        response = self.client.embeddings.create(model=self.model, input=text)
        data = getattr(response, "data", None)
        if not data:
            raise EmbeddingToolError("embedding API returned no data")
        return list(data[0].embedding)

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        cleaned = [str(t) for t in texts]
        if any(not x.strip() for x in cleaned):
            raise EmbeddingToolError("batch contains empty text")
        response = self.client.embeddings.create(model=self.model, input=list(cleaned))
        data = getattr(response, "data", None) or []
        if len(data) != len(cleaned):
            raise EmbeddingToolError(
                f"asked for {len(cleaned)} embeddings but got {len(data)}"
            )
        return [list(item.embedding) for item in data]
