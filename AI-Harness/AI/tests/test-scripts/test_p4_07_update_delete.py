import pytest

from ai_service.vectorstore.chroma_ops import (
    add_items, delete_items, get_embedding, get_items, open_collection, update_items, upsert_items,
)


@pytest.fixture
def col(chroma_client, fake_ef, products):
    c = open_collection(chroma_client, "products", fake_ef)
    add_items(c, products)
    return c


def test_update_metadata_and_text(col, fake_ef):
    update_items(col, ["p2"], metadatas=[{"category": "computers", "price": 1399, "in_stock": True}])
    update_items(col, ["p5"], documents=["Emberglide ceramic frying pan, 28 cm"])
    p2, p5 = get_items(col, ids=["p2"])[0], get_items(col, ids=["p5"])[0]
    print("p2:", p2["metadata"], "| p5:", p5["document"])
    assert p2["metadata"]["price"] == 1399 and p2["document"].startswith("Thunderforge")
    assert p5["document"] == "Emberglide ceramic frying pan, 28 cm"
    assert get_embedding(col, "p5") == pytest.approx(list(fake_ef(["Emberglide ceramic frying pan, 28 cm"])[0]))


def test_upsert_adds_then_replaces(col):
    upsert_items(col, [{"id": "p8", "text": "Quietkey mechanical keyboard", "category": "computers", "price": 89, "in_stock": True}])
    upsert_items(col, [{"id": "p8", "text": "Quietkey keyboard, silent switches", "category": "computers", "price": 79, "in_stock": True}])
    item = get_items(col, ids=["p8"])[0]
    assert col.count() == 7 and item["metadata"]["price"] == 79


def test_delete_by_id_and_by_filter(col):
    assert delete_items(col, ids=["p1"]) == 1
    removed = delete_items(col, where={"in_stock": False})
    print("removed by filter:", removed, "| left:", sorted(r["id"] for r in get_items(col)))
    assert removed == 2 and col.count() == 3
    with pytest.raises(ValueError):
        delete_items(col)
