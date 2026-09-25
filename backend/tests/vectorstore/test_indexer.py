import pytest

from app.vectorstore.embedder import EmbeddingError, FakeEmbedder
from app.vectorstore.indexer import index_chunks
from app.vectorstore.qdrant_store import QdrantStore
from app.vectorstore.store import VectorStoreError

from .helpers import make_chunk

DIM = 16


@pytest.fixture
def store():
    return QdrantStore(DIM, ":memory:")


def test_index_writes_all_chunks_and_reports(store):
    chunks = [make_chunk(index=i, text=f"text {i}", workspace_id="") for i in range(5)]
    report = index_chunks("ws1", chunks, FakeEmbedder(DIM), store, batch_size=2)
    assert (report.chunks_in, report.points_written, report.documents) == (5, 5, 1)
    assert report.ok and report.elapsed_seconds >= 0
    assert store.count("ws1") == 5
    assert {c.workspace_id for c in store.iter_chunks("ws1")} == {"ws1"}


def test_reingest_leaves_no_stale_chunks(store):
    emb = FakeEmbedder(DIM)
    index_chunks("ws1", [make_chunk(index=i) for i in range(4)], emb, store)
    report = index_chunks("ws1", [make_chunk(index=0, text="changed")], emb, store)
    assert report.replaced_points == 4
    assert store.count("ws1") == 1
    assert [c.text for c in store.iter_chunks("ws1")] == ["changed"]


def test_other_documents_survive_reingest(store):
    emb = FakeEmbedder(DIM)
    index_chunks("ws1", [make_chunk(doc_id="d1"), make_chunk(doc_id="d2")], emb, store)
    index_chunks("ws1", [make_chunk(doc_id="d1", text="new")], emb, store)
    assert store.count("ws1") == 2


def test_empty_input_raises(store):
    with pytest.raises(ValueError):
        index_chunks("ws1", [], FakeEmbedder(DIM), store)


def test_failed_batch_is_reported_not_hidden(store):
    class Flaky(FakeEmbedder):
        calls = 0

        def embed(self, texts):
            Flaky.calls += 1
            if Flaky.calls == 2:
                raise EmbeddingError("boom")
            return super().embed(texts)

    chunks = [make_chunk(index=i) for i in range(6)]
    report = index_chunks("ws1", chunks, Flaky(DIM), store, batch_size=2)
    assert not report.ok
    assert report.failed_batches == [(2, "boom")]
    assert report.points_written == 4 and store.count("ws1") == 4


def test_chunk_without_doc_id_raises(store):
    with pytest.raises(VectorStoreError, match="doc_id"):
        index_chunks("ws1", [make_chunk(doc_id="")], FakeEmbedder(DIM), store)
    assert store.count("ws1") == 0
