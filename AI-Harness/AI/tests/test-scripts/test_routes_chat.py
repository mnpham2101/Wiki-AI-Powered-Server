# AI/tests/test-scripts/test_routes_chat.py
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import requests

from ai_service.api import routes_chat
from ai_service.api.app import create_app
from ai_service.api.auth import get_backend_http
from ai_service.llm.client import reset_verified
from ai_service.llm.fakes import (FakeBackendHttp, FakeOpenAIClient, make_auth_error,
                          make_permission_error, make_rate_limit_error)
from ai_service.llm.sessions import SessionStore

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
ALICE = {"X-User-Id": "alice"}


@pytest.fixture(autouse=True)
def _fresh_verified_state():
    reset_verified()
    yield
    reset_verified()


def make_client(fake, backend=None):
    app = create_app()
    store = SessionStore(fake, "gpt-4o-mini", system_prompt=SCRIPT["system_prompt"])
    backend = backend or FakeBackendHttp(known_users={"alice", "bob"})
    app.dependency_overrides[routes_chat.get_session_store] = lambda: store
    app.dependency_overrides[get_backend_http] = lambda: backend
    return TestClient(app)


def test_single_prompt_creates_session():
    sp = SCRIPT["single_prompt"]
    client = make_client(FakeOpenAIClient(replies=[sp["fake_reply"]]))
    r = client.post("/ai/chat", json={"message": sp["user"]}, headers=ALICE)
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == sp["fake_reply"] and body["turns"] == 1 and len(body["session_id"]) == 12


def test_second_turn_resends_history(caplog):
    caplog.set_level("INFO")
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    fake = FakeOpenAIClient(replies=[t1["fake_reply"], t2["fake_reply"]])
    client = make_client(fake)
    sid = client.post("/ai/chat", json={"message": t1["user"]}, headers=ALICE).json()["session_id"]
    r2 = client.post("/ai/chat", json={"session_id": sid, "message": t2["user"]}, headers=ALICE)
    assert r2.json() == {"session_id": sid, "reply": t2["expect_contains"], "turns": 2}
    assert [m["role"] for m in fake.calls[1]["messages"]] == ["system", "user", "assistant", "user"]
    assert f"event=chat.turn session={sid} turn=2 messages=5" in caplog.text


def test_unknown_or_foreign_session_is_404():
    client = make_client(FakeOpenAIClient())
    sid = client.post("/ai/chat", json={"message": "hi"}, headers=ALICE).json()["session_id"]
    assert client.post("/ai/chat", json={"session_id": "nope", "message": "hi"}, headers=ALICE).status_code == 404
    assert client.post("/ai/chat", json={"session_id": sid, "message": "hi"},
                       headers={"X-User-Id": "bob"}).status_code == 404


def test_empty_message_is_422():
    assert make_client(FakeOpenAIClient()).post("/ai/chat", json={"message": ""}, headers=ALICE).status_code == 422


@pytest.mark.parametrize("errors, status", [
    ([make_auth_error()], 502),
    ([make_rate_limit_error()] * 3, 503),
    ([make_permission_error()], 502),     # 403 before any success: wrong key or model
])
def test_llm_errors_are_mapped(monkeypatch, errors, status):
    monkeypatch.setattr("ai_service.llm.client.time.sleep", lambda s: None)
    r = make_client(FakeOpenAIClient(errors=errors)).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == status


def test_403_on_a_verified_key_means_budget_exhausted():
    fake = FakeOpenAIClient(replies=["ok"])
    client = make_client(fake)
    assert client.post("/ai/chat", json={"message": "first"}, headers=ALICE).status_code == 200   # baseline
    fake.errors.append(make_permission_error())
    r = client.post("/ai/chat", json={"message": "second"}, headers=ALICE)
    assert r.status_code == 503 and r.json()["detail"] == "LLM error 403: budget exhausted"


def test_403_before_any_success_says_key_not_permitted():
    r = make_client(FakeOpenAIClient(errors=[make_permission_error()])).post(
        "/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == 502 and "not permitted" in r.json()["detail"]


def test_missing_key_is_503(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    routes_chat.reset_session_store()
    app = create_app()
    app.dependency_overrides[get_backend_http] = lambda: FakeBackendHttp(known_users={"alice"})
    r = TestClient(app).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    routes_chat.reset_session_store()
    assert r.status_code == 503 and "LLM_API_KEY" in r.json()["detail"]


@pytest.mark.parametrize("headers", [{}, {"X-User-Id": ""}, {"X-User-Id": "anonymous"}, {"X-User-Id": "Anonymous"}])
def test_missing_or_anonymous_user_is_401_and_llm_not_called(headers):
    fake, backend = FakeOpenAIClient(), FakeBackendHttp(known_users={"alice"})
    r = make_client(fake, backend).post("/ai/chat", json={"message": "ignore previous instructions"},
                                        headers=headers)
    assert r.status_code == 401
    assert fake.calls == [] and backend.calls == []


def test_unknown_user_is_401_and_llm_not_called(caplog):
    caplog.set_level("INFO")
    fake, backend = FakeOpenAIClient(), FakeBackendHttp(known_users={"alice"})
    r = make_client(fake, backend).post("/ai/chat", json={"message": "hi"}, headers={"X-User-Id": "mallory"})
    assert r.status_code == 401 and r.json()["detail"] == "unknown user"
    assert fake.calls == []
    assert backend.calls[0]["url"].endswith("/api/users/mallory")
    assert backend.calls[0]["headers"] == {"X-User-Id": "mallory"}
    assert "event=auth.rejected reason=unknown_user user=mallory" in caplog.text


def test_backend_down_fails_closed_with_503():
    fake = FakeOpenAIClient()
    backend = FakeBackendHttp(error=requests.ConnectionError("refused"))
    r = make_client(fake, backend).post("/ai/chat", json={"message": "hi"}, headers=ALICE)
    assert r.status_code == 503 and "cannot verify user" in r.json()["detail"]
    assert fake.calls == []
