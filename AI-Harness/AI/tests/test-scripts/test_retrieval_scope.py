import pytest
from p5_corpus import p5_client, p5_ef  # noqa: F401
from ai_service.retrieval.models import RetrievedChunk, sort_top_k
from ai_service.retrieval.scope import ScopedCollection, scope_collections, tag
from ai_service.vectorstore.store import user_collection_name


def test_scope_is_own_collection_plus_core(p5_client, p5_ef):
    scoped = scope_collections(p5_client, "alice", p5_ef)
    assert [s.collection.name for s in scoped] == ["user_alice", "core_kb"]
    assert [(s.owner_type, s.owner_id) for s in scoped] == [("user", "alice"), ("core", "")]


@pytest.mark.parametrize("bad", ["../bob", "Al", "a" * 41, "bob;drop", "", "Bob"])
def test_invalid_user_id_rejected(bad):
    with pytest.raises(ValueError):
        user_collection_name(bad)


def test_missing_user_collection_is_skipped(p5_client, p5_ef, caplog):
    caplog.set_level("INFO", logger="ai.retrieval")
    scoped = scope_collections(p5_client, "carol", p5_ef)
    assert [s.collection.name for s in scoped] == ["core_kb"]
    assert "event=retrieve.collection_missing collection=user_carol user=carol" in caplog.text
    assert "user_carol" not in [c.name for c in p5_client.list_collections()]


def test_tag_overrides_stored_owner_fields():
    sc = ScopedCollection("user", "alice", collection=None)
    m = tag({"owner_type": "core", "owner_id": "mallory", "doc_id": "d1"}, sc, "d1:v1:0")
    assert m == {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "chunk_id": "d1:v1:0"}


def test_sort_top_k_orders_by_score_then_chunk_id():
    hits = [RetrievedChunk("b", {"chunk_id": "b"}, 0.5), RetrievedChunk("a", {"chunk_id": "a"}, 0.5),
            RetrievedChunk("c", {"chunk_id": "c"}, 0.9)]
    assert [h.metadata["chunk_id"] for h in sort_top_k(hits, 2)] == ["c", "a"]
