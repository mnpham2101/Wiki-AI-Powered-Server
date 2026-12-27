import mimetypes

from fastapi import APIRouter, Depends, Response

from app.ai_client import AIClient, get_ai_client
from app.curation import service
from app.curation.core_embed import embed_accepted
from app.curation.schemas import CurationOut, ReviewIn, ReviewRequestIn
from app.deps import current_user, get_app_settings, get_db, require_roles

router = APIRouter(tags=["curation"])
curator_only = require_roles("knowledge_curator")


@router.post("/api/files/{doc_id}/curation", status_code=201, response_model=CurationOut)
def request_review(doc_id: str, body: ReviewRequestIn | None = None, user=Depends(current_user), db=Depends(get_db),
                   s=Depends(get_app_settings)):
    return service.request_review(db, s.knowledge_root, user, doc_id, body.core_version if body else None)


@router.get("/api/curation", response_model=list[CurationOut])
def list_pending(curator=Depends(curator_only), db=Depends(get_db)):
    return service.list_pending(db, curator)


@router.get("/api/curation/{doc_id}/content")
def get_content(doc_id: str, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    rec, data = service.read_snapshot(db, s.knowledge_root, curator, doc_id)
    media_type = mimetypes.guess_type(rec["filename"])[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers={
        "X-Doc-Version": str(rec["version"]),
        "X-Core-Version": rec["core_version"],
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="{rec["filename"]}"',
    })


@router.post("/api/curation/{doc_id}/accept", response_model=CurationOut)
def accept(doc_id: str, body: ReviewIn, curator=Depends(curator_only), db=Depends(get_db),
           s=Depends(get_app_settings), ai: AIClient = Depends(get_ai_client)):
    rec = service.decide(db, s.knowledge_root, curator, doc_id, accept=True, reason=body.reason)
    embed_accepted(db, ai, rec)
    return rec


@router.post("/api/curation/{doc_id}/reject", response_model=CurationOut)
def reject(doc_id: str, body: ReviewIn, curator=Depends(curator_only), db=Depends(get_db), s=Depends(get_app_settings)):
    return service.decide(db, s.knowledge_root, curator, doc_id, accept=False, reason=body.reason)
