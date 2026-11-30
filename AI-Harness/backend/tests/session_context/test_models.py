from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.session_context.models import SessionChunk, SessionContext, SessionContextError


def test_session_chunk_accepts_plain_text():
    chunk = SessionChunk("summary", "Discussed SWE.2 traceability gaps.")
    assert chunk.chunk_type == "summary" and chunk.text.startswith("Discussed")


@pytest.mark.parametrize("text", ["```x = 1```", "`inline code`", "![alt](img.png)", '<img src="a.png">'])
def test_session_chunk_rejects_code_or_image_text(text):
    with pytest.raises(SessionContextError):
        SessionChunk("summary", text)


def test_session_chunk_rejects_unknown_chunk_type():
    with pytest.raises(SessionContextError):
        SessionChunk("transcript", "some text")


def test_session_chunk_rejects_empty_text():
    with pytest.raises(SessionContextError):
        SessionChunk("summary", "   ")


def _context(created_at: datetime) -> SessionContext:
    return SessionContext("s1", "ws", created_at, (SessionChunk("summary", "main point"),))


def test_session_context_requires_at_least_one_chunk():
    with pytest.raises(SessionContextError):
        SessionContext("s1", "ws", datetime.now(timezone.utc), ())


def test_session_context_requires_session_id():
    with pytest.raises(SessionContextError):
        SessionContext("", "ws", datetime.now(timezone.utc), (SessionChunk("summary", "x"),))


def test_is_expired_just_under_24h_is_false():
    created_at = datetime.now(timezone.utc) - timedelta(hours=23, minutes=59)
    assert _context(created_at).is_expired() is False


def test_is_expired_just_over_24h_is_true():
    created_at = datetime.now(timezone.utc) - timedelta(hours=24, seconds=1)
    assert _context(created_at).is_expired() is True


def test_is_expired_accepts_an_explicit_now():
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    context = _context(created_at)
    assert context.is_expired(datetime(2026, 1, 1, 23, 59, tzinfo=timezone.utc)) is False
    assert context.is_expired(datetime(2026, 1, 2, 0, 1, tzinfo=timezone.utc)) is True
