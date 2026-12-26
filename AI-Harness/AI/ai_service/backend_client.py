import logging

import requests

from ai_service.config import get_settings

log = logging.getLogger("ai.backend_client")


class BackendError(RuntimeError):
    pass


class BackendClient:
    """http is anything with .request(method, url, **kw): the requests module, a requests.Session,
    a fake, or a FastAPI TestClient (P6 injects one; TestClient.request takes the same arguments)."""

    def __init__(self, base_url: str | None = None, http=requests, timeout: float = 30):
        self.base_url = (base_url or get_settings().backend_url).rstrip("/")
        self.http = http
        self.timeout = timeout

    def get_file_content(self, doc_id: str, user_id: str) -> bytes:
        url = f"{self.base_url}/api/files/{doc_id}/content"
        try:
            r = self.http.request("GET", url, headers={"X-User-Id": user_id}, timeout=self.timeout)
        except requests.RequestException as exc:
            log.error("event=backend.unreachable doc_id=%s error=%s", doc_id, type(exc).__name__)
            raise BackendError(f"GET {url} -> unreachable") from exc
        if r.status_code != 200:
            log.warning("event=backend.file_fetch_failed doc_id=%s user=%s status=%d", doc_id, user_id, r.status_code)
            raise BackendError(f"GET {url} -> {r.status_code}")
        log.info("event=backend.file_fetched doc_id=%s user=%s bytes=%d", doc_id, user_id, len(r.content))
        return r.content
