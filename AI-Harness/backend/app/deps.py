import logging
import sqlite3

from fastapi import Depends, Header, Request

from app.config import BackendSettings
from app.errors import Forbidden, Unauthorized

log = logging.getLogger("backend.auth")

ROLES = ("system_admin", "knowledge_curator", "workspace_admin", "editor", "viewer")
ADMIN_ROLES = ("system_admin", "workspace_admin")


def get_db(request: Request) -> sqlite3.Connection:
    return request.app.state.db


def get_app_settings(request: Request) -> BackendSettings:
    return request.app.state.settings


def current_user(
    x_user_id: str | None = Header(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    if not x_user_id:
        raise Unauthorized("missing X-User-Id header")
    row = db.execute("SELECT * FROM users WHERE user_id = ?", (x_user_id,)).fetchone()
    if row is None:
        log.warning("event=auth.unknown_user user=%s", x_user_id)
        raise Unauthorized("unknown user")
    return dict(row)


def require_roles(*roles: str):
    def _guard(request: Request, user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            log.warning(
                "event=auth.denied user=%s role=%s need=%s path=%s",
                user["user_id"], user["role"], ",".join(roles), request.url.path,
            )
            raise Forbidden(f"role {user['role']} is not allowed here")
        return user
    return _guard
