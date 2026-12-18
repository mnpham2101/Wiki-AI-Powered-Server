import pytest
import requests
from fastapi.testclient import TestClient

from app.ai_client import AIClient, get_ai_client
from tests.fake_ai_http import FakeHttp, FakeResponse

ADMIN = {"X-User-Id": "admin"}   # seeded by init_db (SEED_ADMIN_ID default)


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    monkeypatch.setenv("SEED_ADMIN_ID", "admin")

    def _make(http):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: AIClient("http://ai.test", http=http)
        return TestClient(app)
    return _make


def test_two_turn_chat_is_proxied_with_session_id(make_client):
    http = FakeHttp([FakeResponse(200, {"session_id": "3f9a1c2b7d0e", "reply": "Noted.", "turns": 1}),
                     FakeResponse(200, {"session_id": "3f9a1c2b7d0e", "reply": "VELVET-ANCHOR-417", "turns": 2})])
    client = make_client(http)
    r1 = client.post("/api/chat", json={"message": "Remember VELVET-ANCHOR-417"}, headers=ADMIN)
    r2 = client.post("/api/chat", json={"session_id": r1.json()["session_id"], "message": "Codename?"},
                     headers=ADMIN)
    assert r1.json() == {"session_id": "3f9a1c2b7d0e", "reply": "Noted."}
    assert r2.json()["reply"] == "VELVET-ANCHOR-417"
    assert http.calls[1]["json"] == {"session_id": "3f9a1c2b7d0e", "message": "Codename?"}
    assert http.calls[1]["headers"] == {"X-User-Id": "admin"}


def test_missing_or_unknown_user_is_401_and_ai_not_called(make_client):
    http = FakeHttp()
    client = make_client(http)
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.post("/api/chat", json={"message": "hi"}, headers={"X-User-Id": "ghost"}).status_code == 401
    assert http.calls == []


def test_empty_message_is_422(make_client):
    assert make_client(FakeHttp()).post("/api/chat", json={"message": ""}, headers=ADMIN).status_code == 422


def test_ai_404_passes_through(make_client):
    http = FakeHttp([FakeResponse(404, {"detail": "session not found"})])
    r = make_client(http).post("/api/chat", json={"session_id": "nope", "message": "hi"}, headers=ADMIN)
    assert r.status_code == 404 and r.json()["detail"] == "session not found"


def test_ai_down_is_503(make_client):
    r = make_client(FakeHttp(error=requests.ConnectionError())).post(
        "/api/chat", json={"message": "hi"}, headers=ADMIN)
    assert r.status_code == 503 and r.json()["detail"] == "AI service unreachable"


def test_ai_500_becomes_502(make_client):
    r = make_client(FakeHttp([FakeResponse(500, "boom")])).post(
        "/api/chat", json={"message": "hi"}, headers=ADMIN)
    assert r.status_code == 502
