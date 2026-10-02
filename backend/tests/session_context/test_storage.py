from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.session_context.models import SessionChunk, SessionContext
from app.session_context.storage import (
    list_session_dirs,
    load_session,
    purge_expired_sessions,
    save_session,
    session_dir,
    session_folder_name,
)

CREATED_AT = datetime(2026, 10, 2, 14, 30, 5, tzinfo=timezone.utc)


def _context(session_id="abcdef1234567890", created_at=CREATED_AT, workspace_id="ws"):
    return SessionContext(session_id, workspace_id, created_at, (SessionChunk("summary", "main point"),))


def test_session_folder_name_is_sortable_by_close_time_with_a_short_id_suffix():
    name = session_folder_name("abcdef1234567890", CREATED_AT)
    assert name == "2026-10-02_14-30-05_abcdef12"


def test_save_and_load_round_trips(tmp_path):
    context = _context()
    folder = save_session(tmp_path, context)
    assert folder == session_dir(tmp_path, context.session_id, context.created_at)

    reloaded = load_session(folder)
    assert reloaded.session_id == context.session_id
    assert reloaded.workspace_id == context.workspace_id
    assert reloaded.created_at == context.created_at
    assert reloaded.chunks[0].text == "main point"


def test_save_session_overwrites_the_same_session(tmp_path):
    context = _context()
    save_session(tmp_path, context)
    updated = SessionContext(
        context.session_id, context.workspace_id, context.created_at, (SessionChunk("summary", "updated point"),)
    )
    folder = save_session(tmp_path, updated)
    assert load_session(folder).chunks[0].text == "updated point"


def test_list_session_dirs_is_empty_for_a_missing_base_dir(tmp_path):
    assert list_session_dirs(tmp_path / "does_not_exist") == []


def test_list_session_dirs_ignores_unrelated_folders(tmp_path):
    save_session(tmp_path, _context())
    (tmp_path / "not_a_session").mkdir()
    assert len(list_session_dirs(tmp_path)) == 1


def test_purge_expired_sessions_removes_only_expired_folders(tmp_path):
    fresh = _context("fresh000", created_at=datetime.now(timezone.utc) - timedelta(hours=1))
    stale = _context("stale000", created_at=datetime.now(timezone.utc) - timedelta(hours=25))
    save_session(tmp_path, fresh)
    save_session(tmp_path, stale)

    removed = purge_expired_sessions(tmp_path)

    assert removed == ["stale000"]
    remaining = [load_session(f).session_id for f in list_session_dirs(tmp_path)]
    assert remaining == ["fresh000"]


def test_purge_expired_sessions_removes_an_unreadable_folder(tmp_path):
    corrupt = tmp_path / "2020-01-01_00-00-00_deadbeef"
    corrupt.mkdir(parents=True)
    (corrupt / "context.json").write_text("not json", encoding="utf-8")

    removed = purge_expired_sessions(tmp_path)

    assert removed == ["2020-01-01_00-00-00_deadbeef"]
    assert not corrupt.exists()


def test_purge_expired_sessions_is_empty_when_nothing_is_expired(tmp_path):
    save_session(tmp_path, _context())
    assert purge_expired_sessions(tmp_path) == []
