"""Folder-per-session persistence for condensed session context (TASK-408):
one folder named after the session's close time, one JSON record inside
it, auto-expiring after 24 hours. Same atomic-write-under-lock convention
as `app.agents.storage` and `app.api.storage`.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import SessionChunk, SessionContext, SessionContextError

_lock = threading.Lock()
_FOLDER_TIME_FORMAT = "%Y-%m-%d_%H-%M-%S"
_RECORD_FILE = "context.json"


def session_folder_name(session_id: str, created_at: datetime) -> str:
    """`<date>_<time>_<short-id>`: sortable by close time, unique even when
    two sessions close within the same second."""
    if not session_id:
        raise SessionContextError("session_id must not be empty")
    return f"{created_at.strftime(_FOLDER_TIME_FORMAT)}_{session_id[:8]}"


def session_dir(base_dir: Path, session_id: str, created_at: datetime) -> Path:
    return Path(base_dir) / session_folder_name(session_id, created_at)


def save_session(base_dir: Path, context: SessionContext) -> Path:
    """Write `context` into its own timestamped folder under `base_dir`
    (overwrites if the same session is saved twice). Returns the folder."""
    folder = session_dir(base_dir, context.session_id, context.created_at)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / _RECORD_FILE
    payload = {
        "session_id": context.session_id,
        "workspace_id": context.workspace_id,
        "created_at": context.created_at.isoformat(),
        "chunks": [asdict(c) for c in context.chunks],
    }
    tmp = path.with_suffix(".tmp")
    with _lock:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    return folder


def load_session(folder: Path) -> SessionContext:
    path = Path(folder) / _RECORD_FILE
    if not path.exists():
        raise SessionContextError(f"{folder}: no session context file found")
    data = json.loads(path.read_text(encoding="utf-8"))
    chunks = tuple(SessionChunk(**c) for c in data["chunks"])
    created_at = datetime.fromisoformat(data["created_at"])
    return SessionContext(data["session_id"], data["workspace_id"], created_at, chunks)


def list_session_dirs(base_dir: Path) -> list[Path]:
    base = Path(base_dir)
    if not base.exists():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and (p / _RECORD_FILE).exists())


def purge_expired_sessions(base_dir: Path, now: datetime | None = None) -> list[str]:
    """Delete every session folder whose 24-hour retention has elapsed;
    returns the session_ids removed. A folder whose record cannot be read
    is treated as expired too, so a corrupt record is not left on disk
    forever just because it cannot be parsed - retention here is a hard
    ceiling, not best-effort."""
    now = now or datetime.now(timezone.utc)
    removed: list[str] = []
    for folder in list_session_dirs(base_dir):
        try:
            context = load_session(folder)
        except (SessionContextError, ValueError, KeyError, OSError):
            expired, session_id = True, folder.name
        else:
            expired, session_id = context.is_expired(now), context.session_id
        if expired:
            shutil.rmtree(folder, ignore_errors=True)
            removed.append(session_id)
    return removed
