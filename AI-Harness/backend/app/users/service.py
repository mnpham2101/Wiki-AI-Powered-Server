import logging
import sqlite3
from pathlib import Path

from app.deps import ADMIN_ROLES, ROLES
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.users import repo
from app.workspace import display_path, ensure_user_dirs, now_iso, remove_user_dir, validate_user_id, write_json

log = logging.getLogger("backend.users")
PRIVILEGED_ROLES = {"system_admin", "workspace_admin", "knowledge_curator"}


def _check_admin_may_manage(actor: dict, target_role: str) -> None:
    if actor["role"] not in ADMIN_ROLES:
        raise Forbidden("only system_admin or workspace_admin manage users")
    if target_role in PRIVILEGED_ROLES and actor["role"] != "system_admin":
        raise Forbidden(f"only system_admin can manage role {target_role}")


def create_user(conn: sqlite3.Connection, root: Path, actor: dict,
                user_id: str, display_name: str, role: str) -> dict:
    validate_user_id(user_id)
    if role not in ROLES:
        raise BadRequest(f"unknown role {role}")
    _check_admin_may_manage(actor, role)
    if repo.get(conn, user_id):
        raise Conflict(f"user {user_id} already exists")
    base = ensure_user_dirs(root, user_id)
    profile = {
        "user_id": user_id,
        "display_name": display_name.strip(),
        "role": role,
        "workspace_path": display_path(root, base),
        "created_at": now_iso(),
    }
    repo.insert(conn, profile)
    write_json(base / "profile.json", {**profile, "created_by": actor["user_id"]})
    log.info("event=user.created actor=%s user=%s role=%s workspace=%s",
             actor["user_id"], user_id, role, profile["workspace_path"])
    return profile


def list_users(conn: sqlite3.Connection, actor: dict) -> list[dict]:
    if actor["role"] not in ADMIN_ROLES:
        raise Forbidden("only admins list users")
    users = repo.list_all(conn)
    log.info("event=user.listed actor=%s count=%d", actor["user_id"], len(users))
    return users


def get_user(conn: sqlite3.Connection, actor: dict, user_id: str) -> dict:
    if actor["user_id"] != user_id and actor["role"] not in ADMIN_ROLES:
        raise Forbidden("you can only view your own profile")
    user = repo.get(conn, user_id)
    if user is None:
        raise NotFound(f"user {user_id} not found")
    log.info("event=user.viewed actor=%s user=%s", actor["user_id"], user_id)
    return user


def delete_user(conn: sqlite3.Connection, root: Path, actor: dict, user_id: str) -> None:
    if user_id == actor["user_id"]:
        raise BadRequest("you cannot remove yourself")
    target = repo.get(conn, user_id)
    if target is None:
        _check_admin_may_manage(actor, "viewer")
        raise NotFound(f"user {user_id} not found")
    _check_admin_may_manage(actor, target["role"])
    repo.delete(conn, user_id)                      # documents + curation rows cascade
    removed = remove_user_dir(root, user_id)
    log.info("event=user.deleted actor=%s user=%s role=%s folder_removed=%s",
             actor["user_id"], user_id, target["role"], removed)
