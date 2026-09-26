import pytest

from app.vectorstore.embedder import FakeEmbedder
from app.vectorstore.qdrant_store import QdrantStore, collection_name, point_id
from app.vectorstore.store import VectorStoreError

from .helpers import make_chunk

DIM = 16


@pytest.fixture
def store():
    return QdrantStore(DIM, ":memory:")


def put(store, ws, chunks):
    vectors = FakeEmbedder(DIM).embed([c.embedding_text for c in chunks])
    return store.upsert(ws, chunks, vectors)


def test_collection_name_rejects_unsafe_ids():
    assert collection_name("demo-1_a") == "ws_demo-1_a"
    for bad in ("", "../x", "a b", "a.b", "-x"):
        with pytest.raises(VectorStoreError):
            collection_name(bad)


def test_point_id_is_deterministic():
    assert point_id("d:0001") == point_id("d:0001") != point_id("d:0002")


def test_upsert_count_and_roundtrip(store):
    chunks = [make_chunk(index=i, text=f"text {i}", requirement_ids=["REQ_1"]) for i in range(3)]
    assert put(store, "ws1", chunks) == 3
    assert store.count("ws1") == 3
    back = sorted(store.iter_chunks("ws1"), key=lambda c: c.chunk_index)
    assert back == chunks


def test_reupsert_replaces_not_duplicates(store):
    put(store, "ws1", [make_chunk(text="old")])
    put(store, "ws1", [make_chunk(text="new")])
    assert store.count("ws1") == 1
    assert [c.text for c in store.iter_chunks("ws1")] == ["new"]


def test_workspaces_are_isolated(store):
    put(store, "a", [make_chunk(doc_id="d1")])
    put(store, "b", [make_chunk(doc_id="d2"), make_chunk(doc_id="d2", index=1)])
    assert {c.doc_id for c in store.iter_chunks("a")} == {"d1"}
    assert store.count("b") == 2
    store.delete_workspace("a")
    assert store.count("a") == 0 and list(store.iter_chunks("a")) == []
    assert store.count("b") == 2


def test_dimension_mismatch_raises(store):
    with pytest.raises(VectorStoreError, match="dimensions"):
        store.upsert("ws1", [make_chunk()], [[0.1] * (DIM + 1)])
    put(store, "ws1", [make_chunk()])
    other = QdrantStore(DIM + 1, client=store.client)
    with pytest.raises(VectorStoreError, match="re-index"):
        other.ensure_workspace("ws1")


def test_length_mismatch_and_missing_chunk_id_raise(store):
    with pytest.raises(VectorStoreError):
        store.upsert("ws1", [make_chunk()], [])
    bad = make_chunk()
    bad.chunk_id = ""
    with pytest.raises(VectorStoreError, match="chunk_id"):
        store.upsert("ws1", [bad], [[0.0] * DIM])


def test_delete_document(store):
    put(store, "ws1", [make_chunk(doc_id="d1", index=i) for i in range(3)] + [make_chunk(doc_id="d2")])
    assert store.delete_document("ws1", "d1") == 3
    assert store.delete_document("ws1", "d1") == 0
    assert store.delete_document("nope", "d1") == 0
    assert {c.doc_id for c in store.iter_chunks("ws1")} == {"d2"}


def test_iter_chunks_pages_and_yields_each_once(store, monkeypatch):
    monkeypatch.setattr("app.vectorstore.qdrant_store._SCROLL_PAGE", 4)
    chunks = [make_chunk(index=i) for i in range(11)]
    put(store, "ws1", chunks)
    ids = [c.chunk_id for c in store.iter_chunks("ws1")]
    assert sorted(ids) == sorted(c.chunk_id for c in chunks) and len(ids) == len(set(ids))


def test_iter_chunks_filters(store):
    put(store, "ws1", [
        make_chunk(doc_id="d1", chunk_type="table", process_id="SWE.1", requirement_ids=["R1", "R2"]),
        make_chunk(doc_id="d1", index=1, chunk_type="text", process_id="SWE.2", requirement_ids=["R3"]),
        make_chunk(doc_id="d2", chunk_type="text", process_id="SWE.1"),
    ])
    ids = lambda f: sorted(c.chunk_id for c in store.iter_chunks("ws1", f))
    assert ids({"doc_id": "d1"}) == ["d1:0000", "d1:0001"]
    assert ids({"chunk_type": "table"}) == ["d1:0000"]
    assert ids({"process_id": "SWE.1", "doc_id": "d1"}) == ["d1:0000"]
    assert ids({"requirement_ids": "R2"}) == ["d1:0000"]
    assert ids({"requirement_ids": ["R2", "R3"]}) == ["d1:0000", "d1:0001"]
    with pytest.raises(VectorStoreError, match="unknown filter"):
        ids({"color": "red"})
