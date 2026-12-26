from ai_service.vectorstore.store import CoreKBStore, UserDocumentStore, readable_stores


def test_core_store_metadata(chroma_client, fake_ef, md_chunks):
    core = CoreKBStore(chroma_client, fake_ef)
    core.add_chunks("coreH", 1, md_chunks("core-kb/tessellate-holidays.md"))
    m = core.get_document("coreH")["metadatas"][0]
    print("core:", core.info(), "| owner:", (m["owner_type"], m["owner_id"]))
    assert core.info() == {"name": "core_kb", "count": 3}
    assert (m["owner_type"], m["owner_id"]) == ("core", "")


def test_query_user_store(chroma_client, fake_ef, md_chunks):
    store = UserDocumentStore(chroma_client, "alice", fake_ef)
    store.add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    hits = store.query("Which sensor measures soil moisture?", n_results=2)
    for h in hits:
        print(f"{h['distance']:.3f} | {h['collection']} | {h['id']} | {h['metadata']['section']}")
    assert hits[0]["id"] == "docA:v1:2" and hits[0]["collection"] == "user_alice"


def test_readable_stores_for_alice(chroma_client, fake_ef):
    names = [s.name for s in readable_stores(chroma_client, "alice", fake_ef)]
    print("alice reads:", names)
    assert names == ["user_alice", "core_kb"]
