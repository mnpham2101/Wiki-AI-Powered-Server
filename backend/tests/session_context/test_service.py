from __future__ import annotations

from datetime import datetime, timezone

from app.session_context.condense import SessionTurn
from app.session_context.service import close_session
from app.session_context.storage import list_session_dirs, load_session

TURNS = [SessionTurn("What is SWE.2?", "Software architectural design.")]


def test_close_session_writes_nothing_when_consent_is_false(tmp_path):
    result = close_session(tmp_path, "ws", TURNS, consent=False)
    assert result is None
    assert list_session_dirs(tmp_path) == []


def test_close_session_persists_when_consent_is_true(tmp_path):
    result = close_session(tmp_path, "ws", TURNS, consent=True, session_id="abc123")
    assert result is not None
    assert result.session_id == "abc123"

    [folder] = list_session_dirs(tmp_path)
    assert load_session(folder).chunks[0].chunk_type == "summary"


def test_close_session_is_a_noop_for_empty_turns_regardless_of_consent(tmp_path):
    assert close_session(tmp_path, "ws", [], consent=True) is None
    assert list_session_dirs(tmp_path) == []


def test_close_session_generates_a_session_id_when_none_given(tmp_path):
    result = close_session(tmp_path, "ws", TURNS, consent=True)
    assert result.session_id


def test_close_session_uses_the_given_created_at(tmp_path):
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = close_session(tmp_path, "ws", TURNS, consent=True, session_id="x1", created_at=created_at)
    assert result.created_at == created_at
