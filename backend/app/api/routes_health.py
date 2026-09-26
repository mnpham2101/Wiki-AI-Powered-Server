"""GET /api/health."""
from __future__ import annotations

from fastapi import APIRouter, Request

from .schemas import HealthResponse

router = APIRouter()


@router.get("/api/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    return HealthResponse(status="ok", llm_configured=request.app.state.deps.llm is not None)
