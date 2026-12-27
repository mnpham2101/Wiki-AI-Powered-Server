import pytest
from fastapi.testclient import TestClient
import ai_service.api.routes_rag as routes
import ai_service.rag.chain as chain
from ai_service.api.deps import get_chroma_client
from ai_service.api.routes_retrieve import get_embedding_function
from ai_service.llm.fakes import make_echo_chat_model
from ai_service.retrieval import RetrievedChunk

HIT = RetrievedChunk("Inspect every 30 days.", {"owner_type": "user", "owner_id": "alice", "doc_id": "d1", "version": 1,
                                                "source": "policy.md", "chunk_index": 0, "chunk_id": "d1:v1:0"}, 0.9)

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    from ai_service.api.app import create_app
    monkeypatch.setattr(chain, "retrieve", lambda *a, **kw: [HIT])
    app = create_app()
    app.dependency_overrides[routes.chat_model_dep] = make_echo_chat_model
    app.dependency_overrides[get_chroma_client] = lambda: None
    app.dependency_overrides[get_embedding_function] = lambda: None
    return TestClient(app)

def test_returns_answer_and_sources(client):
    r = client.post("/ai/rag/query", json={"user_id": "alice", "question": "How often?", "strategy": "dense", "k": 4})
    assert r.status_code == 200
    assert "every 30 days" in r.json()["answer"]
    assert r.json()["sources"] == [{"label": "D1", "doc_id": "d1", "version": 1, "source": "policy.md", "chunk_index": 0}]

@pytest.mark.parametrize("body", [
    {"user_id": "alice", "question": "Q", "strategy": "hybrid"},
    {"user_id": "../bob", "question": "Q"},
    {"user_id": "alice", "question": ""},
])
def test_rejects_invalid_input(client, body):
    assert client.post("/ai/rag/query", json=body).status_code == 422

def test_llm_failure_maps_to_502(client, monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("provider down")
    monkeypatch.setattr(routes, "answer_question", boom)
    r = client.post("/ai/rag/query", json={"user_id": "alice", "question": "Q"})
    assert r.status_code == 502 and r.json() == {"detail": "LLM call failed"}
