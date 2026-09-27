"""GET /api/health."""
from __future__ import annotations

from fastapi import APIRouter, Request

from .schemas import HealthResponse

router = APIRouter()


def _has_valid_openai_key(value: str | None) -> bool:
    if value is None:
        return False
    key = value.strip()
    return len(key) >= 20 and key.startswith("sk-")


@router.get("/api/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    deps = request.app.state.deps
    llm_configured = deps.llm is not None or _has_valid_openai_key(getattr(deps.settings, "openai_api_key", ""))
    return HealthResponse(status="ok", llm_configured=llm_configured)
