"""Hybrid RAG retrieval for the AUTOSAR wiki (TASK-302).

Public API — one module per subtask in ../../task_302_breakdown.md:
    RetrievedChunk, RetrievalConfig, VectorIndex, QueryEmbedder, Retriever,
    Bm25Index, Bm25Cache, HybridRetriever, RetrievalTrace, build_retriever,
    Reranker, NoopReranker, LexicalReranker, CrossEncoderReranker, rrf.
"""
from .bm25 import Bm25Cache, Bm25Index
from .models import RetrievalConfig, RetrievedChunk
from .fusion import rrf
from .rerank import CrossEncoderReranker, LexicalReranker, NoopReranker, Reranker
from .retriever import HybridRetriever, RetrievalTrace, build_retriever
from .ports import QueryEmbedder, Retriever, SearchHit, VectorIndex

__all__ = [
    "RetrievedChunk", "RetrievalConfig", "VectorIndex", "QueryEmbedder", "Retriever", "SearchHit",
    "Bm25Index", "Bm25Cache", "HybridRetriever", "RetrievalTrace", "build_retriever", "rrf",
    "Reranker", "NoopReranker", "LexicalReranker", "CrossEncoderReranker",
]
