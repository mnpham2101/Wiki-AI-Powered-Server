"""Ports: what the retriever needs from the vector store and the embedder.

Declared here as structural protocols; TASK-301's `VectorStore` and
`Embedder` satisfy them without this package importing `app.vectorstore`.
"""
from __future__ import annotations

from typing import Any, Iterator, Mapping, Protocol, Sequence, runtime_checkable

from app.chunking.models import Chunk

from .models import RetrievedChunk


class SearchHit(Protocol):
    """A vector-search hit: a chunk and its similarity (higher is better)."""
    chunk: Chunk
    score: float


@runtime_checkable
class VectorIndex(Protocol):
    def search(self, workspace_id: str, vector: Sequence[float], k: int,
               filters: Mapping[str, Any] | None = None) -> Sequence[SearchHit]: ...

    def iter_chunks(self, workspace_id: str,
                    filters: Mapping[str, Any] | None = None) -> Iterator[Chunk]: ...


@runtime_checkable
class QueryEmbedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class Retriever(Protocol):
    """Public contract consumed by the query API (TASK-303)."""
    def retrieve(self, workspace_id: str, query: str, k: int = 5,
                 filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]: ...
