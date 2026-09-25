"""Hybrid RAG retrieval for the AUTOSAR wiki (TASK-302).

Public API — one module per subtask in ../../task_302_breakdown.md:
    RetrievedChunk, RetrievalConfig, VectorIndex, QueryEmbedder, Retriever.
"""
from .models import RetrievalConfig, RetrievedChunk
from .ports import QueryEmbedder, Retriever, SearchHit, VectorIndex

__all__ = [
    "RetrievedChunk", "RetrievalConfig", "VectorIndex", "QueryEmbedder", "Retriever", "SearchHit",
]
