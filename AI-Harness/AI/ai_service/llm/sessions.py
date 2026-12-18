import logging
import threading
import uuid

from ai_service.llm.chat import DEFAULT_MAX_HISTORY_TOKENS, DEFAULT_SYSTEM_PROMPT, ChatSession

log = logging.getLogger("ai.chat")


class SessionNotFoundError(KeyError):
    """Unknown id, or a session owned by someone else (same error, so existence is not revealed)."""


class SessionStore:
    def __init__(self, client, model: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT,
                 max_history_tokens: int | None = DEFAULT_MAX_HISTORY_TOKENS):
        self.client = client
        self.model = model
        self.system_prompt = system_prompt
        self.max_history_tokens = max_history_tokens
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None, owner_id: str) -> ChatSession:
        with self._lock:
            if session_id is None:
                session = ChatSession(uuid.uuid4().hex[:12], self.client, self.model,
                                      system_prompt=self.system_prompt,
                                      max_history_tokens=self.max_history_tokens, owner_id=owner_id)
                self._sessions[session.session_id] = session
                log.info("event=chat.session_created session=%s owner=%s", session.session_id, owner_id)
                return session
            session = self._sessions.get(session_id)
            if session is None or session.owner_id != owner_id:
                log.warning("event=chat.session_not_found session=%s owner=%s", session_id, owner_id)
                raise SessionNotFoundError(session_id)
            return session

    def __len__(self) -> int:
        return len(self._sessions)
