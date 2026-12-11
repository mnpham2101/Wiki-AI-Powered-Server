"""The one place consent decides whether a session's condensed context is
ever written to disk (TASK-408). Call `close_session` once per session
close; a declined or missing consent writes nothing at all.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from .condense import SessionTurn, build_session_chunks
from .models import SessionContext
from .storage import save_session


def close_session(
    base_dir: Path,
    workspace_id: str,
    turns: Sequence[SessionTurn],
    *,
    consent: bool,
    session_id: str = "",
    created_at: datetime | None = None,
) -> SessionContext | None:
    """Condense `turns` and persist them under `base_dir`, but only when
    `consent` is True. Returns the saved `SessionContext`, or `None` when
    consent was withheld (nothing is written in that case) or there are no
    turns to condense."""
    if not consent or not turns:
        return None
    context = SessionContext(
        session_id=session_id or uuid.uuid4().hex,
        workspace_id=workspace_id,
        created_at=created_at or datetime.now(timezone.utc),
        chunks=tuple(build_session_chunks(turns)),
    )
    save_session(base_dir, context)
    return context
