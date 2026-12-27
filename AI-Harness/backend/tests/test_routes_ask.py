import logging
import pytest
from fastapi.testclient import TestClient
from app.ai_client import AIServiceError, get_ai_client

class FakeAI:
    def __init__(self, fail=False): self.fail, self.calls = fail, []
    def rag_query(self, user_id, question, strategy="dense", k=4):
        self.calls.append((user_id, question, strategy, k))
        if self.fail: raise AIServiceError(503, "AI service unreachable")
        return {"answer": "every 30 days [D1]", "sources": [{"label": "D1", "doc_id": "d1", "version": 1, "source": "p.md", "chunk_index": 0}]}

@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    def _make(fake):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: fake
        c = TestClient(app)
        for uid in ("alice", "bob"):
            c.post("/api/users", json={"user_id": uid, "display_name": uid, "role": "editor"}, headers={"X-User-Id": "admin"})
        return c
    return _make

def test_forwards_header_user_not_body_user(make_client):
    fake = FakeAI(); c = make_client(fake)
    r = c.post("/api/ask", json={"question": "Q?", "user_id": "bob"}, headers={"X-User-Id": "alice"})
    assert r.status_code == 200 and r.json()["answer"] == "every 30 days [D1]"
    assert fake.calls == [("alice", "Q?", "dense", 4)]

def test_unknown_user_is_401(make_client):
    assert make_client(FakeAI()).post("/api/ask", json={"question": "Q?"}).status_code == 401

def test_empty_question_is_422(make_client):
    assert make_client(FakeAI()).post("/api/ask", json={"question": ""}, headers={"X-User-Id": "alice"}).status_code == 422

def test_ai_down_is_502(make_client):
    r = make_client(FakeAI(fail=True)).post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "alice"})
    assert r.status_code == 502 and r.json() == {"detail": "AI service unavailable"}

def test_logs_received_and_answered(make_client, caplog):
    c = make_client(FakeAI())
    caplog.set_level(logging.INFO, logger="backend.ai_client")
    c.post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "alice"})
    assert "event=ask.received user=alice strategy=dense k=4 question_chars=2" in caplog.text
    assert "event=ask.answered user=alice sources=1" in caplog.text
