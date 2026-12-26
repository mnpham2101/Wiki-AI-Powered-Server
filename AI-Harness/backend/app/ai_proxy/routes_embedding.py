import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.deps import current_user, get_db
from app.files import repo
from app.files.service import get_owned
from app.workspace import now_iso

log = logging.getLogger("backend.files")
router = APIRouter(prefix="/api", tags=["embedding"])


@router.post("/files/{doc_id}/approve-embedding")
def approve_embedding(doc_id: str, user: dict = Depends(current_user), db: sqlite3.Connection = Depends(get_db),
                      ai: AIClient = Depends(get_ai_client)):
    doc = get_owned(db, user, doc_id)
    log.info("event=file.embedding_approved user=%s doc_id=%s version=%d", doc["owner_id"], doc_id, doc["version"])
    try:
        result = ai.embed_document(doc["owner_id"], doc_id, doc["version"], doc["filename"])
    except AIServiceError as exc:
        repo.set_status(db, doc_id, "failed", now_iso())
        log.warning("event=file.embedding_failed user=%s doc_id=%s error=%s", doc["owner_id"], doc_id, exc)
        raise HTTPException(status_code=502, detail="embedding failed")
    repo.set_status(db, doc_id, "embedded", now_iso())
    log.info("event=file.embedded user=%s doc_id=%s version=%d chunks=%d",
             doc["owner_id"], doc_id, doc["version"], result["chunk_count"])
    return {"doc_id": doc_id, "version": doc["version"], "status": "embedded", "chunk_count": result["chunk_count"]}
