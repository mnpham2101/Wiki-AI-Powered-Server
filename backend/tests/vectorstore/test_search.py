import pytest

from app.vectorstore.embedder import FakeEmbedder
from app.vectorstore.indexer import index_chunks
from app.vectorstore.qdrant_store import QdrantStore
from app.vectorstore.search import search_text
from app.vectorstore.store import ScoredChunk, VectorStoreError

from .helpers import make_chunk

DIM = 64
EMB = FakeEmbedder(DIM)


@pytest.fixture
def store():
    s = QdrantStore(DIM, ":memory:")
    index_chunks("ws1", [
        make_chunk(doc_id="d1", index=0, text="the brake controller monitors wheel speed", requirement_ids=["R1"]),
        make_chunk(doc_id="d1", index=1, text="diagnostic trouble codes are stored in memory", chunk_type="table"),
        make_chunk(doc_id="d2", index=0, text="network management wakes the ECU", process_id="SWE.2"),
    ], EMB, s)
    index_chunks("other", [make_chunk(doc_id="x", text="the brake controller monitors wheel speed")], EMB, s)
    return s


def test_search_returns_same_chunk_first(store):
    target = next(c for c in store.iter_chunks("ws1") if c.doc_id == "d1" and c.chunk_index == 1)
    hits = store.search("ws1", EMB.embed([target.embedding_text])[0], 3)
    assert isinstance(hits[0], ScoredChunk)
    assert hits[0].chunk == target
    assert hits[0].score == pytest.approx(1.0, abs=1e-4)
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_search_text_ranks_relevant_first(store):
    hits = search_text("ws1", "brake controller wheel speed", 2, EMB, store)
    assert len(hits) == 2 and hits[0].chunk.doc_id == "d1" and hits[0].chunk.chunk_index == 0


def test_search_is_workspace_scoped(store):
    docs = {h.chunk.doc_id for h in search_text("ws1", "brake controller", 10, EMB, store)}
    assert "x" not in docs
    assert search_text("missing", "brake", 3, EMB, store) == []


def test_filters_narrow_results(store):
    q = "brake controller wheel speed"
    assert {h.chunk.doc_id for h in search_text("ws1", q, 10, EMB, store, {"doc_id": "d2"})} == {"d2"}
    assert [h.chunk.chunk_type for h in search_text("ws1", q, 10, EMB, store, {"chunk_type": "table"})] == ["table"]
    assert len(search_text("ws1", q, 10, EMB, store, {"requirement_ids": "R1"})) == 1
    assert len(search_text("ws1", q, 10, EMB, store, {"process_id": "SWE.2"})) == 1
    assert search_text("ws1", q, 10, EMB, store, {"doc_id": "nope"}) == []


def test_k_limits_and_bad_arguments_raise(store):
    assert len(search_text("ws1", "brake", 1, EMB, store)) == 1
    with pytest.raises(VectorStoreError):
        store.search("ws1", EMB.embed(["x"])[0], 0)
    with pytest.raises(VectorStoreError, match="dimensions"):
        store.search("ws1", [0.1] * 3, 1)
    with pytest.raises(VectorStoreError, match="unknown filter"):
        search_text("ws1", "brake", 1, EMB, store, {"bogus": 1})
