import pytest

from app.vectorstore.embedder import EmbeddingError, FakeEmbedder, OpenAIEmbedder
from app.vectorstore.indexer import index_chunks
from app.vectorstore.providers import get_embedder, get_store, health, reset_providers
from app.vectorstore.qdrant_store import QdrantStore

from .helpers import make_chunk


@pytest.fixture(autouse=True)
def clean_providers():
    reset_providers()
    yield
    reset_providers()


def test_get_store_is_a_singleton_at_configured_path(monkeypatch, tmp_path):
    monkeypatch.setenv("VECTOR_DB_PATH", str(tmp_path / "db"))
    monkeypatch.setenv("EMBEDDING_DIM", "8")
    store = get_store()
    assert isinstance(store, QdrantStore) and store.dim == 8
    assert get_store() is store
    assert (tmp_path / "db").is_dir()


def test_get_embedder_reads_settings(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("EMBEDDING_DIM", "8")
    embedder = get_embedder()
    assert isinstance(embedder, OpenAIEmbedder) and embedder.dim == 8
    assert get_embedder() is embedder


def test_get_embedder_without_key_raises(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(EmbeddingError):
        get_embedder()


def test_health_reports_workspaces():
    store = QdrantStore(8, ":memory:")
    assert health(store) == {"ok": True, "workspaces": 0, "error": ""}
    index_chunks("ws1", [make_chunk()], FakeEmbedder(8), store)
    assert health(store)["workspaces"] == 1


def test_health_never_raises():
    class Broken:
        def list_workspaces(self):
            raise RuntimeError("down")

    result = health(Broken())
    assert result["ok"] is False and "down" in result["error"]
