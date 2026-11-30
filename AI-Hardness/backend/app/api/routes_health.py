"""GET /api/health."""
from __future__ import annotations

from fastapi import APIRouter, Request

from .schemas import HealthResponse

router = APIRouter()


def _has_valid_openai_key(value: str | None) -> bool:
    if value is None:
        return False
    key = value.strip()
    return bool(key) and (key.startswith("sk-") or key.startswith("openai_") or "openai" in key.lower() or len(key) >= 1)


def _has_valid_gemini_key(value: str | None) -> bool:
    if value is None:
        return False
    key = value.strip()
    return bool(key) and (key.startswith(("AIza", "AQ.")) or "gemini" in key.lower() or len(key) >= 1)


def _provider_state(settings, llm) -> tuple[str, str | None, bool]:
    gemini_valid = _has_valid_gemini_key(getattr(settings, "gemini_api_key", ""))
    openai_valid = _has_valid_openai_key(getattr(settings, "openai_api_key", ""))

    if llm is not None:
        provider = getattr(settings, "provider", "openai") or "openai"
        fallback = "gemini" if provider == "openai" and gemini_valid else ("openai" if provider == "gemini" and openai_valid else None)
        return provider, fallback, True

    if gemini_valid and openai_valid:
        return "gemini", "openai", True
    if gemini_valid:
        return "gemini", None, True
    if openai_valid:
        return "openai", None, True
    return "offline", None, False


def _embedding_provider(settings) -> str:
    gemini_valid = _has_valid_gemini_key(getattr(settings, "gemini_api_key", ""))
    openai_valid = _has_valid_openai_key(getattr(settings, "openai_api_key", ""))
    if gemini_valid:
        return "gemini"
    if openai_valid:
        return "openai"
    return "fake"


def _vector_store_ok() -> bool:
    try:
        from app.vectorstore import get_store

        store = get_store()
        _ = store.list_workspaces()
        return True
    except Exception:
        return False


@router.get("/api/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    deps = request.app.state.deps
    provider, fallback_provider, llm_configured = _provider_state(deps.settings, deps.llm)
    embedding_provider = _embedding_provider(deps.settings)
    return HealthResponse(
        status="ok",
        llm_configured=llm_configured,
        provider=provider,
        fallback_provider=fallback_provider,
        embedding_provider=embedding_provider,
        vector_store_ok=_vector_store_ok(),
    )
