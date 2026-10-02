"""Raw-file storage and the per-workspace metadata index (TASK-303).

Layout (same as the README and the TASK-201 branch):
    <data_dir>/raw_docs/<workspace_id>/<uuid>__<safe_name>
    <data_dir>/metadata/<workspace_id>.json
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import BinaryIO

from .deps import Settings
from .errors import ApiError

CHUNK_BYTES = 1024 * 1024
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_lock = threading.Lock()


def safe_name(client_name: str) -> str:
    """Never trust the client file name: drop any directory part, replace
    unsafe characters."""
    base = Path(client_name.replace("\\", "/")).name
    cleaned = _UNSAFE.sub("_", base).strip(".") or "file"
    return cleaned[:120]


def save_upload(source: BinaryIO, settings: Settings, workspace_id: str, client_name: str) -> tuple[str, Path, int]:
    """Stream `source` to disk in 1 MB blocks, counting bytes.

    Returns (file_id, path, size). Past the size limit the partial file is
    removed and 413 is raised.
    """
    file_id = uuid.uuid4().hex
    folder = settings.raw_docs_dir / workspace_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{file_id}__{safe_name(client_name)}"
    size = 0
    try:
        with path.open("wb") as out:
            while block := source.read(CHUNK_BYTES):
                size += len(block)
                if size > settings.max_upload_bytes:
                    raise ApiError(413, "file_too_large", f"File exceeds the {settings.max_upload_mb} MB limit.")
                out.write(block)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return file_id, path, size


def _index_path(settings: Settings, workspace_id: str) -> Path:
    return settings.metadata_dir / f"{workspace_id}.json"


def list_files(settings: Settings, workspace_id: str) -> list[dict]:
    path = _index_path(settings, workspace_id)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    return payload if isinstance(payload, list) else []


def find_file(settings: Settings, workspace_id: str, file_id: str) -> tuple[dict, Path] | None:
    """The record and stored path for `file_id`, or None if unknown."""
    if not re.fullmatch(r"[0-9a-f]{32}", file_id):
        return None
    for record in list_files(settings, workspace_id):
        if record["file_id"] == file_id:
            matches = list((settings.raw_docs_dir / workspace_id).glob(f"{file_id}__*"))
            return (record, matches[0]) if matches else None
    return None


def add_file(settings: Settings, record: dict) -> None:
    path = _index_path(settings, record["workspace_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        records = list_files(settings, record["workspace_id"])
        records.append(record)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)


def update_file(settings: Settings, workspace_id: str, file_id: str, **changes: object) -> dict | None:
    """Apply `changes` (e.g. `status=`) to a file registry record and
    re-persist it; returns the updated record, or None if `file_id` is
    unknown. Used by the document review gate to flip a file's status once a
    human approves or rejects it (see `app.review.routes`)."""
    path = _index_path(settings, workspace_id)
    with _lock:
        records = list_files(settings, workspace_id)
        updated: dict | None = None
        for record in records:
            if record["file_id"] == file_id:
                record.update(changes)
                updated = record
                break
        if updated is not None:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        return updated


# -- workspaces (TASK-402) ---------------------------------------------------
# A workspace is identified by its metadata index file; an upload (add_file)
# creates it implicitly, create_workspace creates it explicitly as empty.

def list_workspaces(settings: Settings) -> list[str]:
    if not settings.metadata_dir.exists():
        return []
    result: list[str] = []
    for path in sorted(settings.metadata_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if isinstance(payload, list):
            result.append(path.stem)
    return result


def workspace_exists(settings: Settings, workspace_id: str) -> bool:
    index_path = _index_path(settings, workspace_id)
    raw_folder = settings.raw_docs_dir / workspace_id
    return index_path.exists() or raw_folder.exists()


def create_workspace(settings: Settings, workspace_id: str) -> None:
    """Idempotent: writes an empty index if one does not already exist."""
    path = _index_path(settings, workspace_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        if path.exists():
            return
        tmp = path.with_suffix(".tmp")
        tmp.write_text("[]", encoding="utf-8")
        os.replace(tmp, path)


def delete_workspace(settings: Settings, workspace_id: str) -> None:
    """Remove the metadata index and every raw file; vector cleanup is the caller's job."""
    with _lock:
        _index_path(settings, workspace_id).unlink(missing_ok=True)
    folder = settings.raw_docs_dir / workspace_id
    if folder.exists():
        shutil.rmtree(folder)
