from typing import Any, Literal

from chromadb.api import ClientAPI
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_service.api.deps import get_chroma_client
from ai_service.retrieval import retrieve
from ai_service.retrieval.service import MAX_K
from ai_service.vectorstore.store import USER_ID_RE

router = APIRouter(prefix="/ai", tags=["retrieval"])


class RetrieveRequest(BaseModel):
    user_id: str = Field(pattern=USER_ID_RE.pattern)
    query: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(default=4, ge=1, le=MAX_K)
    where: dict[str, Any] | None = None          # optional Chroma metadata filter


class RetrieveResult(BaseModel):
    content: str
    metadata: dict[str, Any]
    score: float


class RetrieveResponse(BaseModel):
    results: list[RetrieveResult]


def get_embedding_function():
    from ai_service.llm.client import get_chroma_embedding_function
    return get_chroma_embedding_function()


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve_route(req: RetrieveRequest, client: ClientAPI = Depends(get_chroma_client),
                   ef=Depends(get_embedding_function)) -> RetrieveResponse:
    try:
        chunks = retrieve(req.user_id, req.query, req.strategy, req.k,
                          where=req.where, client=client, embedding_function=ef)
    except ValueError as e:                       # bad filter or input that passed pydantic
        raise HTTPException(status_code=400, detail=str(e)) from e
    return RetrieveResponse(results=[RetrieveResult(**c.to_dict()) for c in chunks])
