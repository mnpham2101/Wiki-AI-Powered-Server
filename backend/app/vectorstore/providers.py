"""Process-wide embedder and store for the API layer (TASK-303) to inject.

Embedded Qdrant locks its folder, so the store must be a single instance per
process. Settings are read from the environment on first use.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from .embedder import Embedder, OpenAIEmbedder
from .qdrant_store import QdrantStore
from .settings import VectorStoreSettings
from .store import VectorStore


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """The configured OpenAI embedder (raises EmbeddingError without OPENAI_API_KEY)."""
    return OpenAIEmbedder.from_settings(VectorStoreSettings.from_env())


@lru_cache(maxsize=1)
def get_store() -> VectorStore:
    """The Qdrant store at VECTOR_DB_PATH (':memory:' allowed), created on first use."""
    settings = VectorStoreSettings.from_env()
    if settings.vector_db_path != ":memory:":
        Path(settings.vector_db_path).mkdir(parents=True, exist_ok=True)
    return QdrantStore(settings.embedding_dim, settings.vector_db_path)


def reset_providers() -> None:
    """Forget the singletons (tests, or after changing the environment)."""
    get_embedder.cache_clear()
    get_store.cache_clear()


def health(store: VectorStore | None = None) -> dict[str, Any]:
    """`{"ok": bool, "workspaces": int, "error": str}` for /api/health; never raises."""
    try:
        store = store or get_store()
        return {"ok": True, "workspaces": len(store.list_workspaces()), "error": ""}  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 - a health check reports, it does not fail
        return {"ok": False, "workspaces": 0, "error": str(exc)}
