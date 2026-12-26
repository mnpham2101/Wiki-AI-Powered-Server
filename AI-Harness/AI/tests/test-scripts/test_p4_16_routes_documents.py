import pytest
from fastapi.testclient import TestClient
from conftest import FakeBackendClient
from ai_service.api.app import create_app
from ai_service.api.deps import get_embedding_service
from ai_service.vectorstore.service import EmbeddingService


@pytest.fixture
def api(chroma_client, fake_ef, asset_bytes):
    app = create_app()
    svc = EmbeddingService(chroma_client, fake_ef, FakeBackendClient({"D1": asset_bytes("alice/greenhouse-policy-v1.md")}))
    app.dependency_overrides[get_embedding_service] = lambda: svc
    return TestClient(app)


BODY = {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 1, "filename": "greenhouse-policy.md"}


def test_embed_list_items_delete(api):
    r = api.post("/ai/documents/embed", json=BODY)
    print("embed:", r.status_code, r.json())
    assert r.status_code == 200 and r.json()["collection"] == "user_alice"
    n = r.json()["chunk_count"]

    cols = api.get("/ai/collections").json()
    print("collections:", cols)
    assert {"name": "user_alice", "count": n} in cols

    items = api.get("/ai/collections/user_alice/items", params={"doc_id": "D1"}).json()
    assert len(items["ids"]) == n and items["ids"][0] == "D1:v1:0"

    assert api.delete("/ai/documents/D1", params={"owner_type": "user", "owner_id": "alice"}).json() == {"deleted": n}


def test_errors(api):
    assert api.post("/ai/documents/embed", json={**BODY, "doc_id": "missing"}).status_code == 502
    assert api.post("/ai/documents/embed", json={**BODY, "owner_id": "Bad Id"}).status_code == 422
    assert api.post("/ai/documents/embed", json={**BODY, "owner_type": "team"}).status_code == 422
    assert api.get("/ai/collections/user_nobody/items").status_code == 404
