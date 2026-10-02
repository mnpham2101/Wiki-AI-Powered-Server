"""Session context storage (TASK-408).

A closed chat session is condensed into two kinds of chunk - a summary of
the main points and references to the AUTOSAR material behind them - and
persisted only with the user's explicit consent, in its own folder named
after the close time, for 24 hours. No image or code snippet is ever
stored.

Public API: `SessionChunk`, `SessionContext`, `SessionContextError`,
`SessionTurn`, `SessionSource`, `build_session_chunks`, `close_session`,
`purge_expired_sessions`.
"""
from .condense import SessionSource, SessionTurn, build_session_chunks, build_summary_chunk, extract_reference_chunks
from .models import SessionChunk, SessionContext, SessionContextError
from .sanitize import contains_code_or_image, strip_images_and_code
from .service import close_session
from .storage import list_session_dirs, load_session, purge_expired_sessions, save_session, session_dir

__all__ = [
    "SessionChunk",
    "SessionContext",
    "SessionContextError",
    "SessionSource",
    "SessionTurn",
    "build_session_chunks",
    "build_summary_chunk",
    "extract_reference_chunks",
    "contains_code_or_image",
    "strip_images_and_code",
    "close_session",
    "list_session_dirs",
    "load_session",
    "purge_expired_sessions",
    "save_session",
    "session_dir",
]
