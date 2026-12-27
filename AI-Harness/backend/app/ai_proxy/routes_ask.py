import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user

log = logging.getLogger("backend.ai_client")
router = APIRouter(prefix="/api")


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    strategy: Literal["dense", "sparse"] = "dense"
    k: int = Field(4, ge=1, le=20)


@router.post("/ask")
def ask(body: AskIn, user=Depends(current_user), ai: AIClient = Depends(get_ai_client)):
    user_id = user["user_id"]
    log.info("event=ask.received user=%s strategy=%s k=%d question_chars=%d", user_id, body.strategy, body.k, len(body.question))
    try:
        result = ai.rag_query(user_id, body.question, body.strategy, body.k)
    except AIServiceError as exc:
        log.warning("event=ask.failed user=%s status=%d detail=%s", user_id, exc.status_code, exc.detail)
        raise HTTPException(status_code=502, detail="AI service unavailable") from exc
    log.info("event=ask.answered user=%s sources=%d", user_id, len(result.get("sources", [])))
    return result
