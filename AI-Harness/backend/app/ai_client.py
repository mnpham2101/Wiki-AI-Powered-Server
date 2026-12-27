import logging

import requests

from app.config import get_settings

log = logging.getLogger("backend.ai_client")


class AIServiceError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(f"{status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class AIClient:
    """http is anything with .request(method, url, **kw): the requests module, a requests.Session, or a fake."""

    def __init__(self, base_url: str, http=requests, timeout: float = 60.0):
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.timeout = timeout

    def _post(self, path: str, user_id: str, payload: dict) -> dict:
        try:
            r = self.http.request("POST", f"{self.base_url}{path}", json=payload,
                                  headers={"X-User-Id": user_id}, timeout=self.timeout)
        except requests.RequestException as exc:
            log.error("event=ai.unreachable path=%s error=%s", path, type(exc).__name__)
            raise AIServiceError(503, "AI service unreachable") from exc
        if r.status_code != 200:
            try:
                detail = str(r.json().get("detail", ""))
            except ValueError:
                detail = r.text[:200]
            raise AIServiceError(r.status_code, detail)
        return r.json()

    def chat(self, user_id: str, message: str, session_id: str | None = None) -> dict:
        try:
            data = self._post("/ai/chat", user_id, {"session_id": session_id, "message": message})
        except AIServiceError as exc:
            log.warning("event=ai.chat.failed user=%s status=%d detail=%s", user_id, exc.status_code, exc.detail)
            raise
        log.info("event=ai.chat.proxied user=%s session=%s turns=%d", user_id, data["session_id"], data["turns"])
        return data

    def embed_document(self, owner_id: str, doc_id: str, version: int, filename: str, *,
                       owner_type: str = "user", source_user_id: str | None = None) -> dict:
        payload = {"owner_type": owner_type, "owner_id": owner_id, "doc_id": doc_id,
                   "version": version, "filename": filename}
        if source_user_id:
            payload["source_user_id"] = source_user_id
        acting = source_user_id or owner_id
        log.info("event=embedding.requested user=%s doc_id=%s version=%d owner_type=%s",
                 acting, doc_id, version, owner_type)
        try:
            return self._post("/ai/documents/embed", acting, payload)
        except AIServiceError as exc:
            log.warning("event=embedding.failed user=%s doc_id=%s status=%d detail=%s",
                        acting, doc_id, exc.status_code, exc.detail)
            raise

    def rag_query(self, user_id: str, question: str, strategy: str = "dense", k: int = 4) -> dict:
        payload = {"user_id": user_id, "question": question, "strategy": strategy, "k": k}
        log.info("event=ai.rag_query.sent user=%s strategy=%s k=%d", user_id, strategy, k)
        return self._post("/ai/rag/query", user_id, payload)


def get_ai_client() -> AIClient:
    return AIClient(get_settings().ai_service_url)
