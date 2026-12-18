import dataclasses

import chromadb.utils.embedding_functions as embedding_functions
import pytest

from ai_service.config import get_settings
from ai_service.llm import client as llm
from ai_service.llm.fakes import FakeChatModel, FakeEmbeddingFunction, FakeEmbeddings, FakeOpenAIClient

GATEWAY = "https://gateway.example.test/v1"


def make_settings(**overrides):
    values = dict(llm_api_key="test-chat-key", embedding_api_key="test-embed-key",
                  llm_base_url=GATEWAY, chat_model="gpt-4o-mini",
                  embedding_model="text-embedding-3-small")
    values.update(overrides)
    return dataclasses.replace(get_settings(), **values)


def test_overrides_are_returned_unchanged_without_keys():
    s = make_settings(llm_api_key="", embedding_api_key="")
    fake, fe, fef, fcm = FakeOpenAIClient(), FakeEmbeddings(), FakeEmbeddingFunction(), FakeChatModel(responses=["x"])
    assert llm.get_openai_client(fake, s) is fake
    assert llm.get_embedding_client(fake, s) is fake
    assert llm.get_chat_model(fcm, s) is fcm
    assert llm.get_embeddings(fe, s) is fe
    assert llm.get_chroma_embedding_function(fef, s) is fef


def test_openai_client_uses_chat_key_and_gateway(caplog):
    caplog.set_level("INFO")
    c = llm.get_openai_client(settings=make_settings())
    assert c.api_key == "test-chat-key"
    assert str(c.base_url).rstrip("/") == GATEWAY
    assert c.max_retries == 0
    assert "event=llm.client_created purpose=chat model=gpt-4o-mini" in caplog.text
    assert "test-chat-key" not in caplog.text


def test_empty_base_url_means_library_default(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    c = llm.get_openai_client(settings=make_settings(llm_base_url=""))
    assert str(c.base_url).startswith("https://api.openai.com/v1")


def test_embedding_client_uses_embedding_key():
    c = llm.get_embedding_client(settings=make_settings())
    assert c.api_key == "test-embed-key"


def test_chat_model_uses_chat_key():
    m = llm.get_chat_model(settings=make_settings())
    assert m.model_name == "gpt-4o-mini"
    assert m.openai_api_key.get_secret_value() == "test-chat-key"
    assert m.temperature == 0


def test_embeddings_use_embedding_key():
    e = llm.get_embeddings(settings=make_settings())
    assert e.model == "text-embedding-3-small"
    assert e.openai_api_key.get_secret_value() == "test-embed-key"


def test_chroma_embedding_function_built_from_embedding_env_var(monkeypatch):
    monkeypatch.setenv("EMBEDDING_API_KEY", "test-embed-key")
    ef = llm.get_chroma_embedding_function(settings=make_settings())
    assert isinstance(ef, embedding_functions.OpenAIEmbeddingFunction)


def test_missing_keys_raise_named_error():
    with pytest.raises(llm.LLMNotConfiguredError, match="LLM_API_KEY"):
        llm.get_openai_client(settings=make_settings(llm_api_key=""))
    # model-scoped keys: an empty embedding key must NOT fall back to the chat key
    with pytest.raises(llm.LLMNotConfiguredError, match="EMBEDDING_API_KEY"):
        llm.get_embeddings(settings=make_settings(embedding_api_key=""))
    with pytest.raises(llm.LLMNotConfiguredError, match="EMBEDDING_API_KEY"):
        llm.get_chroma_embedding_function(settings=make_settings(embedding_api_key=""))
