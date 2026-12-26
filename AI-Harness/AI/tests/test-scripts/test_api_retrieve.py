import pytest
from fastapi.testclient import TestClient
from p5_corpus import p5_client, p5_ef  # noqa: F401
from ai_service.api.app import create_app
from ai_service.api.deps import get_chroma_client
from ai_service.api.routes_retrieve import get_embedding_function


@pytest.fixture()
def http(p5_client, p5_ef):
    app = create_app()
    app.dependency_overrides[get_chroma_client] = lambda: p5_client
    app.dependency_overrides[get_embedding_function] = lambda: p5_ef
    return TestClient(app)


def test_sparse_returns_contract_shape(http):
    r = http.post("/ai/retrieve", json={"user_id": "alice", "query": "ZX-4471", "strategy": "sparse", "k": 3})
    print("\n", r.json())
    assert r.status_code == 200
    (hit,) = r.json()["results"]
    assert set(hit) == {"content", "metadata", "score"}
    assert hit["metadata"]["chunk_id"] == "a11ce0000001:v1:0"
    assert hit["metadata"]["owner_type"] == "user"


def test_dense_with_where_filter(http):
    body = {"user_id": "alice", "query": "pipette tips and nitrile gloves", "strategy": "dense",
            "k": 3, "where": {"content_type": "table"}}
    results = http.post("/ai/retrieve", json=body).json()["results"]
    assert [x["metadata"]["chunk_id"] for x in results] == ["a11ce0000001:v1:2"]


def test_strategy_defaults_to_dense(http):
    r = http.post("/ai/retrieve", json={"user_id": "alice", "query": "lamp warm up"})
    assert r.status_code == 200 and len(r.json()["results"]) == 4


def test_bob_cannot_reach_alices_code(http):
    r = http.post("/ai/retrieve", json={"user_id": "bob", "query": "ZX-4471", "strategy": "sparse", "k": 3})
    assert r.json() == {"results": []}


@pytest.mark.parametrize("body", [
    {"user_id": "alice", "query": "x", "strategy": "hybrid", "k": 3},
    {"user_id": "alice", "query": "x", "strategy": "dense", "k": 0},
    {"user_id": "Bob!", "query": "x", "strategy": "dense", "k": 3},
    {"user_id": "alice", "query": "", "strategy": "dense", "k": 3},
])
def test_invalid_body_is_422(http, body):
    assert http.post("/ai/retrieve", json=body).status_code == 422


def test_malformed_where_is_400(http):
    body = {"user_id": "alice", "query": "x", "strategy": "dense", "k": 3, "where": {"$bogus": 1}}
    assert http.post("/ai/retrieve", json=body).status_code == 400
