import logging, sqlite3
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("backend.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  user_id        TEXT PRIMARY KEY,
  display_name   TEXT NOT NULL,
  role           TEXT NOT NULL CHECK (role IN
                 ('system_admin','knowledge_curator','workspace_admin','editor','viewer')),
  workspace_path TEXT NOT NULL,
  created_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  doc_id      TEXT PRIMARY KEY,
  owner_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  filename    TEXT NOT NULL,
  version     INTEGER NOT NULL DEFAULT 1,
  doc_version TEXT,
  path        TEXT NOT NULL,
  size_bytes  INTEGER NOT NULL,
  status      TEXT NOT NULL DEFAULT 'uploaded',
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS curation_requests (
  doc_id      TEXT PRIMARY KEY REFERENCES documents(doc_id) ON DELETE CASCADE,
  owner_id    TEXT NOT NULL,
  version     INTEGER NOT NULL,
  core_version TEXT,
  filename    TEXT,
  status      TEXT NOT NULL DEFAULT 'pending',
  reviewer_id TEXT,
  reason      TEXT,
  core_path   TEXT,
  created_at  TEXT NOT NULL,
  reviewed_at TEXT
);
"""

def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(conn: sqlite3.Connection, seed_admin_id: str, knowledge_root: Path) -> None:
    conn.executescript(SCHEMA)
    if "core_version" not in [r[1] for r in conn.execute("PRAGMA table_info(curation_requests)")]:
        conn.execute("ALTER TABLE curation_requests ADD COLUMN core_version TEXT")
    if "filename" not in [r[1] for r in conn.execute("PRAGMA table_info(curation_requests)")]:
        conn.execute("ALTER TABLE curation_requests ADD COLUMN filename TEXT")
    if "doc_version" not in [r[1] for r in conn.execute("PRAGMA table_info(documents)")]:
        conn.execute("ALTER TABLE documents ADD COLUMN doc_version TEXT")
    ws = knowledge_root / "User-Workspace" / seed_admin_id
    conn.execute(
        "INSERT OR IGNORE INTO users VALUES (?,?,?,?,?)",
        (seed_admin_id, "Seed Admin", "system_admin", str(ws),
         datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    log.info("event=db.initialized path=%s seed_admin=%s",
             conn.execute("PRAGMA database_list").fetchone()[2], seed_admin_id)

if __name__ == "__main__":      # python -m app.db
    from app.config import get_settings
    from app.logging_setup import setup_logging
    s = get_settings()
    setup_logging(s.log_level)
    init_db(connect(s.sqlite_path), s.seed_admin_id, s.knowledge_root)