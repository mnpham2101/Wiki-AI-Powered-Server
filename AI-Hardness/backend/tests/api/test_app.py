import subprocess
import sys
from pathlib import Path

import pytest

from app.api.defaults import OpenAILLM, build_default_deps
from app.api.deps import Settings
from app.api.ports import ChatMessage, LLMError
from app.vectorstore.embedder import EmbeddingError


class _Llm:
    def complete(self, messages, *, timeout):
        return "x"


def test_health_reports_llm_configured(make_client):
    assert make_client().get("/api/health").json() == {
        "status": "ok",
        "llm_configured": False,
        "provider": "offline",
        "fallback_provider": None,
        "embedding_provider": "fake",
        "vector_store_ok": True,
    }
    assert make_client(llm=_Llm()).get("/api/health").json() == {
        "status": "ok",
        "llm_configured": True,
        "provider": "openai",
        "fallback_provider": None,
        "embedding_provider": "fake",
        "vector_store_ok": True,
    }


def test_cors_allows_configured_origin(make_client):
    r = make_client().get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    r = make_client().get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_docs_and_openapi(make_client):
    client = make_client()
    assert client.get("/docs").status_code == 200
    assert "/api/health" in client.get("/openapi.json").json()["paths"]


def test_main_imports_without_key_or_other_packages():
    """Fresh interpreter: other tests import the Phase 3 packages, so sys.modules here is not clean."""
    code = "; ".join([
        "import os, sys",
        "os.environ.pop('OPENAI_API_KEY', None)",
        "os.environ.pop('GEMINI_API_KEY', None)",
        "import app.main",
        "loaded = [n for n in ('app.rag', 'app.prompts', 'app.vectorstore') if n in sys.modules]",
        "assert not loaded, loaded",
        "from fastapi.testclient import TestClient",
        "assert TestClient(app.main.app).get('/api/health').json()['llm_configured'] is False",
    ])
    backend = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-c", code], cwd=backend, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_default_deps_wire_llm_only_with_key():
    assert build_default_deps(Settings()).llm is None
    deps = build_default_deps(Settings(openai_api_key="k"))
    assert deps.llm is not None and deps.ingestor is not None


def test_upload_reports_embedding_service_errors(make_client):
    class BrokenIngestor:
        def ingest(self, path, workspace_id, process_id):
            raise EmbeddingError("OPENAI_API_KEY is not set")

    r = make_client(ingestor=BrokenIngestor()).post(
        "/api/upload",
        data={"workspace_id": "demo", "process_id": "SWE.3"},
        files={"file": ("sample.md", "# Hello\n", "text/markdown")},
    )
    assert r.status_code == 503, r.text
    body = r.json()["error"]
    assert body["code"] == "embedding_failed"
    assert "OPENAI_API_KEY" in body["message"] or "embedding" in body["message"].lower()


class _Completions:
    def __init__(self, result):
        self.result = result

    def create(self, **kw):
        if isinstance(self.result, Exception):
            raise self.result
        message = type("M", (), {"content": self.result})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})


def _llm_with(result):
    llm = OpenAILLM("k", "m")
    llm._client = type("C", (), {"chat": type("H", (), {"completions": _Completions(result)})})
    return llm


def test_openai_adapter_maps_failures_to_llm_error():
    msgs = [ChatMessage("user", "hi")]
    assert _llm_with("answer").complete(msgs, timeout=1) == "answer"
    for bad in (TimeoutError("t"), "  ", None):
        with pytest.raises(LLMError):
            _llm_with(bad).complete(msgs, timeout=1)
