# AI/tests/test-scripts/test_llm_live.py
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_service.api import routes_chat
from ai_service.api.app import create_app
from ai_service.api.auth import get_backend_http
from ai_service.config import get_settings
from ai_service.llm.chat import ChatSession, ask_once
from ai_service.llm.client import (check_connection, check_embeddings, get_chroma_embedding_function,
                           get_embeddings, get_openai_client, is_verified)
from ai_service.llm.fakes import FakeBackendHttp

pytestmark = pytest.mark.live
ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
FACT = SCRIPT["multi_turn"]["fact"]


@pytest.fixture(scope="module")
def chat_settings():
    s = get_settings()
    if not s.llm_api_key or not s.llm_base_url:
        pytest.skip("LLM_API_KEY or LLM_BASE_URL is empty in AI-Harness/.env (see P0-07)")
    status = check_connection(settings=s)
    if not status["ok"]:
        pytest.skip(f"chat provider not usable: {status['error']}")
    assert is_verified("chat", s.chat_model)    # baseline: later 403s now mean budget exhausted
    return s


@pytest.fixture(scope="module")
def embedding_settings():
    s = get_settings()
    if not s.embedding_api_key or not s.llm_base_url:
        pytest.skip("EMBEDDING_API_KEY or LLM_BASE_URL is empty in AI-Harness/.env (see P0-07)")
    status = check_embeddings(settings=s)
    if not status["ok"]:
        pytest.skip(f"embedding provider not usable: {status['error']}")
    return s


def test_live_single_prompt(chat_settings):
    reply = ask_once(SCRIPT["single_prompt"]["user"], system_prompt=SCRIPT["system_prompt"],
                     settings=chat_settings)
    print("single reply:", reply)
    assert reply.strip()


def test_live_multi_turn_recalls_fictional_fact(chat_settings):
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    session = ChatSession("live-mt", get_openai_client(settings=chat_settings),
                          chat_settings.chat_model, owner_id="alice", system_prompt=SCRIPT["system_prompt"])
    print("turn 1:", session.ask(t1["user"]))
    reply = session.ask(t2["user"])
    print("turn 2:", reply)
    assert t2["expect_contains"].lower() in reply.lower()


def test_live_new_session_does_not_know_fact(chat_settings):
    session = ChatSession("live-iso", get_openai_client(settings=chat_settings),
                          chat_settings.chat_model, owner_id="alice", system_prompt=SCRIPT["system_prompt"])
    reply = session.ask(SCRIPT["isolation"]["session_b_user"])
    print("fresh session:", reply)
    assert FACT.lower() not in reply.lower()


def test_live_route_two_turns(chat_settings):
    routes_chat.reset_session_store()
    app = create_app()
    app.dependency_overrides[get_backend_http] = lambda: FakeBackendHttp(known_users={"alice"})  # no backend needed
    client = TestClient(app)
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    headers = {"X-User-Id": "alice"}
    sid = client.post("/ai/chat", json={"message": t1["user"]}, headers=headers).json()["session_id"]
    body = client.post("/ai/chat", json={"session_id": sid, "message": t2["user"]}, headers=headers).json()
    routes_chat.reset_session_store()
    assert body["turns"] == 2 and FACT.lower() in body["reply"].lower()


def test_live_embeddings_langchain_and_chroma_agree_on_dims(embedding_settings):
    v = get_embeddings(settings=embedding_settings).embed_query("battery warranty")
    ef_v = get_chroma_embedding_function(settings=embedding_settings)(["battery warranty"])[0]
    print("dims:", len(v))
    assert len(v) == len(ef_v) > 0
