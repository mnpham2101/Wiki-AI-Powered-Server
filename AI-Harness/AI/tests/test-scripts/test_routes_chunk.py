import pytest
from fastapi.testclient import TestClient

from ai_service.api.app import create_app
from ai_service.llm.fakes import FakeEmbeddings


@pytest.fixture
def client():
    # Built in the fixture (setup phase): create_app() calls setup_logging(force=True), which
    # would remove caplog's handler if it ran inside the test body.
    return TestClient(create_app())


def test_post_chunk_returns_chunks_with_metadata(client, caplog):
    caplog.set_level("INFO", logger="ai.chunking")
    body = {"text": "Intro.\n\n![Dome](dome.svg)\n\nOutro.", "strategy": "text_image",
            "metadata": {"source": "dome.md", "file_type": "md"}}
    r = client.post("/ai/chunk", json=body)
    print(r.json())
    assert r.status_code == 200
    chunks = r.json()["chunks"]
    assert [c["metadata"]["content_type"] for c in chunks] == ["text", "image", "text"]
    assert chunks[1]["metadata"]["image_src"] == "dome.svg"
    assert chunks[1]["metadata"]["source"] == "dome.md"
    assert "event=chunk.done strategy=text_image input_docs=1 chunks=3" in caplog.text


def test_post_chunk_passes_params(client):
    r = client.post("/ai/chunk", json={"text": "one two three four five six", "strategy": "token",
                                       "params": {"chunk_size": 3, "chunk_overlap": 0}})
    print(r.json())
    assert [c["metadata"]["token_count"] for c in r.json()["chunks"]] == [3, 3]


def test_post_chunk_semantic_uses_get_embeddings(client, monkeypatch):
    monkeypatch.setattr("ai_service.chunking.semantic.get_embeddings", lambda: FakeEmbeddings())
    r = client.post("/ai/chunk", json={"text": "Coffee beans. Coffee grinder.", "strategy": "semantic"})
    print(r.json())
    assert r.status_code == 200
    assert len(r.json()["chunks"]) == 1


def test_unknown_strategy_is_422_and_bad_param_is_400(client):
    assert client.post("/ai/chunk", json={"text": "x", "strategy": "sentences"}).status_code == 422
    r = client.post("/ai/chunk", json={"text": "x", "strategy": "token", "params": {"size": 3}})
    print(r.json())
    assert r.status_code == 400
