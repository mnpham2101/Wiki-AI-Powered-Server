import logging

import requests
from fastapi import Depends, Header, HTTPException

from ai_service.config import get_settings

log = logging.getLogger("ai.auth")
ANONYMOUS = {"", "anonymous"}


def get_backend_http():
    return requests


def verified_user(x_user_id: str | None = Header(default=None), http=Depends(get_backend_http)) -> str:
    """Return the caller's user id only if the backend knows it. No header, no anonymous, no fallback."""
    if x_user_id is None or x_user_id.strip().lower() in ANONYMOUS:
        log.warning("event=auth.rejected reason=missing_user")
        raise HTTPException(status_code=401, detail="missing or anonymous X-User-Id")
    url = f"{get_settings().backend_url.rstrip('/')}/api/users/{x_user_id}"
    try:
        r = http.request("GET", url, headers={"X-User-Id": x_user_id}, timeout=5)
    except requests.RequestException as exc:
        log.error("event=auth.backend_unreachable user=%s error=%s", x_user_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="cannot verify user: backend unreachable") from exc
    if r.status_code == 200:
        return x_user_id
    if r.status_code in (401, 403, 404):
        log.warning("event=auth.rejected reason=unknown_user user=%s", x_user_id)
        raise HTTPException(status_code=401, detail="unknown user")
    log.error("event=auth.backend_error user=%s status=%d", x_user_id, r.status_code)
    raise HTTPException(status_code=503, detail="cannot verify user: backend error")
