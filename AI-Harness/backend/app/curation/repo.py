import sqlite3

SELECT = ("SELECT c.doc_id, c.owner_id, COALESCE(c.filename, d.filename) AS filename, c.version, c.core_version, c.status, c.reviewer_id, "
          "c.reason, c.core_path, c.created_at, c.reviewed_at FROM curation_requests c "
          "JOIN documents d ON d.doc_id = c.doc_id")


def get(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute(f"{SELECT} WHERE c.doc_id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def list_pending(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(f"{SELECT} WHERE c.status = 'pending' ORDER BY c.created_at")]


def upsert_pending(conn: sqlite3.Connection, doc_id: str, owner_id: str, version: int,
                   core_version: str, filename: str, created_at: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO curation_requests "
        "(doc_id, owner_id, version, core_version, filename, status, reviewer_id, reason, core_path, created_at, reviewed_at) "
        "VALUES (?, ?, ?, ?, ?, 'pending', NULL, NULL, NULL, ?, NULL)",
        (doc_id, owner_id, version, core_version, filename, created_at))
    conn.commit()


def decide(conn: sqlite3.Connection, doc_id: str, status: str, reviewer_id: str, reason: str,
           core_path: str | None, reviewed_at: str) -> None:
    conn.execute("UPDATE curation_requests SET status = ?, reviewer_id = ?, reason = ?, core_path = ?, "
                 "reviewed_at = ? WHERE doc_id = ?", (status, reviewer_id, reason, core_path, reviewed_at, doc_id))
    conn.commit()
