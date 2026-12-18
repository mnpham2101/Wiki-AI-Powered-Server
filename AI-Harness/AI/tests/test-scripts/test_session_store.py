import re

import pytest

from ai_service.llm.fakes import FakeOpenAIClient
from ai_service.llm.sessions import SessionNotFoundError, SessionStore


def make_store(replies=None):
    return SessionStore(FakeOpenAIClient(replies=replies), "gpt-4o-mini")


def test_new_session_gets_short_hex_id(caplog):
    caplog.set_level("INFO")
    session = make_store().get_or_create(None, owner_id="alice")
    assert re.fullmatch(r"[0-9a-f]{12}", session.session_id)
    assert f"event=chat.session_created session={session.session_id} owner=alice" in caplog.text


def test_same_id_and_owner_returns_same_session():
    store = make_store()
    s = store.get_or_create(None, "alice")
    assert store.get_or_create(s.session_id, "alice") is s and len(store) == 1


def test_unknown_id_raises():
    with pytest.raises(SessionNotFoundError):
        make_store().get_or_create("doesnotexist", "alice")


def test_other_users_session_is_not_found(caplog):
    store = make_store()
    s = store.get_or_create(None, "alice")
    with pytest.raises(SessionNotFoundError):
        store.get_or_create(s.session_id, "bob")
    assert f"event=chat.session_not_found session={s.session_id} owner=bob" in caplog.text


def test_two_sessions_keep_separate_history():
    store = make_store(replies=["a1", "b1"])
    a = store.get_or_create(None, "alice")
    b = store.get_or_create(None, "alice")
    a.ask("fact for A only")
    b.ask("question for B")
    assert [m["content"] for m in b.messages[1:]] == ["question for B", "b1"]
    assert len(a.messages) == 3 and len(b.messages) == 3
