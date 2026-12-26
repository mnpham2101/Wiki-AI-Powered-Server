import pytest

from ai_service.vectorstore.chroma_ops import add_items, get_items, open_collection, query, where_all


@pytest.fixture
def col(chroma_client, fake_ef, products):
    c = open_collection(chroma_client, "products", fake_ef)
    add_items(c, products)
    return c


def ids(hits):
    return [h["id"] for h in hits]


def test_single_condition(col):
    hits = query(col, "something to listen to music", n_results=5, where={"category": "audio"})
    print("audio:", ids(hits))
    assert sorted(ids(hits)) == ["p3", "p4"]


def test_and_condition(col):
    where = {"$and": [{"category": "audio"}, {"price": {"$lt": 100}}, {"in_stock": True}]}
    assert ids(query(col, "speaker", n_results=5, where=where)) == ["p4"]


def test_in_operator_and_get_with_filter(col):
    assert sorted(ids(query(col, "cooking", n_results=5, where={"category": {"$in": ["kitchen"]}}))) == ["p5", "p6"]
    out_of_stock = sorted(r["id"] for r in get_items(col, where={"in_stock": False}))
    print("out of stock:", out_of_stock)
    assert out_of_stock == ["p2", "p6"]


def test_where_document_contains(col):
    assert ids(query(col, "music", n_results=2, where_document={"$contains": "Bluetooth"})) == ["p4"]


def test_type_must_match(col):
    assert query(col, "laptop", n_results=5, where={"price": "899"}) == []


def test_where_all_builder():
    assert where_all(doc_id="d1") == {"doc_id": "d1"}
    assert where_all(doc_id="d1", version=2) == {"$and": [{"doc_id": "d1"}, {"version": 2}]}
