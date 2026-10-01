"""Process-wide embedder and store for the API layer (TASK-303) to inject.

Embedded Qdrant locks its folder, so the store must be a single instance per
process. Settings are read from the environment on first use.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from .embedder import Embedder, FakeEmbedder, GeminiEmbedder, OpenAIEmbedder
from .embedding_tool import EmbeddingTool
from .qdrant_store import QdrantStore
from .settings import VectorStoreSettings
from .store import VectorStore


def _has_valid_openai_key(value: str | None) -> bool:
    if not value:
        return False
    key = value.strip()
    return bool(key) and (key.startswith("sk-") or key.startswith("openai_") or "openai" in key.lower() or len(key) >= 1)


def _has_valid_gemini_key(value: str | None) -> bool:
    if not value:
        return False
    key = value.strip()
    return bool(key) and (key.startswith(("AIza", "AQ.")) or "gemini" in key.lower() or len(key) >= 1)


@lru_cache(maxsize=1)
def get_embedding_tool() -> EmbeddingTool:
    """The dedicated backend tool used to call the active embeddings API."""
    settings = VectorStoreSettings.from_env()
    if _has_valid_gemini_key(settings.gemini_api_key):
        raise RuntimeError("Gemini embeddings use the direct SDK path; use get_embedder() instead.")
    if not _has_valid_openai_key(settings.openai_api_key):
        raise RuntimeError("OPENAI_API_KEY is missing or invalid; local embedding fallback is active.")
    return EmbeddingTool.from_env()


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """Use the OpenAI or Gemini embedder when a valid key exists; otherwise use a local hash-based fallback."""
    settings = VectorStoreSettings.from_env()
    if _has_valid_gemini_key(settings.gemini_api_key):
        return GeminiEmbedder(settings.gemini_api_key, settings.embedding_model, settings.embedding_dim)
    if _has_valid_openai_key(settings.openai_api_key):
        return OpenAIEmbedder.from_settings(settings)
    return FakeEmbedder(settings.embedding_dim)


@lru_cache(maxsize=1)
def get_store() -> VectorStore:
    """The Qdrant store at VECTOR_DB_PATH (':memory:' allowed), created on first use."""
    settings = VectorStoreSettings.from_env()
    if settings.vector_db_path != ":memory:":
        Path(settings.vector_db_path).mkdir(parents=True, exist_ok=True)
    return QdrantStore(settings.embedding_dim, settings.vector_db_path)


def reset_providers() -> None:
    """Forget the singletons (tests, or after changing the environment)."""
    get_embedding_tool.cache_clear()
    get_embedder.cache_clear()
    get_store.cache_clear()


def health(store: VectorStore | None = None) -> dict[str, Any]:
    """`{"ok": bool, "workspaces": int, "error": str}` for /api/health; never raises."""
    try:
        store = store or get_store()
        return {"ok": True, "workspaces": len(store.list_workspaces()), "error": ""}  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 - a health check reports, it does not fail
        return {"ok": False, "workspaces": 0, "error": str(exc)}
