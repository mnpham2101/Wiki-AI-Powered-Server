"""API Route for LangChain queries."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.rag.langchain_chain import create_langchain_rag_chain

router = APIRouter()


class LangChainQueryRequest(BaseModel):
    workspace_id: str
    question: str
    process_id: str = ""
    k: int = 8


class LangChainQueryResponse(BaseModel):
    engine: str = "LangChain LCEL Pipeline"
    workspace_id: str
    question: str
    answer: str


@router.post("/api/langchain/query", response_model=LangChainQueryResponse)
def query_via_langchain(request: Request, body: LangChainQueryRequest) -> LangChainQueryResponse:
    deps = request.app.state.deps
    
    # Tạo chain và chạy
    chain = create_langchain_rag_chain(
        native_retriever=deps.retriever,
        workspace_id=body.workspace_id,
        process_id=body.process_id,
        k=body.k,
    )

    result_answer = chain.invoke({"question": body.question})

    return LangChainQueryResponse(
        workspace_id=body.workspace_id,
        question=body.question,
        answer=result_answer,
    )