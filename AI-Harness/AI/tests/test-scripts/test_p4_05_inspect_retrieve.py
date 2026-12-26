import pytest
from ai_service.vectorstore.chroma_ops import get_embedding, get_items, inspect, open_collection


@pytest.fixture
def loaded(chroma_client, fake_ef, products):
    col = open_collection(chroma_client, "products", fake_ef)
    col.add(ids=[p["id"] for p in products], documents=[p["text"] for p in products],
            metadatas=[{k: p[k] for k in ("category", "price", "in_stock")} for p in products])
    return col


def test_empty_collection(chroma_client, fake_ef):
    col = open_collection(chroma_client, "empty_one", fake_ef)
    assert inspect(col)["count"] == 0
    assert get_items(col) == []


def test_count_peek_get(loaded):
    summary = inspect(loaded)
    print("inspect:", summary)
    assert summary == {"name": "products", "count": 6, "peek_ids": ["p1", "p2"]}

    item = get_items(loaded, ids=["p3"])[0]
    print("p3:", item)
    assert "Hushwave" in item["document"] and item["metadata"]["category"] == "audio"

    cheap = sorted(r["id"] for r in get_items(loaded, where={"price": {"$lt": 100}}))
    print("price < 100:", cheap)
    assert cheap == ["p4", "p5", "p6"]

    assert len(get_embedding(loaded, "p1")) == 64
