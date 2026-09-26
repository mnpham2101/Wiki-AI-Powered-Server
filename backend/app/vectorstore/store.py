"""The `VectorStore` protocol and its result type, as fixed in phase3_plan.md."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator, Mapping, Protocol, Sequence

from app.chunking import Chunk

FILTER_KEYS = ("doc_id", "chunk_type", "process_id", "requirement_ids")


class VectorStoreError(RuntimeError):
    """The store was used incorrectly (bad id, filter or vector size) or failed."""


@dataclass(frozen=True)
class ScoredChunk:
    """One search hit: the chunk rebuilt from its payload and its similarity."""
    chunk: Chunk
    score: float  # higher is better


class VectorStore(Protocol):
    """Per-workspace vector storage. A workspace never sees another's data."""

    def ensure_workspace(self, workspace_id: str) -> None: ...

    def upsert(self, workspace_id: str, chunks: Sequence[Chunk],
               vectors: Sequence[Sequence[float]]) -> int: ...

    def search(self, workspace_id: str, vector: Sequence[float], k: int,
               filters: Mapping[str, Any] | None = None) -> list[ScoredChunk]: ...

    def iter_chunks(self, workspace_id: str,
                    filters: Mapping[str, Any] | None = None) -> Iterator[Chunk]: ...

    def delete_document(self, workspace_id: str, doc_id: str) -> int: ...

    def delete_workspace(self, workspace_id: str) -> None: ...

    def count(self, workspace_id: str) -> int: ...
