import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

HARNESS_ROOT = Path(__file__).resolve().parents[2]          # AI-Harness/
load_dotenv(HARNESS_ROOT / ".env")

def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (HARNESS_ROOT / p).resolve()

# tiktoken reads this variable itself and would resolve a relative value against the cwd
os.environ["TIKTOKEN_CACHE_DIR"] = str(_path("TIKTOKEN_CACHE_DIR", "AI/data/tiktoken"))

@dataclass(frozen=True)
class AISettings:
    llm_api_key: str
    embedding_api_key: str
    llm_base_url: str
    chat_model: str
    embedding_model: str
    chroma_path: Path
    backend_url: str
    port: int
    log_level: str

def get_settings() -> AISettings:
    return AISettings(
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        embedding_api_key=os.getenv("EMBEDDING_API_KEY", ""),
        llm_base_url=os.getenv("LLM_BASE_URL", ""),
        chat_model=os.getenv("CHAT_MODEL", "gpt-4o-mini"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        chroma_path=_path("CHROMA_PATH", "AI/data/chroma"),
        backend_url=os.getenv("BACKEND_URL", "http://localhost:8001"),
        port=int(os.getenv("AI_SERVICE_PORT", "8002")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )