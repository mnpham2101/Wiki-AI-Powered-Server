"""Cấu hình đọc từ biến môi trường (.env). Không hard-code secret trong code."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    model_name: str = field(default_factory=lambda: os.getenv("MODEL_NAME", "openai:gpt-4o-mini"))
    max_model_calls: int = field(default_factory=lambda: int(os.getenv("MAX_MODEL_CALLS", "5")))
    max_tool_retries: int = field(default_factory=lambda: int(os.getenv("MAX_TOOL_RETRIES", "2")))
    tool_retry_delay: float = field(
        default_factory=lambda: float(os.getenv("TOOL_RETRY_DELAY", "0.5"))
    )
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))
    )
    log_dir: Path = field(
        default_factory=lambda: Path(os.getenv("LOG_DIR", str(PROJECT_ROOT / "logs")))
    )

    @property
    def langsmith_enabled(self) -> bool:
        return os.getenv("LANGSMITH_TRACING", "false").lower() == "true" and bool(
            os.getenv("LANGSMITH_API_KEY")
        )
