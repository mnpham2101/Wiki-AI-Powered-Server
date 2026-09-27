"""Environment-driven settings of the vector store (TASK-301).

Kept here rather than in app/config.py, which belongs to the upload API.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

for env_file in (Path(__file__).resolve().parents[3] / ".env", Path(__file__).resolve().parents[2] / ".env"):
    if env_file.exists():
        load_dotenv(env_file)

DEFAULT_VECTOR_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "vector_db"
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_EMBEDDING_DIM = 1536


def _normalize_openai_key(value: str | None) -> str:
    if value is None:
        return ""
    key = value.strip()
    return key if len(key) >= 20 and key.startswith("sk-") else ""


@dataclass(frozen=True)
class VectorStoreSettings:
    """Embedding model and Qdrant location. `vector_db_path` may be ':memory:'."""
    openai_api_key: str = ""
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    embedding_dim: int = DEFAULT_EMBEDDING_DIM
    vector_db_path: str = str(DEFAULT_VECTOR_DB_PATH)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "VectorStoreSettings":
        """Read OPENAI_API_KEY, EMBEDDING_MODEL, EMBEDDING_DIM, VECTOR_DB_PATH."""
        env = os.environ if env is None else env
        return cls(
            openai_api_key=_normalize_openai_key(env.get("OPENAI_API_KEY", "")),
            embedding_model=env.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
            embedding_dim=int(env.get("EMBEDDING_DIM", DEFAULT_EMBEDDING_DIM)),
            vector_db_path=env.get("VECTOR_DB_PATH", str(DEFAULT_VECTOR_DB_PATH)),
        )
