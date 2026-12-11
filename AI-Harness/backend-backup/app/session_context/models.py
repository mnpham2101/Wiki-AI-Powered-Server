"""Types for per-session condensed context (TASK-408).

A session's context is stored only with explicit user consent (see
`service.close_session`), in its own timestamped folder (see `storage.py`),
and expires after 24 hours. Content is restricted to two chunk kinds - a
`SessionChunk` refuses to hold anything that looks like code or an image,
so that restriction cannot be bypassed by a caller that forgot to sanitize
first.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

ChunkType = Literal["summary", "reference"]
RETENTION = timedelta(hours=24)

# Mirrors the stripping patterns in `sanitize.py`; kept local (not imported)
# so this module has no dependency on it - a chunk must reject forbidden
# content on its own, regardless of whether a caller sanitized first.
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


class SessionContextError(ValueError):
    """A session context chunk or record was built or read with bad data."""


def _looks_like_code_or_image(text: str) -> bool:
    return bool(
        _FENCED_CODE_RE.search(text)
        or _INLINE_CODE_RE.search(text)
        or _MD_IMAGE_RE.search(text)
        or _HTML_IMG_RE.search(text)
    )


@dataclass(frozen=True)
class SessionChunk:
    """One condensed, unambiguous piece of a session's context. `summary`
    chunks state the main points reached in the session; `reference` chunks
    point at the AUTOSAR material (website or local PDF) the session relied
    on - never the material's own content."""

    chunk_type: ChunkType
    text: str

    def __post_init__(self) -> None:
        if self.chunk_type not in ("summary", "reference"):
            raise SessionContextError(f"unknown chunk_type {self.chunk_type!r}; use 'summary' or 'reference'")
        if not self.text or not self.text.strip():
            raise SessionContextError("chunk text must not be empty")
        if _looks_like_code_or_image(self.text):
            raise SessionContextError("chunk text must not contain code snippets or images")


@dataclass(frozen=True)
class SessionContext:
    """A full, persisted record for one closed session."""

    session_id: str
    workspace_id: str
    created_at: datetime
    chunks: tuple[SessionChunk, ...]

    def __post_init__(self) -> None:
        if not self.session_id:
            raise SessionContextError("session_id must not be empty")
        if not self.chunks:
            raise SessionContextError("a session context must have at least one chunk")

    @property
    def expires_at(self) -> datetime:
        return self.created_at + RETENTION

    def is_expired(self, now: datetime | None = None) -> bool:
        return (now or datetime.now(timezone.utc)) >= self.expires_at
