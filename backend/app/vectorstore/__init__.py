"""Embedding and vector storage for the AUTOSAR wiki (TASK-301).

Public API — one entry per subtask in ../../task_301_breakdown.md.
"""
from .embedder import Embedder, EmbeddingError, FakeEmbedder, OpenAIEmbedder
from .embedding_tool import EmbeddingTool, EmbeddingToolError
from .indexer import IndexReport, index_chunks
from .providers import get_embedder, get_embedding_tool, get_store, health, reset_providers
from .qdrant_store import QdrantStore
from .search import search_text
from .settings import VectorStoreSettings
from .store import ScoredChunk, VectorStore, VectorStoreError

__all__ = ["VectorStoreSettings", "Embedder", "EmbeddingError", "OpenAIEmbedder", "FakeEmbedder",
           "EmbeddingTool", "EmbeddingToolError", "ScoredChunk", "VectorStore", "VectorStoreError",
           "QdrantStore", "IndexReport", "index_chunks", "search_text",
           "get_embedder", "get_embedding_tool", "get_store", "health", "reset_providers"]
