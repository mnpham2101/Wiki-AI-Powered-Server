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

def test_init_adds_core_version_column_to_old_table(tmp_path):
    conn = connect(tmp_path / "h.db")
    conn.execute("CREATE TABLE curation_requests (doc_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, "
                 "version INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', reviewer_id TEXT, "
                 "reason TEXT, core_path TEXT, created_at TEXT NOT NULL, reviewed_at TEXT)")
    init_db(conn, "admin", tmp_path)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(curation_requests)")]
    assert "core_version" in cols

def test_init_adds_filename_column_to_old_curation_table(tmp_path):
    conn = connect(tmp_path / "h.db")
    conn.execute("CREATE TABLE curation_requests (doc_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, "
                 "version INTEGER NOT NULL, core_version TEXT, status TEXT NOT NULL DEFAULT 'pending', "
                 "reviewer_id TEXT, reason TEXT, core_path TEXT, created_at TEXT NOT NULL, reviewed_at TEXT)")
    init_db(conn, "admin", tmp_path)
    assert "filename" in [r[1] for r in conn.execute("PRAGMA table_info(curation_requests)")]

def test_init_adds_doc_version_column_to_old_table(tmp_path):
    conn = connect(tmp_path / "h.db")
    conn.execute("CREATE TABLE documents (doc_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, filename TEXT NOT NULL, "
                 "version INTEGER NOT NULL DEFAULT 1, path TEXT NOT NULL, size_bytes INTEGER NOT NULL, "
                 "status TEXT NOT NULL DEFAULT 'uploaded', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    init_db(conn, "admin", tmp_path)
    assert "doc_version" in [r[1] for r in conn.execute("PRAGMA table_info(documents)")]
