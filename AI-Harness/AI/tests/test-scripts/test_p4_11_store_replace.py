import pytest
from ai_service.vectorstore.store import UserDocumentStore


@pytest.fixture
def store(chroma_client, fake_ef, md_chunks):
    s = UserDocumentStore(chroma_client, "alice", fake_ef)
    s.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    return s


def test_replace_removes_v1_and_adds_v2(store, md_chunks, caplog):
    caplog.set_level("INFO")
    result = store.replace_document("docA", 2, md_chunks("alice/greenhouse-policy-v2.md"))
    got = store.get_document("docA")
    print("result:", result)
    print("versions:", sorted({m["version"] for m in got["metadatas"]}), "| watering:", got["documents"][1].splitlines()[-2])
    assert result["removed"] == 4 and result["added"] == 4
    assert {m["version"] for m in got["metadatas"]} == {2}
    assert all(i.startswith("docA:v2:") for i in got["ids"])
    text = "\n".join(got["documents"])
    assert "05:15" in text and "06:30" not in text and "Orin Castellano" not in text
    assert store.info()["count"] == 4
    assert caplog.text.index("event=embedding.deleted") < caplog.text.index("event=embedding.added")


def test_replace_with_fewer_chunks_leaves_no_stale_chunks(store, md_chunks):
    store.replace_document("docA", 2, md_chunks("alice/greenhouse-policy-v2.md")[:2])
    assert store.info()["count"] == 2


def test_update_chunk_keeps_ownership(store):
    store.update_chunk("docA:v1:1", metadata={"section": "## Watering", "owner_id": "bob"})
    meta = store.get_document("docA")["metadatas"][1]
    assert meta["section"] == "## Watering" and meta["owner_id"] == "alice"
    with pytest.raises(KeyError):
        store.update_chunk("docA:v9:0", text="nope")


def test_delete_document_and_drop(store, chroma_client):
    assert store.delete_document("missing") == 0
    assert store.delete_document("docA") == 4 and store.info()["count"] == 0
    store.drop()
    assert "user_alice" not in [c.name for c in chroma_client.list_collections()]
