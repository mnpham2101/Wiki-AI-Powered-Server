import sqlite3


def insert(conn: sqlite3.Connection, user: dict) -> None:
    conn.execute(
        "INSERT INTO users (user_id, display_name, role, workspace_path, created_at) "
        "VALUES (:user_id, :display_name, :role, :workspace_path, :created_at)",
        user,
    )
    conn.commit()


def get(conn: sqlite3.Connection, user_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_all(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM users ORDER BY created_at, user_id")]


def delete(conn: sqlite3.Connection, user_id: str) -> None:
    conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    conn.commit()
