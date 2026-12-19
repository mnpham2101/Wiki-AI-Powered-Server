# AI/ai_service/llm/chat.py
import logging
import threading

import tiktoken

from ai_service.config import AISettings, get_settings
from ai_service.llm.client import chat_completion, get_openai_client

log = logging.getLogger("ai.chat")

DEFAULT_SYSTEM_PROMPT = "You are a helpful assistant for the AI Harness. Answer concisely."
DEFAULT_MAX_HISTORY_TOKENS = 3000
TOKENS_PER_MESSAGE = 4      # role + formatting overhead (course note §2.5: "roughly 3–4 per message")
REPLY_PRIMER_TOKENS = 3


def count_tokens(messages: list[dict], model: str = "gpt-4o-mini") -> int:
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:                      # non-OpenAI model names are unknown to tiktoken
        enc = tiktoken.encoding_for_model("gpt-4o-mini")
    return sum(len(enc.encode(m["content"])) + TOKENS_PER_MESSAGE for m in messages) + REPLY_PRIMER_TOKENS


def trim_history(messages: list[dict], max_tokens: int, model: str = "gpt-4o-mini") -> list[dict]:
    """Drop the oldest user/assistant pair until under budget; always keep system + newest user."""
    trimmed = list(messages)
    while len(trimmed) > 2 and count_tokens(trimmed, model) > max_tokens:
        del trimmed[1:3]
    return trimmed


def ask_once(question: str, *, system_prompt: str = DEFAULT_SYSTEM_PROMPT,
             client=None, settings: AISettings | None = None) -> str:
    s = settings or get_settings()
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": question}]
    reply = chat_completion(get_openai_client(client, s), s.chat_model, messages)
    log.info("event=chat.single model=%s question_chars=%d reply_chars=%d",
             s.chat_model, len(question), len(reply))
    return reply


class ChatSession:
    """Course 'stateless history' pattern: append user, send the full list, append the assistant reply."""

    def __init__(self, session_id: str, client, model: str, *, owner_id: str,
                 system_prompt: str = DEFAULT_SYSTEM_PROMPT,
                 max_history_tokens: int | None = DEFAULT_MAX_HISTORY_TOKENS):
        self.session_id = session_id
        self.owner_id = owner_id
        self.client = client
        self.model = model
        self.max_history_tokens = max_history_tokens
        self.messages: list[dict] = [{"role": "system", "content": system_prompt}]
        self.turns = 0
        self._lock = threading.Lock()

    def ask(self, question: str) -> str:
        # Steps 0a-0c happen before ask() runs, across HTTP requests:
        # step 0a: the first request has no session_id, so SessionStore creates this ChatSession
        # step 0b: the client sends the returned session_id back with its next message
        # step 0c: SessionStore returns this same object, so self.messages still holds every earlier turn
        with self._lock:
            # step 1: append the new question at the end, after all earlier turns
            self.messages.append({"role": "user", "content": question})
            if self.max_history_tokens:
                before = len(self.messages)
                # step 2: over the token budget: drop the oldest user+assistant pair (system message stays)
                self.messages = trim_history(self.messages, self.max_history_tokens, self.model)
                if len(self.messages) < before:
                    log.info("event=chat.trimmed session=%s dropped=%d tokens=%d", self.session_id,
                             before - len(self.messages), count_tokens(self.messages, self.model))
            try:
                # step 3: send the WHOLE list: the LLM is stateless and only knows earlier turns because we resend them
                reply = chat_completion(self.client, self.model, self.messages)
            except Exception:
                self.messages.pop()   # step 3 failed: undo step 1, do not keep an unanswered user message
                raise
            # step 4: append the reply at the end, so the next turn's request includes it
            self.messages.append({"role": "assistant", "content": reply})
            # step 5: count the turn, then log and return the reply
            self.turns += 1
            log.info("event=chat.turn session=%s turn=%d messages=%d",
                     self.session_id, self.turns, len(self.messages))
            return reply
