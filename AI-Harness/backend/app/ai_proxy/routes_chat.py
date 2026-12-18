from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user

router = APIRouter(prefix="/api", tags=["chat"])
PASS_THROUGH = {401, 404, 422, 502, 503}


class ChatIn(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)


class ChatOut(BaseModel):
    session_id: str
    reply: str


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user: dict = Depends(current_user),
         ai: AIClient = Depends(get_ai_client)) -> ChatOut:
    try:
        data = ai.chat(user["user_id"], body.message, session_id=body.session_id)
    except AIServiceError as exc:
        status = exc.status_code if exc.status_code in PASS_THROUGH else 502
        raise HTTPException(status_code=status, detail=exc.detail)
    return ChatOut(session_id=data["session_id"], reply=data["reply"])
