import logging
import os
import sqlite3
import uuid
from pathlib import Path

from app.errors import BadRequest, Conflict, Forbidden, NotFound, TooLarge
from app.files import repo
from app.workspace import (archive_dir, display_path, ensure_user_dirs, now_iso,
                           safe_filename, split_version, uploads_dir, user_dir, version_key)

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
    base, doc_version = split_version(name)
    ext = Path(name).suffix.lower()
    if any((split_version(d["filename"])[0], Path(d["filename"]).suffix.lower()) == (base, ext)
           for d in repo.list_by_owner(conn, owner["user_id"])):
        raise Conflict(f"{name} already exists; use PUT /api/files/{{doc_id}} to replace it")
    ensure_user_dirs(root, owner["user_id"])
    target = uploads_dir(root, owner["user_id"]) / name
    target.write_bytes(data)
    now = now_iso()
    doc = {"doc_id": uuid.uuid4().hex[:12], "owner_id": owner["user_id"], "filename": name, "version": 1,
           "doc_version": doc_version,
           "path": display_path(root, target), "size_bytes": len(data), "status": "uploaded",
           "created_at": now, "updated_at": now}
    repo.insert(conn, doc)
    log.info("event=file.uploaded user=%s doc_id=%s filename=%s version=1 size=%d path=%s doc_version=%s",
             owner["user_id"], doc["doc_id"], name, len(data), doc["path"], doc_version)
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
    old_base, old_ver = split_version(doc["filename"])
    new_base, new_ver = split_version(incoming)
    stored, doc_version, archive_tag = doc["filename"], doc["doc_version"], doc["version"]
    if old_ver is not None:
        if new_ver is None or new_base != old_base:
            raise BadRequest(f"replacement must be named {old_base}_v<version>{Path(doc['filename']).suffix}")
        if version_key(new_ver) <= version_key(old_ver):
            raise Conflict(f"version {new_ver} is not newer than {old_ver}")
        stored, doc_version, archive_tag = incoming, new_ver, old_ver
    elif new_ver is not None and new_base == old_base:
        stored, doc_version = incoming, new_ver
    uploads = uploads_dir(root, owner["user_id"])
    current = uploads / doc["filename"]
    archived = archive_dir(root, owner["user_id"], archive_tag) / doc["filename"]
    archived.parent.mkdir(parents=True, exist_ok=True)
    os.replace(current, archived)
    target = uploads / stored
    target.write_bytes(data)
    new_version = doc["version"] + 1
    repo.apply_replace(conn, doc_id, stored, display_path(root, target), new_version, doc_version,
                       len(data), now_iso())
    log.info("event=file.replaced user=%s doc_id=%s filename=%s version=%d doc_version=%s archived=%s "
             "source_name=%s", owner["user_id"], doc_id, stored, new_version, doc_version,
             display_path(root, archived), incoming)
    return repo.get(conn, doc_id)


def delete(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str) -> None:
    doc = get_owned(conn, owner, doc_id)
    (uploads_dir(root, owner["user_id"]) / doc["filename"]).unlink(missing_ok=True)
    base, ext = split_version(doc["filename"])[0], Path(doc["filename"]).suffix.lower()
    for old in (user_dir(root, owner["user_id"]) / "archive").glob("v*/*"):
        if old.is_file() and (split_version(old.name)[0], old.suffix.lower()) == (base, ext):
            old.unlink()
    repo.delete(conn, doc_id)
    log.info("event=file.deleted user=%s doc_id=%s filename=%s", owner["user_id"], doc_id, doc["filename"])
