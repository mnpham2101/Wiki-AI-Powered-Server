from ai_service.vectorstore.chroma_ops import add_items, open_collection, query


def test_query_returns_closest_first(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    add_items(col, products)
    hits = query(col, "wireless noise-cancelling headphones", n_results=3)
    for h in hits:
        print(f"{h['distance']:.3f} | {h['id']} | {h['document']} | {h['metadata']['price']} USD")
    assert hits[0]["id"] == "p3"
    assert [h["distance"] for h in hits] == sorted(h["distance"] for h in hits)
    assert len(hits) == 3


def test_query_on_empty_collection_returns_nothing(chroma_client, fake_ef):
    assert query(open_collection(chroma_client, "empty_one", fake_ef), "anything") == []
