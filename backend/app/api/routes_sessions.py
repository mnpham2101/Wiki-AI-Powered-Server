"""Close-session route (TASK-506): the HTTP face of the consent-gated
`app.session_context.close_session` (TASK-408)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.session_context.condense import SessionSource, SessionTurn
from app.session_context.models import SessionContextError
from app.session_context.service import close_session

from .errors import ApiError
from .routes_files import check_ids
from .schemas import CloseSessionRequest, CloseSessionResponse

router = APIRouter()


def session_contexts_dir(settings):
    return settings.data_dir / "session_contexts"


@router.post("/api/sessions/close", response_model=CloseSessionResponse)
def close_chat_session(request: Request, body: CloseSessionRequest) -> CloseSessionResponse:
    check_ids(body.workspace_id)
    turns = [
        SessionTurn(
            question=t.question,
            answer=t.answer,
            sources=tuple(SessionSource(s.source_filename, s.heading_path, s.url) for s in t.sources),
        )
        for t in body.turns
    ]
    settings = request.app.state.deps.settings
    try:
        context = close_session(
            session_contexts_dir(settings),
            body.workspace_id,
            turns,
            consent=body.consent,
            session_id=body.session_id,
        )
    except SessionContextError as exc:
        raise ApiError(400, "invalid_session", str(exc)) from exc
    if context is None:
        return CloseSessionResponse(saved=False)
    return CloseSessionResponse(
        saved=True, session_id=context.session_id, expires_at=context.expires_at.isoformat()
    )
