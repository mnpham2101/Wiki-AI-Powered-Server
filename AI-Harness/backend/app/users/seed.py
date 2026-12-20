import logging
import sqlite3
from pathlib import Path

from app.users import repo
from app.workspace import display_path, ensure_user_dirs, now_iso, write_json

log = logging.getLogger("backend.users")

# (user_id, display_name, role); None means "use SEED_ADMIN_ID"
DEFAULT_USERS = (
    (None, "Admin", "system_admin"),
    ("curator", "Curator", "knowledge_curator"),
    ("editor", "Editor", "editor"),
    ("viewer", "Viewer", "viewer"),
)


def seed_default_users(conn: sqlite3.Connection, root: Path, admin_id: str) -> None:
    for user_id, display_name, role in DEFAULT_USERS:
        user_id = user_id or admin_id
        if repo.get(conn, user_id):
            continue
        base = ensure_user_dirs(root, user_id)
        profile = {"user_id": user_id, "display_name": display_name, "role": role,
                   "workspace_path": display_path(root, base), "created_at": now_iso()}
        repo.insert(conn, profile)
        write_json(base / "profile.json", {**profile, "created_by": "system"})
        log.info("event=user.seeded user=%s role=%s workspace=%s", user_id, role, profile["workspace_path"])
