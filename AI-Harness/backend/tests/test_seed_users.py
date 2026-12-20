from app.users.seed import seed_default_users

EXPECTED = {"admin": "system_admin", "curator": "knowledge_curator",
            "editor": "editor", "viewer": "viewer"}


def test_defaults_are_seeded_with_roles(client, db):
    assert dict(db.execute("SELECT user_id, role FROM users").fetchall()) == EXPECTED


def test_seeding_twice_changes_nothing(client, db, env):
    db.execute("UPDATE users SET role='viewer' WHERE user_id='editor'"); db.commit()
    seed_default_users(db, env.knowledge, "admin")
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
    assert db.execute("SELECT role FROM users WHERE user_id='editor'").fetchone()[0] == "viewer"


def test_seeded_user_gets_workspace_folders(client, env):
    assert (env.knowledge / "User-Workspace" / "curator" / "uploads").is_dir()


def test_every_default_user_can_read_itself_for_login(client):
    for user_id, role in EXPECTED.items():
        r = client.get(f"/api/users/{user_id}", headers={"X-User-Id": user_id})
        assert r.status_code == 200 and r.json()["role"] == role
