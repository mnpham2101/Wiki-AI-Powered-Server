from ai_service.vectorstore.chroma_ops import add_items, get_items, open_collection


def test_add_products(chroma_client, fake_ef, products, caplog):
    caplog.set_level("INFO")
    col = open_collection(chroma_client, "products", fake_ef)
    assert add_items(col, products) == 6
    print("count:", col.count(), "| p2:", get_items(col, ids=["p2"])[0]["metadata"])
    assert col.count() == 6
    assert "event=items.added collection=products count=6" in caplog.text


def test_add_with_precomputed_embedding(chroma_client, fake_ef):
    col = open_collection(chroma_client, "products", fake_ef)
    text = "Brightloom desk lamp with a warm light"
    add_items(col, [{"id": "p7", "text": text, "category": "home", "price": 42, "in_stock": True}],
              embeddings=[list(map(float, v)) for v in fake_ef([text])])
    assert get_items(col, ids=["p7"])[0]["metadata"]["price"] == 42


def test_add_existing_id_is_ignored(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    add_items(col, products)
    add_items(col, [{"id": "p1", "text": "Replaced text"}])
    doc = get_items(col, ids=["p1"])[0]["document"]
    print("p1 after duplicate add:", doc)
    assert doc.startswith("Featherlight Orbit")
