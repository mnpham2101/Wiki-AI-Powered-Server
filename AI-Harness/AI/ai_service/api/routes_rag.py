import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_service.api.deps import get_chroma_client
from ai_service.api.routes_retrieve import get_embedding_function
from ai_service.llm.client import get_chat_model
from ai_service.rag.chain import answer_question
from ai_service.retrieval.service import MAX_K
from ai_service.vectorstore.store import USER_ID_RE

log = logging.getLogger("ai.rag")
router = APIRouter(prefix="/ai", tags=["rag"])


class RagQueryIn(BaseModel):
    user_id: str = Field(pattern=USER_ID_RE.pattern)
    question: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(4, ge=1, le=MAX_K)


class SourceOut(BaseModel):
    label: str
    doc_id: str
    version: int
    source: str
    chunk_index: int


class RagQueryOut(BaseModel):
    answer: str
    sources: list[SourceOut]


def chat_model_dep():
    # Wrapper: FastAPI would treat get_chat_model's override/settings args as query parameters.
    return get_chat_model()


@router.post("/rag/query", response_model=RagQueryOut)
def rag_query(body: RagQueryIn, llm=Depends(chat_model_dep), client=Depends(get_chroma_client),
              ef=Depends(get_embedding_function)):
    try:
        return answer_question(body.user_id, body.question, body.strategy, body.k,
                               llm=llm, client=client, embedding_function=ef)
    except ValueError as exc:                     # P5 input validation
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # provider/network failures become 502, not an opaque 500
        log.error("event=rag.failed user=%s error=%s", body.user_id, type(exc).__name__)
        raise HTTPException(status_code=502, detail="LLM call failed") from exc
