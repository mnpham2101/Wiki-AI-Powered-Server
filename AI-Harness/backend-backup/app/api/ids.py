"""Workspace and process id rules, applied at the HTTP boundary (TASK-303).

Same rules as `app.ingestion.pipeline._validate_ids`, but ids are rejected here
(400) before any file or store is touched, never rewritten.
"""
from __future__ import annotations

import re

_WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_PROCESS_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")  # ASPICE ids such as SWE.1


def validate_workspace_id(value: str) -> str:
    if not _WORKSPACE_ID_RE.match(value or ""):
        raise ValueError("invalid workspace_id: use letters, digits, '_' or '-' (max 64, start with a letter or digit)")
    return value


def validate_process_id(value: str | None) -> str:
    """Optional: None or empty means no process. Returns the id ('' if none)."""
    if not value:
        return ""
    if not _PROCESS_ID_RE.match(value):
        raise ValueError("invalid process_id: use letters, digits, '_', '-' or '.' (max 64, start with a letter or digit)")
    return value
