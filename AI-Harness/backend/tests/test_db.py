from app.db import connect, init_db

def test_init_creates_tables_and_seed_admin(tmp_path, caplog):
    caplog.set_level("INFO")
    conn = connect(tmp_path / "h.db")
    init_db(conn, "admin", tmp_path / "Knowledge")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "documents", "curation_requests"} <= names
    assert conn.execute("SELECT role FROM users WHERE user_id='admin'").fetchone()[0] == "system_admin"
    assert "event=db.initialized" in caplog.text

def test_init_is_idempotent(tmp_path):
    conn = connect(tmp_path / "h.db")
    init_db(conn, "admin", tmp_path); init_db(conn, "admin", tmp_path)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1