import logging

from app.api.ports import LLMError
from app.ingestion import IngestionError

from .fakes import MARKDOWN, FakeIngestor, FakeLLM, FakeRenderer, FakeRetriever, make_chunk


def _assert_contract(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code and body["error"]["message"]
    return body["error"]


def _query(client, **body):
    return client.post("/api/query", json={"workspace_id": "demo", "question": "q", **body})


def _upload(client, name, data):
    return client.post("/api/upload", data={"workspace_id": "demo"}, files={"file": (name, data)})


def _full(make_client, seed_workspace, **over):
    seed_workspace("demo")
    ports = dict(retriever=FakeRetriever([make_chunk(1)]), renderer=FakeRenderer(), llm=FakeLLM())
    return make_client(**{**ports, **over})


def test_400_invalid_id_on_query(make_client, seed_workspace):
    client = _full(make_client, seed_workspace)
    _assert_contract(client.post("/api/query", json={"workspace_id": "../x", "question": "q"}), 400, "invalid_id")
    _assert_contract(_query(client, process_id="a b"), 400, "invalid_id")


def test_404_workspace_without_documents(make_client):
    client = make_client(retriever=FakeRetriever([make_chunk(1)]), renderer=FakeRenderer(), llm=FakeLLM())
    _assert_contract(_query(client), 404, "workspace_not_found")


def test_404_unknown_file_and_download(make_client):
    client = make_client(ingestor=FakeIngestor())
    params = {"workspace_id": "demo"}
    _assert_contract(client.get(f"/api/files/{'0' * 32}/download", params=params), 404, "file_not_found")
    fid = _upload(client, "spec.md", MARKDOWN).json()["file_id"]
    d = client.get(f"/api/files/{fid}/download", params=params)
    assert d.status_code == 200 and d.content == MARKDOWN
    _assert_contract(client.get("/api/files/not-an-id/download", params=params), 404, "file_not_found")
    _assert_contract(client.get("/api/nope"), 404, "not_found")


def test_413_415_422_on_upload(make_client, settings):
    client = make_client(ingestor=FakeIngestor(error=IngestionError("bad file")))
    _assert_contract(_upload(client, "a.md", b"x" * (settings.max_upload_bytes + 1)), 413, "file_too_large")
    _assert_contract(_upload(client, "a.exe", b"x"), 415, "unsupported_type")
    assert _assert_contract(_upload(client, "a.md", b"x"), 422, "ingestion_failed")["message"] == "bad file"


def test_422_validation_errors(make_client, seed_workspace):
    client = _full(make_client, seed_workspace)
    _assert_contract(_query(client, question=""), 422, "validation_error")
    _assert_contract(_query(client, k=99), 422, "validation_error")
    _assert_contract(_query(client, mode="poem"), 422, "validation_error")
    _assert_contract(client.post("/api/upload", data={"workspace_id": "demo"}), 422, "validation_error")


def test_500_llm_not_configured_but_app_still_serves(make_client, seed_workspace):
    seed_workspace("demo")
    client = make_client(retriever=FakeRetriever(), renderer=FakeRenderer(), ingestor=FakeIngestor())
    err = _assert_contract(_query(client), 500, "llm_not_configured")
    assert "OPENAI_API_KEY" in err["message"]
    assert client.get("/api/health").json() == {
        "status": "ok",
        "llm_configured": False,
        "provider": "offline",
        "fallback_provider": None,
        "embedding_provider": "fake",
        "vector_store_ok": True,
    }
    assert _upload(client, "a.md", MARKDOWN).status_code == 200


def test_503_retrieval_backend_not_wired(make_client, seed_workspace):
    seed_workspace("demo")
    _assert_contract(_query(make_client(llm=FakeLLM())), 503, "rag_not_configured")


def test_502_llm_failure_hides_provider_text(make_client, seed_workspace):
    client = _full(make_client, seed_workspace, llm=FakeLLM(error=LLMError("sk-SECRET provider said no")))
    err = _assert_contract(_query(client), 502, "llm_error")
    assert "SECRET" not in err["message"]


def test_500_unexpected_leaks_nothing(make_client, seed_workspace, caplog):
    class Boom(FakeRetriever):
        def retrieve(self, *a, **kw):
            raise RuntimeError("/srv/secret/path exploded")

    client = _full(make_client, seed_workspace, retriever=Boom())
    with caplog.at_level(logging.ERROR):
        r = _query(client)
    err = _assert_contract(r, 500, "internal_error")
    assert "secret" not in err["message"] and "secret" not in r.text
    assert "exploded" in caplog.text  # detail is logged server-side
