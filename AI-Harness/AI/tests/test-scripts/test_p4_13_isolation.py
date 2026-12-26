import pytest

from ai_service.vectorstore.store import CoreKBStore, UserDocumentStore, readable_stores


@pytest.fixture
def populated(chroma_client, fake_ef, md_chunks):
    UserDocumentStore(chroma_client, "alice", fake_ef).add_chunks("docA", 1, md_chunks("alice/greenhouse-policy-v1.md"))
    UserDocumentStore(chroma_client, "bob", fake_ef).add_chunks("docB", 1, md_chunks("bob/harbor-ferry-schedule.md"))
    CoreKBStore(chroma_client, fake_ef).add_chunks("coreH", 1, md_chunks("core-kb/tessellate-holidays.md"))
    return chroma_client


def search_as(client, user_id, ef, text):
    return [h for s in readable_stores(client, user_id, ef) for h in s.query(text, n_results=10)]


def test_alice_never_sees_bob(populated, fake_ef):
    hits = search_as(populated, "alice", fake_ef, "MV Quillon ferry Pier 9 captain Ysolde Marrick fare crowns")
    for h in hits:
        print("alice ->", h["collection"], h["id"], h["metadata"]["owner_id"] or "(core)")
    assert hits, "alice still gets her own and core chunks"
    assert {h["metadata"]["owner_id"] for h in hits} <= {"alice", ""}
    assert {h["collection"] for h in hits} <= {"user_alice", "core_kb"}
    assert not any("Quillon" in h["document"] for h in hits)


def test_bob_never_sees_alice(populated, fake_ef):
    hits = search_as(populated, "bob", fake_ef, "Hydra-7 sensor tomato beds Orin Castellano")
    assert hits
    assert {h["metadata"]["owner_id"] for h in hits} <= {"bob", ""}
    assert not any("Hydra" in h["document"] for h in hits)


def test_both_users_read_core_kb(populated, fake_ef):
    for user in ("alice", "bob"):
        top = [h for h in search_as(populated, user, fake_ef, "Founders' Day holiday Tessellate Labs") if h["collection"] == "core_kb"]
        print(user, "core top:", [h["id"] for h in top])
        assert any("14 March" in h["document"] for h in top)


def test_store_cannot_target_another_collection(populated, fake_ef):
    with pytest.raises(ValueError):
        UserDocumentStore(populated, "user_bob/../bob", fake_ef)
    assert UserDocumentStore(populated, "alice", fake_ef).name == "user_alice"
