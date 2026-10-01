"""Settings and the dependency bundle behind `create_app` (TASK-303)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .ports import Ingestor, LLMClient, PromptRenderer, Retriever, WorkspaceStore

for env_file in (Path(__file__).resolve().parents[3] / ".env", Path(__file__).resolve().parents[2] / ".env"):
    if env_file.exists():
        load_dotenv(env_file)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ALLOWED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md"})


@dataclass
class Settings:
    """Read from the environment (backend/.env); names match the README."""
    data_dir: Path = BACKEND_ROOT / "data"
    max_upload_mb: int = 20
    cors_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    )
    openai_api_key: str = ""
    gemini_api_key: str = ""
    provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_s: float = 60.0
    default_k: int = 5

    @property
    def raw_docs_dir(self) -> Path:
        return self.data_dir / "raw_docs"

    @property
    def metadata_dir(self) -> Path:
        return self.data_dir / "metadata"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        defaults = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"
        origins = tuple(o.strip() for o in env.get("CORS_ORIGINS", defaults).split(",") if o.strip())
        openai_key = (env.get("OPENAI_API_KEY", "") or "").strip()
        gemini_key = (env.get("GEMINI_API_KEY", "") or "").strip()
        provider = "gemini" if gemini_key and not openai_key else ("openai" if openai_key else "offline")
        llm_model = env.get("GEMINI_CHAT_MODEL", "gemini-2.0-flash") if provider == "gemini" else env.get("LLM_MODEL", "gpt-4o-mini")
        return cls(
            data_dir=Path(env["DATA_DIR"]) if env.get("DATA_DIR") else BACKEND_ROOT / "data",
            max_upload_mb=int(env.get("MAX_UPLOAD_SIZE_MB", "20")),
            cors_origins=origins,
            openai_api_key=openai_key,
            gemini_api_key=gemini_key,
            provider=provider,
            llm_model=llm_model,
            llm_timeout_s=float(env.get("LLM_TIMEOUT_S", "60")),
            default_k=int(env.get("DEFAULT_K", "5")),
        )


@dataclass
class Deps:
    """The ports plus settings. A port left as None is 'not wired': the
    endpoints that need it answer with a clear error instead of crashing."""
    settings: Settings = field(default_factory=Settings)
    retriever: Retriever | None = None
    renderer: PromptRenderer | None = None
    ingestor: Ingestor | None = None
    llm: LLMClient | None = None
    store: WorkspaceStore | None = None
