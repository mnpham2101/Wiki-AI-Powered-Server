import sqlite3

COLUMNS = "doc_id, owner_id, filename, version, doc_version, path, size_bytes, status, created_at, updated_at"


def insert(conn: sqlite3.Connection, doc: dict) -> None:
    conn.execute(
        f"INSERT INTO documents ({COLUMNS}) VALUES (:doc_id, :owner_id, :filename, :version, :doc_version, :path, "
        ":size_bytes, :status, :created_at, :updated_at)", doc)
    conn.commit()


def get(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def find_by_filename(conn: sqlite3.Connection, owner_id: str, filename: str) -> dict | None:
    row = conn.execute("SELECT * FROM documents WHERE owner_id = ? AND filename = ?", (owner_id, filename)).fetchone()
    return dict(row) if row else None


def list_by_owner(conn: sqlite3.Connection, owner_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM documents WHERE owner_id = ? ORDER BY created_at, filename", (owner_id,))]


def apply_replace(conn: sqlite3.Connection, doc_id: str, filename: str, path: str, version: int,
                  doc_version: str | None, size_bytes: int, updated_at: str) -> None:
    conn.execute("UPDATE documents SET filename = ?, path = ?, version = ?, doc_version = ?, size_bytes = ?, "
                 "status = 'uploaded', updated_at = ? WHERE doc_id = ?",
                 (filename, path, version, doc_version, size_bytes, updated_at, doc_id))
    conn.commit()


def delete(conn: sqlite3.Connection, doc_id: str) -> None:
    conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
    conn.commit()


def set_status(conn: sqlite3.Connection, doc_id: str, status: str, updated_at: str) -> None:
    conn.execute("UPDATE documents SET status = ?, updated_at = ? WHERE doc_id = ?", (status, updated_at, doc_id))
    conn.commit()
