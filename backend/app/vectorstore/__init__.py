"""Embedding and vector storage for the AUTOSAR wiki (TASK-301).

Public API — one entry per subtask in ../../task_301_breakdown.md.
"""
from .embedder import Embedder, EmbeddingError, FakeEmbedder, OpenAIEmbedder
from .settings import VectorStoreSettings

__all__ = ["VectorStoreSettings", "Embedder", "EmbeddingError", "OpenAIEmbedder", "FakeEmbedder"]
