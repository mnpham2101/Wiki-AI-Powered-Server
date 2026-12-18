import logging

import chromadb.utils.embedding_functions as embedding_functions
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
