import json
import sqlite3

from tests.helpers import hdr


def test_admin_adds_user_profile_stored_on_server(client, env, caplog):
    caplog.set_level("INFO")
    r = client.post("/api/users", headers=hdr("admin"),
                    json={"user_id": "alice", "display_name": "Alice Nguyen", "role": "editor"})
    assert r.status_code == 201
    assert r.json()["workspace_path"] == "Knowledge/User-Workspace/alice"
    with sqlite3.connect(env.db_path) as fresh:                      # read back from the .db file itself
        assert fresh.execute("SELECT role FROM users WHERE user_id='alice'").fetchone() == ("editor",)
    profile = json.loads((env.knowledge / "User-Workspace" / "alice" / "profile.json").read_text(encoding="utf-8"))
    assert profile["display_name"] == "Alice Nguyen" and profile["created_by"] == "admin"
    assert "event=user.created actor=admin user=alice role=editor" in caplog.text


def test_role_rules_over_http(client, add_user, caplog):
    caplog.set_level("INFO")
    add_user("wsa", "workspace_admin"); add_user("bob", "editor")
    body = {"user_id": "carol", "display_name": "Carol", "role": "knowledge_curator"}
    assert client.post("/api/users", headers=hdr("wsa"), json=body).status_code == 403
    assert client.post("/api/users", headers=hdr("bob"), json=body).status_code == 403
    assert "event=auth.denied user=bob role=editor" in caplog.text
    assert client.post("/api/users", headers=hdr("admin"), json=body).status_code == 201
    assert client.post("/api/users", headers=hdr("wsa"),
                       json={"user_id": "dave", "display_name": "Dave", "role": "viewer"}).status_code == 201


def test_auth_and_validation_errors(client):
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=hdr("ghost")).status_code == 401
    ok = {"user_id": "alice", "display_name": "Alice", "role": "editor"}
    assert client.post("/api/users", headers=hdr("admin"), json=ok).status_code == 201
    assert client.post("/api/users", headers=hdr("admin"), json=ok).status_code == 409
    assert client.post("/api/users", headers=hdr("admin"), json={**ok, "user_id": "Bad Id!"}).status_code == 400
    assert client.post("/api/users", headers=hdr("admin"), json={**ok, "user_id": "zed", "role": "owner"}).status_code == 422


def test_list_and_get(client, add_user):
    add_user("bob", "editor"); add_user("eve", "viewer")
    ids = [u["user_id"] for u in client.get("/api/users", headers=hdr("admin")).json()]
    assert {"admin", "bob", "eve"} <= set(ids)
    assert client.get("/api/users/bob", headers=hdr("bob")).status_code == 200
    assert client.get("/api/users/eve", headers=hdr("bob")).status_code == 403
    assert client.get("/api/users", headers=hdr("bob")).status_code == 403


def test_admin_removes_user_row_and_folder(client, env, caplog):
    caplog.set_level("INFO")
    client.post("/api/users", headers=hdr("admin"), json={"user_id": "alice", "display_name": "Alice", "role": "editor"})
    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 204
    assert not (env.knowledge / "User-Workspace" / "alice").exists()
    with sqlite3.connect(env.db_path) as fresh:
        assert fresh.execute("SELECT COUNT(*) FROM users WHERE user_id='alice'").fetchone() == (0,)
    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 404
    assert client.delete("/api/users/admin", headers=hdr("admin")).status_code == 400
    assert "event=user.deleted actor=admin user=alice role=editor folder_removed=True" in caplog.text
