import logging
import re
import shutil
import sqlite3
from pathlib import Path

from app.curation import repo
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.files.service import get_owned
from app.workspace import (core_kb_dir, curation_dir, display_path, now_iso, read_json,
                           split_version, uploads_dir, write_json)

log = logging.getLogger("backend.curation")
REVIEW_FILE = "review.json"
REGISTRY_FILE = "registry.json"
CURATOR_ROLE = "knowledge_curator"
CORE_VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


def validate_core_version(v: str) -> str:
    if not isinstance(v, str) or len(v) > 20 or not CORE_VERSION_RE.match(v):
        raise BadRequest(f"invalid core_version {v!r}: use digits separated by dots, e.g. 11.12 (max 20 chars)")
    return v


def core_base_name(filename: str) -> str:
    return split_version(filename)[0]


def core_filename(filename: str, core_version: str) -> str:
    return f"{core_base_name(filename)}_v{core_version}{Path(filename).suffix}"


def _with_core_name(rec: dict | None) -> dict | None:
    if rec is not None:
        rec["core_filename"] = core_filename(rec["filename"], rec["core_version"])
    return rec


def _get(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    return _with_core_name(repo.get(conn, doc_id))


def _review_json(rec: dict) -> dict:
    return {"doc_id": rec["doc_id"], "owner_id": rec["owner_id"], "filename": rec["filename"],
            "version": rec["version"], "core_version": rec["core_version"],
            "core_filename": rec["core_filename"], "decision": rec["status"],
            "reviewer_id": rec["reviewer_id"], "reason": rec["reason"], "core_path": rec["core_path"],
            "requested_at": rec["created_at"], "reviewed_at": rec["reviewed_at"]}


def request_review(conn: sqlite3.Connection, root: Path, owner: dict, doc_id: str,
                   core_version: str | None = None) -> dict:
    doc = get_owned(conn, owner, doc_id)
    doc_version = doc["doc_version"]
    if core_version is None:
        if doc_version is None:
            raise BadRequest("core_version is required: the filename has no _v<version> suffix")
        core_version = doc_version
    validate_core_version(core_version)
    if doc_version is not None and core_version != doc_version:
        raise BadRequest(f"core_version {core_version} does not match the document version {doc_version}")
    existing = repo.get(conn, doc_id)
    if existing and existing["status"] == "pending":
        raise Conflict("a review is already pending for this document")
    folder = curation_dir(root, owner["user_id"], doc_id)
    if folder.exists():
        shutil.rmtree(folder)                                 # re-request after a decision: start clean
    folder.mkdir(parents=True)
    shutil.copy2(uploads_dir(root, owner["user_id"]) / doc["filename"], folder / doc["filename"])
    repo.upsert_pending(conn, doc_id, owner["user_id"], doc["version"], core_version, doc["filename"], now_iso())
    rec = _get(conn, doc_id)
    write_json(folder / REVIEW_FILE, _review_json(rec))
    log.info("event=curation.requested user=%s doc_id=%s filename=%s version=%d core_version=%s "
             "core_filename=%s folder=%s", owner["user_id"], doc_id, doc["filename"], doc["version"],
             core_version, rec["core_filename"], display_path(root, folder))
    return rec


def list_pending(conn: sqlite3.Connection, curator: dict) -> list[dict]:
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    items = [_with_core_name(r) for r in repo.list_pending(conn)]
    log.info("event=curation.listed user=%s count=%d", curator["user_id"], len(items))
    return items


def _register_core(root: Path, entry: dict) -> None:
    path = core_kb_dir(root) / REGISTRY_FILE
    registry = read_json(path) if path.exists() else {"documents": []}
    docs = [d for d in registry["documents"] if d["filename"] != entry["filename"]]
    for d in docs:
        if d["base_name"] == entry["base_name"]:
            d["current"] = False
    registry["documents"] = docs + [entry]
    write_json(path, registry)


def read_snapshot(conn: sqlite3.Connection, root: Path, curator: dict, doc_id: str) -> tuple[dict, bytes]:
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    rec = _get(conn, doc_id)
    if rec is None:
        raise NotFound("no review request for this document")
    data = (curation_dir(root, rec["owner_id"], doc_id) / rec["filename"]).read_bytes()
    log.info("event=curation.content_read reviewer=%s doc_id=%s core_version=%s bytes=%d",
             curator["user_id"], doc_id, rec["core_version"], len(data))
    return rec, data


def decide(conn: sqlite3.Connection, root: Path, curator: dict, doc_id: str, accept: bool, reason: str = "") -> dict:
    if curator["role"] != CURATOR_ROLE:
        raise Forbidden("only knowledge_curator reviews documents")
    rec = _get(conn, doc_id)
    if rec is None:
        raise NotFound("no review request for this document")
    if rec["owner_id"] == curator["user_id"]:
        raise Forbidden("the uploader cannot review their own document")
    if rec["status"] != "pending":
        raise Conflict(f"review already {rec['status']}")
    folder = curation_dir(root, rec["owner_id"], doc_id)
    now = now_iso()
    core_path = None
    if accept:
        dest = core_kb_dir(root) / rec["core_filename"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(folder / rec["filename"], dest)
        core_path = display_path(root, dest)
        _register_core(root, {
            "filename": rec["core_filename"], "base_name": core_base_name(rec["filename"]),
            "core_version": rec["core_version"], "current": True, "core_path": core_path,
            "source_doc_id": doc_id, "source_owner_id": rec["owner_id"],
            "source_filename": rec["filename"], "file_version": rec["version"],
            "accepted_by": curator["user_id"], "accepted_at": now})
    status = "accepted" if accept else "rejected"
    repo.decide(conn, doc_id, status, curator["user_id"], reason, core_path, now)
    rec = _get(conn, doc_id)
    write_json(folder / REVIEW_FILE, _review_json(rec))
    if accept:
        log.info("event=curation.accepted reviewer=%s doc_id=%s owner=%s version=%d core_version=%s core_path=%s",
                 curator["user_id"], doc_id, rec["owner_id"], rec["version"], rec["core_version"], core_path)
    else:
        log.info("event=curation.rejected reviewer=%s doc_id=%s owner=%s version=%d core_version=%s reason=%r",
                 curator["user_id"], doc_id, rec["owner_id"], rec["version"], rec["core_version"], reason)
    return rec
