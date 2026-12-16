import json

import pytest

from app.errors import BadRequest, Conflict, Forbidden
from app.users import service

ADMIN = {"user_id": "admin", "role": "system_admin"}
WS_ADMIN = {"user_id": "wsa", "role": "workspace_admin"}


def test_create_user_writes_row_profile_and_folders(db, env, caplog):
    caplog.set_level("INFO")
    out = service.create_user(db, env.knowledge, ADMIN, "alice", "Alice Nguyen", "editor")
    row = db.execute("SELECT * FROM users WHERE user_id='alice'").fetchone()
    assert (row["display_name"], row["role"]) == ("Alice Nguyen", "editor")
    base = env.knowledge / "User-Workspace" / "alice"
    profile = json.loads((base / "profile.json").read_text(encoding="utf-8"))
    assert profile == {**out, "created_by": "admin"}
    assert profile["workspace_path"] == "Knowledge/User-Workspace/alice"
    assert sorted(p.name for p in base.iterdir()) == ["archive", "curation", "profile.json", "uploads"]
    assert "event=user.created actor=admin user=alice role=editor workspace=Knowledge/User-Workspace/alice" in caplog.text


def test_workspace_admin_cannot_create_privileged_roles(db, env):
    for role in ("knowledge_curator", "workspace_admin", "system_admin"):
        with pytest.raises(Forbidden):
            service.create_user(db, env.knowledge, WS_ADMIN, "carol", "Carol", role)
    assert service.create_user(db, env.knowledge, WS_ADMIN, "dave", "Dave", "viewer")["role"] == "viewer"


def test_editor_cannot_create_users(db, env):
    with pytest.raises(Forbidden):
        service.create_user(db, env.knowledge, {"user_id": "bob", "role": "editor"}, "eve", "Eve", "viewer")


def test_duplicate_and_invalid_ids(db, env):
    service.create_user(db, env.knowledge, ADMIN, "alice", "Alice", "editor")
    with pytest.raises(Conflict):
        service.create_user(db, env.knowledge, ADMIN, "alice", "Alice 2", "editor")
    with pytest.raises(BadRequest):
        service.create_user(db, env.knowledge, ADMIN, "test-docs", "Reserved", "editor")


def test_delete_user_removes_row_and_folder(db, env, caplog):
    caplog.set_level("INFO")
    service.create_user(db, env.knowledge, ADMIN, "alice", "Alice", "editor")
    service.delete_user(db, env.knowledge, ADMIN, "alice")
    assert db.execute("SELECT COUNT(*) FROM users WHERE user_id='alice'").fetchone()[0] == 0
    assert not (env.knowledge / "User-Workspace" / "alice").exists()
    assert "event=user.deleted actor=admin user=alice role=editor folder_removed=True" in caplog.text


def test_workspace_admin_cannot_remove_curator_and_nobody_removes_self(db, env):
    service.create_user(db, env.knowledge, ADMIN, "carol", "Carol", "knowledge_curator")
    with pytest.raises(Forbidden):
        service.delete_user(db, env.knowledge, WS_ADMIN, "carol")
    with pytest.raises(BadRequest):
        service.delete_user(db, env.knowledge, ADMIN, "admin")
