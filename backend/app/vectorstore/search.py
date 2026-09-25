"""Plain vector search helpers. BM25, fusion and reranking live in TASK-302."""
from __future__ import annotations

from typing import Any, Mapping

from .embedder import Embedder
from .store import ScoredChunk, VectorStore


def search_text(
    workspace_id: str, query: str, k: int, embedder: Embedder, store: VectorStore,
    filters: Mapping[str, Any] | None = None,
) -> list[ScoredChunk]:
    """Embed `query` with the same model used for indexing, then vector-search."""
    (vector,) = embedder.embed([query])
    return store.search(workspace_id, vector, k, filters)
