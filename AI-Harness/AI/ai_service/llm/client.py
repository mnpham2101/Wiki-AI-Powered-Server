import logging
import time

import chromadb.utils.embedding_functions as embedding_functions
import openai
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from openai import OpenAI

from ai_service.config import AISettings, get_settings

log = logging.getLogger("ai.chat")
TIMEOUT_SECONDS = 30.0


class LLMNotConfiguredError(RuntimeError):
    """A key needed for the LLM provider is empty in AI-Harness/.env."""


def _require(value: str, env_name: str) -> str:
    if not value:
        raise LLMNotConfiguredError(f"{env_name} is empty; set it in AI-Harness/.env")
    return value


def _base_url(s: AISettings) -> str | None:
    return s.llm_base_url or None


def get_openai_client(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    # max_retries=0: chat_completion() does the retrying, so the backoff is visible and testable
    client = OpenAI(api_key=_require(s.llm_api_key, "LLM_API_KEY"), base_url=_base_url(s),
                    max_retries=0, timeout=TIMEOUT_SECONDS)
    log.info("event=llm.client_created purpose=chat model=%s base_url=%s",
             s.chat_model, s.llm_base_url or "default")
    return client


def get_embedding_client(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    client = OpenAI(api_key=_require(s.embedding_api_key, "EMBEDDING_API_KEY"), base_url=_base_url(s),
                    timeout=TIMEOUT_SECONDS)
    log.info("event=llm.client_created purpose=embedding model=%s base_url=%s",
             s.embedding_model, s.llm_base_url or "default")
    return client


def get_chat_model(override=None, settings: AISettings | None = None, temperature: float = 0):
    if override is not None:
        return override
    s = settings or get_settings()
    return ChatOpenAI(model=s.chat_model, api_key=_require(s.llm_api_key, "LLM_API_KEY"),
                      base_url=_base_url(s), temperature=temperature)


def get_embeddings(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    return OpenAIEmbeddings(model=s.embedding_model,
                            api_key=_require(s.embedding_api_key, "EMBEDDING_API_KEY"),
                            base_url=_base_url(s))


def get_chroma_embedding_function(override=None, settings: AISettings | None = None):
    if override is not None:
        return override
    s = settings or get_settings()
    _require(s.embedding_api_key, "EMBEDDING_API_KEY")
    # course pattern: the function reads the key from the named env var (model-scoped key, no fallback)
    return embedding_functions.OpenAIEmbeddingFunction(
        api_key_env_var="EMBEDDING_API_KEY",
        model_name=s.embedding_model,
        api_base=_base_url(s),
    )


_verified: set[tuple[str, str]] = set()     # (purpose, model) pairs that have succeeded once in this process


def is_verified(purpose: str, model: str) -> bool:
    return (purpose, model) in _verified


def reset_verified() -> None:
    _verified.clear()


def chat_completion(client, model: str, messages: list[dict], *, max_attempts: int = 3,
                    base_delay: float = 1.0, sleep=None) -> str:
    """Course pattern (develop-ai-systems-with-openai §2.4): retry only RateLimitError, sleeping 1s, 2s, …"""
    sleep = sleep or time.sleep
    for attempt in range(max_attempts):
        try:
            response = client.chat.completions.create(model=model, messages=messages)
            _verified.add(("chat", model))
            return response.choices[0].message.content or ""
        except openai.RateLimitError:
            if attempt == max_attempts - 1:
                log.warning("event=llm.rate_limited model=%s attempts=%d", model, max_attempts)
                raise
            delay = base_delay * 2 ** attempt
            log.warning("event=llm.retry reason=rate_limit attempt=%d delay=%.1f", attempt + 1, delay)
            sleep(delay)
        except openai.AuthenticationError:
            log.error("event=llm.auth_failed model=%s", model)
            raise
    raise RuntimeError("unreachable")


def error_code(exc: Exception, purpose: str = "chat", model: str = "") -> str:
    if isinstance(exc, LLMNotConfiguredError):
        return "not_configured"
    if isinstance(exc, openai.AuthenticationError):
        return "authentication"
    if isinstance(exc, openai.PermissionDeniedError):      # before APIStatusError (its base class)
        return "budget_exhausted" if is_verified(purpose, model) else "forbidden"
    if isinstance(exc, openai.RateLimitError):
        return "rate_limit"
    if isinstance(exc, openai.APIConnectionError):
        return "connection"
    if isinstance(exc, openai.APIStatusError):
        return f"status_{exc.status_code}"
    return type(exc).__name__


def check_connection(client=None, settings: AISettings | None = None) -> dict:
    s = settings or get_settings()
    result = {"ok": True, "model": s.chat_model, "error": ""}
    try:
        chat_completion(get_openai_client(client, s), s.chat_model,
                        [{"role": "user", "content": "Reply with OK"}], max_attempts=1)
    except (LLMNotConfiguredError, openai.OpenAIError) as exc:
        result.update(ok=False, error=error_code(exc, "chat", s.chat_model))
    log.info("event=llm.check target=chat ok=%s model=%s error=%s", result["ok"], s.chat_model, result["error"])
    return result


def check_embeddings(client=None, settings: AISettings | None = None) -> dict:
    s = settings or get_settings()
    result = {"ok": True, "model": s.embedding_model, "dims": 0, "error": ""}
    try:
        response = get_embedding_client(client, s).embeddings.create(model=s.embedding_model, input="ping")
        result["dims"] = len(response.data[0].embedding)
        _verified.add(("embedding", s.embedding_model))
    except (LLMNotConfiguredError, openai.OpenAIError) as exc:
        result.update(ok=False, error=error_code(exc, "embedding", s.embedding_model))
    log.info("event=llm.check target=embedding ok=%s model=%s dims=%d error=%s",
             result["ok"], s.embedding_model, result["dims"], result["error"])
    return result


if __name__ == "__main__":          # python -m ai_service.llm.client
    from ai_service.logging_setup import setup_logging
    setup_logging("INFO")
    chat, emb = check_connection(), check_embeddings()
    print(f"chat:      ok={chat['ok']} model={chat['model']} error={chat['error']}")
    print(f"embedding: ok={emb['ok']} model={emb['model']} dims={emb['dims']} error={emb['error']}")
    raise SystemExit(0 if chat["ok"] and emb["ok"] else 1)
