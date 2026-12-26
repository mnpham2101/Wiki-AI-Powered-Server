from ai_service.vectorstore.chroma_ops import delete_collection, get_existing_collection, list_collections, open_collection
from ai_service.vectorstore.client import connect


def test_data_survives_a_new_client(tmp_path, fake_ef, products):
    first = connect(tmp_path / "chroma")
    col = open_collection(first, "products", fake_ef)
    col.add(ids=[p["id"] for p in products[:2]], documents=[p["text"] for p in products[:2]])  # Chroma §1.6

    second = connect(tmp_path / "chroma")                       # "later, in a new program"
    reopened = get_existing_collection(second, "products", fake_ef)
    print("collections:", list_collections(second))
    assert reopened.count() == 2


def test_delete_collection_removes_it(chroma_client, fake_ef, caplog):
    caplog.set_level("INFO")
    open_collection(chroma_client, "products", fake_ef)
    open_collection(chroma_client, "scratch", fake_ef)
    delete_collection(chroma_client, "scratch")
    names = [c["name"] for c in list_collections(chroma_client)]
    print("after delete:", names)
    assert names == ["products"]
    assert "event=collection.deleted name=scratch" in caplog.text
