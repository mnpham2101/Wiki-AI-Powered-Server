import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

HARNESS_ROOT = Path(__file__).resolve().parents[2]          # AI-Harness/
load_dotenv(HARNESS_ROOT / ".env")

def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (HARNESS_ROOT / p).resolve()

@dataclass(frozen=True)
class BackendSettings:
    knowledge_root: Path
    sqlite_path: Path
    ai_service_url: str
    port: int
    seed_admin_id: str
    max_upload_mb: int
    cors_origins: list[str]
    log_level: str

def get_settings() -> BackendSettings:
    return BackendSettings(
        knowledge_root=_path("KNOWLEDGE_ROOT", "../Knowledge"),
        sqlite_path=_path("SQLITE_PATH", "backend/data/harness.db"),
        ai_service_url=os.getenv("AI_SERVICE_URL", "http://localhost:8002"),
        port=int(os.getenv("BACKEND_PORT", "8001")),
        seed_admin_id=os.getenv("SEED_ADMIN_ID", "admin"),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_SIZE_MB", "20")),
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5174").split(",") if o.strip()],
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )