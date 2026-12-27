import logging
import sqlite3

from app.ai_client import AIClient, AIServiceError

log = logging.getLogger("backend.curation")


def embed_accepted(db: sqlite3.Connection, ai: AIClient, rec: dict) -> dict | None:
    """Embed an accepted document into core_kb. Never raises: the curation decision is already stored."""
    row = db.execute("SELECT version FROM documents WHERE doc_id = ?", (rec["doc_id"],)).fetchone()
    if row is None or row["version"] != rec["version"]:
        # The AI service reads the CURRENT upload; if the owner replaced it after requesting review,
        # that content is not what the curator approved (P1A E3 snapshot), so it must not enter core_kb.
        log.warning("event=curation.core_embed_skipped doc_id=%s reviewed_version=%d current_version=%s reason=version_changed",
                    rec["doc_id"], rec["version"], row["version"] if row else "-")
        return None
    try:
        out = ai.embed_document("", rec["doc_id"], rec["version"], rec["filename"],
                                owner_type="core", source_user_id=rec["owner_id"])
    except AIServiceError as exc:
        log.warning("event=curation.core_embed_failed doc_id=%s status=%d detail=%s", rec["doc_id"], exc.status_code, exc.detail)
        return None
    log.info("event=curation.core_embedded doc_id=%s version=%d collection=%s chunks=%d",
             rec["doc_id"], rec["version"], out["collection"], out["chunk_count"])
    return out
