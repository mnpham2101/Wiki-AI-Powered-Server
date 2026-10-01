"""Environment-driven settings of the vector store (TASK-301).

Kept here rather than in app/config.py, which belongs to the upload API.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_VECTOR_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "vector_db"
DEFAULT_OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_EMBEDDING_MODEL = DEFAULT_GEMINI_EMBEDDING_MODEL
DEFAULT_EMBEDDING_DIM = 3072


def _normalize_openai_key(value: str | None) -> str:
    if value is None:
        return ""
    key = value.strip()
    if not key:
        return ""
    if key.startswith(("sk-", "openai_")):
        return key
    if key.lower().startswith("openai") and len(key) >= 8:
        return key
    return ""


def _normalize_gemini_key(value: str | None) -> str:
    if value is None:
        return ""
    key = value.strip()
    if not key:
        return ""
    if key.startswith(("AIza", "AQ.")) or key.lower().startswith("gemini"):
        return key
    return ""


@dataclass(frozen=True)
class VectorStoreSettings:
    """Embedding model and Qdrant location. `vector_db_path` may be ':memory:'."""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    embedding_dim: int = DEFAULT_EMBEDDING_DIM
    vector_db_path: str = str(DEFAULT_VECTOR_DB_PATH)
    provider: str = "openai"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "VectorStoreSettings":
        """Read OPENAI_API_KEY/GEMINI_API_KEY, model names, dimensions, and vector DB path."""
        env = os.environ if env is None else env
        openai_key = _normalize_openai_key(env.get("OPENAI_API_KEY", ""))
        gemini_key = _normalize_gemini_key(env.get("GEMINI_API_KEY", ""))
        provider = "gemini" if gemini_key and not openai_key else ("openai" if openai_key else "offline")
        embedding_model = (
            env.get("GEMINI_EMBEDDING_MODEL", DEFAULT_GEMINI_EMBEDDING_MODEL)
            if provider == "gemini"
            else env.get("EMBEDDING_MODEL", DEFAULT_OPENAI_EMBEDDING_MODEL)
        )
        if provider == "gemini" and embedding_model in {"text-embedding-004", "text-embedding-3-small"}:
            embedding_model = DEFAULT_GEMINI_EMBEDDING_MODEL
        try:
            embedding_dim = int(env.get("EMBEDDING_DIM", DEFAULT_EMBEDDING_DIM))
        except (TypeError, ValueError):
            embedding_dim = DEFAULT_EMBEDDING_DIM
        if embedding_dim <= 0:
            embedding_dim = DEFAULT_EMBEDDING_DIM

        return cls(
            openai_api_key=openai_key,
            gemini_api_key=gemini_key,
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
            vector_db_path=env.get("VECTOR_DB_PATH", str(DEFAULT_VECTOR_DB_PATH)),
            provider=provider,
        )
