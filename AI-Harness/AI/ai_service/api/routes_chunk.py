"""POST /ai/chunk — chunk raw text with one named strategy (Phase 0 §3.4)."""
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ai_service.chunking.dispatcher import chunk_text

router = APIRouter(prefix="/ai", tags=["chunking"])

Strategy = Literal["recursive_paragraph", "recursive_section", "text_image", "table_text",
                   "token", "code_language", "code_mixed", "semantic"]


class ChunkRequest(BaseModel):
    text: str
    strategy: Strategy
    params: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ChunkOut(BaseModel):
    page_content: str
    metadata: dict[str, Any]


class ChunkResponse(BaseModel):
    chunks: list[ChunkOut]


@router.post("/chunk", response_model=ChunkResponse)
def post_chunk(req: ChunkRequest) -> ChunkResponse:
    try:
        chunks = chunk_text(req.text, req.strategy, req.metadata, **req.params)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ChunkResponse(chunks=[ChunkOut(page_content=c.page_content, metadata=c.metadata) for c in chunks])
