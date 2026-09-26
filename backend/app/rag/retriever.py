"""The hybrid retriever: embed -> vector + BM25 -> RRF -> rerank -> top-k."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Mapping

from app.chunking.models import Chunk

from .bm25 import Bm25Cache
from .filters import validate_filters
from .fusion import rrf
from .models import RetrievalConfig, RetrievedChunk
from .ports import QueryEmbedder, VectorIndex
from .rerank import CrossEncoderReranker, LexicalReranker, NoopReranker, Reranker

log = logging.getLogger(__name__)


@dataclass
class RetrievalTrace:
    """What each stage produced, best first; for the CLI and for TASK-405."""
    vector: list[RetrievedChunk] = field(default_factory=list)
    bm25: list[RetrievedChunk] = field(default_factory=list)
    fused: list[RetrievedChunk] = field(default_factory=list)  # RRF scores
    results: list[RetrievedChunk] = field(default_factory=list)  # after rerank, top-k


class HybridRetriever:
    def __init__(self, store: VectorIndex, embedder: QueryEmbedder, reranker: Reranker | None = None,
                 config: RetrievalConfig | None = None) -> None:
        self._store = store
        self._embedder = embedder
        self._reranker = reranker if reranker is not None else LexicalReranker()
        self._config = config or RetrievalConfig()
        self._bm25 = Bm25Cache(store, self._config)

    # -- public contract ---------------------------------------------------
    def retrieve(self, workspace_id: str, query: str, k: int | None = None,
                 filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        return self.retrieve_with_trace(workspace_id, query, k, filters).results

    def retrieve_vector(self, workspace_id: str, query: str, k: int | None = None,
                        filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        """Vector search only (no BM25, no rerank)."""
        k = self._check(query, k, filters)
        return self._vector(workspace_id, query, k, filters)

    def retrieve_bm25(self, workspace_id: str, query: str, k: int | None = None,
                      filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        """BM25 only (no vector, no rerank)."""
        k = self._check(query, k, filters)
        return self._lexical(workspace_id, query, k, filters)

    def retrieve_with_trace(self, workspace_id: str, query: str, k: int | None = None,
                            filters: Mapping[str, Any] | None = None) -> RetrievalTrace:
        k = self._check(query, k, filters)
        width = max(self._config.candidates, k)
        vector = self._vector(workspace_id, query, width, filters)
        lexical = self._lexical(workspace_id, query, width, filters)

        chunks: dict[str, Chunk] = {}
        for hit in (*vector, *lexical):
            chunks.setdefault(hit.chunk.chunk_id, hit.chunk)
        fused = [RetrievedChunk(chunks[cid], score, sources) for cid, score, sources in rrf(
            {"vector": [h.chunk.chunk_id for h in vector], "bm25": [h.chunk.chunk_id for h in lexical]},
            self._config.rrf_k)]
        top_n = fused[:max(self._config.rerank_top_n, k)]
        results = self._reranker.rerank(query, top_n, k)
        return RetrievalTrace(vector, lexical, fused, results)

    # -- stages ------------------------------------------------------------
    def _check(self, query: str, k: int | None, filters: Mapping[str, Any] | None) -> int:
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        k = self._config.default_k if k is None else k
        if k < 1:
            raise ValueError(f"k must be >= 1, got {k}")
        validate_filters(filters)
        return k

    def _vector(self, workspace_id: str, query: str, k: int,
                filters: Mapping[str, Any] | None) -> list[RetrievedChunk]:
        vector = self._embedder.embed([query])[0]
        out, seen = [], set()
        for hit in self._store.search(workspace_id, vector, k, filters):
            if hit.chunk.chunk_id not in seen:
                seen.add(hit.chunk.chunk_id)
                out.append(RetrievedChunk(hit.chunk, float(hit.score), ("vector",)))
        return out[:k]

    def _lexical(self, workspace_id: str, query: str, k: int,
                 filters: Mapping[str, Any] | None) -> list[RetrievedChunk]:
        return [RetrievedChunk(chunk, score, ("bm25",))
                for chunk, score in self._bm25.search(workspace_id, query, k, filters)]


def _resolve_reranker(reranker: Reranker | str | None) -> Reranker | None:
    if reranker is None or reranker == "lexical":
        return LexicalReranker()
    if reranker in ("none", "noop"):
        return NoopReranker()
    if reranker == "cross-encoder":
        try:
            return CrossEncoderReranker()
        except Exception as exc:  # missing package, download failure...
            log.warning("cross-encoder reranker unavailable (%s); using the lexical reranker", exc)
            return LexicalReranker()
    if isinstance(reranker, str):
        raise ValueError(f"unknown reranker {reranker!r}; use lexical, none or cross-encoder")
    return reranker


def build_retriever(store: VectorIndex, embedder: QueryEmbedder, *, reranker: Reranker | str | None = None,
                    config: RetrievalConfig | None = None) -> HybridRetriever:
    """`reranker`: a `Reranker`, or None/"lexical" (default), "none" (keep the
    fused order), "cross-encoder" (falls back to lexical with a warning)."""
    return HybridRetriever(store, embedder, _resolve_reranker(reranker), config)

