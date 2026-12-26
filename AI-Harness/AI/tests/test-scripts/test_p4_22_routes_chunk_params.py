import pytest
from fastapi.testclient import TestClient
from conftest import FakeBackendClient
from ai_service.api.app import create_app
from ai_service.api.deps import get_embedding_service
from ai_service.vectorstore.service import EmbeddingService
from conftest import P4_ASSETS

PDF = P4_ASSETS.parent / "p2-parsers" / "quarterly-safety-report.pdf"
BODY = {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 1, "filename": "greenhouse-policy.md"}


@pytest.fixture
def api(chroma_client, fake_ef, asset_bytes):
    app = create_app()
    files = {"D1": asset_bytes("alice/greenhouse-policy-v1.md"), "P1": PDF.read_bytes()}
    svc = EmbeddingService(chroma_client, fake_ef, FakeBackendClient(files))
    app.dependency_overrides[get_embedding_service] = lambda: svc
    return TestClient(app)


def test_default_and_smaller_chunks(api):
    d = api.post("/ai/documents/embed", json=BODY)
    assert d.status_code == 200
    s = api.post("/ai/documents/embed", json={**BODY, "version": 2, "chunk_size": 200, "chunk_overlap": 0})
    print("default:", d.json()["chunk_count"], "small:", s.json()["chunk_count"])
    assert s.status_code == 200 and s.json()["chunk_count"] > d.json()["chunk_count"]


@pytest.mark.parametrize("extra", [
    {"chunk_size": 0}, {"chunk_overlap": -1}, {"chunk_size": 100, "chunk_overlap": 100}, {"chunk_size": "abc"},
])
def test_invalid_params_rejected(api, extra):
    assert api.post("/ai/documents/embed", json={**BODY, **extra}).status_code == 422


def test_splitter_value_error_is_422(api):
    r = api.post("/ai/documents/embed", json={**BODY, "doc_id": "P1", "filename": "quarterly-safety-report.pdf",
                                              "chunk_size": 100})
    print("pdf:", r.status_code, r.json())
    assert r.status_code == 422


def test_rejected_request_keeps_stored_version(api):
    assert api.post("/ai/documents/embed", json=BODY).status_code == 200
    before = api.get("/ai/collections/user_alice/items", params={"doc_id": "D1"}).json()
    assert api.post("/ai/documents/embed", json={**BODY, "version": 2, "chunk_size": 100, "chunk_overlap": 100}).status_code == 422
    after = api.get("/ai/collections/user_alice/items", params={"doc_id": "D1"}).json()
    assert after["ids"] == before["ids"] and all(i.startswith("D1:v1:") for i in after["ids"])
