import logging
import os
import sqlite3
import uuid
from pathlib import Path

from app.errors import BadRequest, Conflict, Forbidden, NotFound, TooLarge
from app.files import repo
from app.workspace import (archive_dir, display_path, ensure_user_dirs, now_iso,
                           safe_filename, uploads_dir, user_dir)

log = logging.getLogger("backend.files")
UPLOADER_ROLES = {"system_admin", "knowledge_curator", "workspace_admin", "editor"}
DEFAULT_MAX_BYTES = 20 * 1024 * 1024


def _check_payload(data: bytes, max_bytes: int) -> None:
    if not data:
        raise BadRequest("empty file")
    if len(data) > max_bytes:
        raise TooLarge(f"file is {len(data)} bytes; limit is {max_bytes}")


def get_owned(conn: sqlite3.Connection, owner: dict, doc_id: str) -> dict:
    """Document of this owner, or 404 (never reveals other users' documents)."""
    doc = repo.get(conn, doc_id)
    if doc is None or doc["owner_id"] != owner["user_id"]:
        raise NotFound("document not found")
    return doc


def upload(conn: sqlite3.Connection, root: Path, owner: dict, filename: str, data: bytes,
           max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    if owner["role"] not in UPLOADER_ROLES:
        raise Forbidden("viewers cannot upload documents")
    name = safe_filename(filename)
    _check_payload(data, max_bytes)
    if repo.find_by_filename(conn, owner["user_id"], name):
        raise Conflict(f"{name} already exists; use PUT /api/files/{{doc_id}} to replace it")
    ensure_user_dirs(root, owner["user_id"])
    target = uploads_dir(root, owner["user_id"]) / name
    target.write_bytes(data)
    now = now_iso()
    doc = {"doc_id": uuid.uuid4().hex[:12], "owner_id": owner["user_id"], "filename": name, "version": 1,
           "path": display_path(root, target), "size_bytes": len(data), "status": "uploaded",
           "created_at": now, "updated_at": now}
    repo.insert(conn, doc)
    log.info("event=file.uploaded user=%s doc_id=%s filename=%s version=1 size=%d path=%s",
             owner["user_id"], doc["doc_id"], name, len(data), doc["path"])
    return doc


def list_files(conn: sqlite3.Connection, owner: dict) -> list[dict]:
    docs = repo.list_by_owner(conn, owner["user_id"])
    log.info("event=file.listed user=%s count=%d", owner["user_id"], len(docs))
    return docs


def get_file(conn: sqlite3.Connection, owner: dict, doc_id: str) -> dict:
    doc = get_owned(conn, owner, doc_id)
    log.info("event=file.viewed user=%s doc_id=%s filename=%s version=%d",
             owner["user_id"], doc_id, doc["filename"], doc["version"])
    return doc


def read_content(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> tuple[dict, bytes]:
    doc = get_owned(conn, owner, doc_id)
    data = (uploads_dir(root, owner["user_id"]) / doc["filename"]).read_bytes()
    log.info("event=file.content_read user=%s doc_id=%s version=%d bytes=%d",
             owner["user_id"], doc_id, doc["version"], len(data))
    return doc, data


def replace(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str, filename: str, data: bytes,
            max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    doc = get_owned(conn, owner, doc_id)
    incoming = safe_filename(filename)
    if Path(incoming).suffix.lower() != Path(doc["filename"]).suffix.lower():
        raise BadRequest(f"replacement must keep the file type of {doc['filename']}")
    _check_payload(data, max_bytes)
    current = uploads_dir(root, owner["user_id"]) / doc["filename"]
    archived = archive_dir(root, owner["user_id"], doc["version"]) / doc["filename"]
    archived.parent.mkdir(parents=True, exist_ok=True)
    os.replace(current, archived)
    current.write_bytes(data)
    new_version = doc["version"] + 1
    repo.bump_version(conn, doc_id, new_version, len(data), now_iso())
    log.info("event=file.replaced user=%s doc_id=%s filename=%s version=%d archived=%s source_name=%s",
             owner["user_id"], doc_id, doc["filename"], new_version, display_path(root, archived), incoming)
    return repo.get(conn, doc_id)


def delete(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> None:
    doc = get_owned(conn, owner, doc_id)
    (uploads_dir(root, owner["user_id"]) / doc["filename"]).unlink(missing_ok=True)
    for old in (user_dir(root, owner["user_id"]) / "archive").glob(f"v*/{doc['filename']}"):
        old.unlink()
    repo.delete(conn, doc_id)
    log.info("event=file.deleted user=%s doc_id=%s filename=%s", owner["user_id"], doc_id, doc["filename"])
