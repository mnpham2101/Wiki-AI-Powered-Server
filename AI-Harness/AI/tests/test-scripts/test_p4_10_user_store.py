import pytest
from ai_service.vectorstore.store import UserDocumentStore, chunk_id, user_collection_name


def test_collection_name_rules():
    assert user_collection_name("alice") == "user_alice"
    for bad in ["", "ab", "Alice", "bob_", "../bob", "alice;bob", "x" * 41]:
        with pytest.raises(ValueError):
            user_collection_name(bad)


def test_create_add_inspect_retrieve(chroma_client, fake_ef, md_chunks):
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    assert store.info() == {"name": "user_alice", "count": 0}

    ids = store.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    print("ids:", ids)
    assert ids == [chunk_id("docA", 1, i) for i in range(4)] == ["docA:v1:0", "docA:v1:1", "docA:v1:2", "docA:v1:3"]

    got = store.get_document("docA")
    for i, d, m in zip(got["ids"], got["documents"], got["metadatas"]):
        print(i, "|", m["section"] or "(title)", "|", d.splitlines()[-1])
    m = got["metadatas"][1]
    assert (m["doc_id"], m["version"], m["owner_type"], m["owner_id"], m["chunk_index"]) == ("docA", 1, "user", "alice", 1)
    assert m["source"] == "greenhouse-policy-v1.md" and m["section"] == "## Watering schedule"
    assert "06:30" in got["documents"][1]

    print("documents:", store.list_documents())
    assert store.list_documents() == [{"doc_id": "docA", "source": "greenhouse-policy-v1.md", "versions": [1], "chunks": 4}]


def test_chunk_index_renumbered_across_pages(chroma_client, fake_ef):
    from langchain_core.documents import Document
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    pages = [Document(page_content=f"page {p} chunk {i}", metadata={"page": p, "chunk_index": i})
             for p in (0, 1) for i in (0, 1)]
    ids = store.add_chunks("docP", 1, pages)
    print("ids:", ids)
    assert ids == ["docP:v1:0", "docP:v1:1", "docP:v1:2", "docP:v1:3"]
    assert [m["chunk_index"] for m in store.get_document("docP")["metadatas"]] == [0, 1, 2, 3]


def test_non_scalar_metadata_is_dropped(chroma_client, fake_ef):
    from langchain_core.documents import Document
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    store.add_chunks("docB", 1, [Document(page_content="x", metadata={"tags": ["a"], "page": None, "source": "b.md"})])
    meta = store.get_document("docB")["metadatas"][0]
    assert "tags" not in meta and "page" not in meta and meta["source"] == "b.md"
