"""Result and configuration records for the hybrid retriever."""
from __future__ import annotations

from dataclasses import dataclass

from app.chunking.models import Chunk


@dataclass(frozen=True)
class RetrievedChunk:
    """One retrieval result: the chunk, its final score and who found it."""
    chunk: Chunk
    score: float  # final score after rerank; higher is better
    sources: tuple[str, ...] = ()  # retrievers that found it: "vector", "bm25"


@dataclass
class RetrievalConfig:
    """Widths and constants. Starting points to be tuned on a question set."""
    candidates: int = 30  # results asked from each retriever
    rerank_top_n: int = 30  # fused results the reranker reads
    rrf_k: int = 60  # RRF damping constant
    bm25_k1: float = 1.5  # term-frequency saturation
    bm25_b: float = 0.75  # length normalisation
    default_k: int = 5  # results returned when the caller gives no k
