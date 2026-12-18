import logging

import openai
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_service.api.auth import verified_user
from ai_service.config import get_settings
from ai_service.llm.client import LLMNotConfiguredError, error_code, get_openai_client
from ai_service.llm.sessions import SessionNotFoundError, SessionStore

log = logging.getLogger("ai.chat")
router = APIRouter(prefix="/ai", tags=["chat"])
_store: SessionStore | None = None


class ChatIn(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)


class ChatOut(BaseModel):
    session_id: str
    reply: str
    turns: int


def get_session_store() -> SessionStore:
    global _store
    if _store is None:
        s = get_settings()
        try:
            _store = SessionStore(get_openai_client(settings=s), s.chat_model)
        except LLMNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
    return _store


def reset_session_store() -> None:
    global _store
    _store = None


def _to_http(exc: Exception, model: str) -> HTTPException:
    if isinstance(exc, SessionNotFoundError):
        return HTTPException(404, "session not found")
    if isinstance(exc, openai.AuthenticationError):
        return HTTPException(502, "LLM provider rejected the API key")
    if isinstance(exc, openai.PermissionDeniedError):
        if error_code(exc, "chat", model) == "budget_exhausted":
            return HTTPException(503, "LLM error 403: budget exhausted")
        return HTTPException(502, "LLM error 403: key not permitted for this model")
    if isinstance(exc, openai.RateLimitError):
        return HTTPException(503, "LLM provider is rate limiting; retry later")
    if isinstance(exc, openai.APIConnectionError):
        return HTTPException(503, "LLM provider unreachable")
    if isinstance(exc, openai.APIStatusError):
        return HTTPException(502, f"LLM provider error {exc.status_code}")
    return HTTPException(502, "LLM provider error")


@router.post("/chat", response_model=ChatOut)
def chat(body: ChatIn, user_id: str = Depends(verified_user),
         store: SessionStore = Depends(get_session_store)) -> ChatOut:
    # user_id is listed first on purpose: an unverified caller gets 401 before the store (and the LLM key) is touched
    try:
        session = store.get_or_create(body.session_id, owner_id=user_id)
        reply = session.ask(body.message)
    except (SessionNotFoundError, openai.OpenAIError) as exc:
        err = _to_http(exc, store.model)
        log.warning("event=chat.failed session=%s owner=%s status=%d detail=%s",
                    body.session_id or "new", user_id, err.status_code, err.detail)
        raise err from exc
    return ChatOut(session_id=session.session_id, reply=reply, turns=session.turns)
