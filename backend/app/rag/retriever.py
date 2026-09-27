"""The hybrid retriever: embed -> vector + BM25 -> RRF -> rerank -> top-k."""
from __future__ import annotations

import logging
import re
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


def clean_text_noise(text: str) -> str:
    """Loại bỏ thẻ HTML, markdown rác từ file OCR/PDF slide để tăng độ chính xác tìm kiếm."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = re.sub(r"~~|==|__", " ", cleaned)
    cleaned = re.sub(r"<!--.*?-->", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


@dataclass
class RetrievalTrace:
    """What each stage produced, best first; for the CLI and for TASK-405."""
    vector: list[RetrievedChunk] = field(default_factory=list)
    bm25: list[RetrievedChunk] = field(default_factory=list)
    fused: list[RetrievedChunk] = field(default_factory=list) 
    results: list[RetrievedChunk] = field(default_factory=list)


class HybridRetriever:
    def __init__(self, store: VectorIndex, embedder: QueryEmbedder, reranker: Reranker | None = None,
                 config: RetrievalConfig | None = None) -> None:
        self._store = store
        self._embedder = embedder
        self._reranker = reranker if reranker is not None else LexicalReranker()
        self._config = config or RetrievalConfig()
        self._bm25 = Bm25Cache(store, self._config)

    def retrieve(self, workspace_id: str, query: str, k: int | None = None,
                 filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        return self.retrieve_with_trace(workspace_id, query, k, filters).results

    def retrieve_vector(self, workspace_id: str, query: str, k: int | None = None,
                        filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        """Vector search only (no BM25, no rerank)."""
        k = self._check(query, k, filters)
        return self._vector(workspace_id, clean_text_noise(query), k, filters)

    def retrieve_bm25(self, workspace_id: str, query: str, k: int | None = None,
                      filters: Mapping[str, Any] | None = None) -> list[RetrievedChunk]:
        """BM25 only (no vector, no rerank)."""
        k = self._check(query, k, filters)
        return self._lexical(workspace_id, clean_text_noise(query), k, filters)

    def retrieve_with_trace(self, workspace_id: str, query: str, k: int | None = None,
                            filters: Mapping[str, Any] | None = None) -> RetrievalTrace:
        k = self._check(query, k, filters)
        clean_query = clean_text_noise(query)
        width = max(self._config.candidates, k, 15)  # Mở rộng candidate pool lên ít nhất 15 để RRF chuẩn hơn

        vector = self._vector(workspace_id, clean_query, width, filters)
        lexical = self._lexical(workspace_id, clean_query, width, filters)

        chunks: dict[str, Chunk] = {}
        for hit in (*vector, *lexical):
            if hit.chunk.chunk_id not in chunks:
                hit.chunk.text = clean_text_noise(hit.chunk.text)
                chunks[hit.chunk.chunk_id] = hit.chunk

        # 3. Reciprocal Rank Fusion (RRF)
        fused = [RetrievedChunk(chunks[cid], score, sources) for cid, score, sources in rrf(
            {"vector": [h.chunk.chunk_id for h in vector], "bm25": [h.chunk.chunk_id for h in lexical]},
            self._config.rrf_k)]

        # 4. Reranking
        top_n = fused[:max(self._config.rerank_top_n, k)]
        results = self._reranker.rerank(clean_query, top_n, k)

        log.info("Hybrid retrieval workspace=%s query=%r -> vector=%d bm25=%d fused=%d final=%d",
                 workspace_id, clean_query[:50], len(vector), len(lexical), len(fused), len(results))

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
        except Exception as exc:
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