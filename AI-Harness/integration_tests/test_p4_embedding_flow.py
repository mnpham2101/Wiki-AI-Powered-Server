import os
import pathlib
import re
import tempfile

# Both services build an app at import time; point them at a scratch dir first so nothing lands in the repo.
_BOOT = tempfile.mkdtemp(prefix="p4-flow-boot-")
os.environ["SQLITE_PATH"] = os.path.join(_BOOT, "boot.db")
os.environ["KNOWLEDGE_ROOT"] = os.path.join(_BOOT, "Knowledge")
os.environ["CHROMA_PATH"] = os.path.join(_BOOT, "chroma")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "AI" / "tests" / "test-assets" / "p4-vectorstore"
FLOW = ["file.uploaded", "file.embedding_approved", "embedding.requested", "embedding.started",
        "backend.file_fetched", "embedding.chunked", "embedding.deleted", "embedding.added",
        "embedding.verified", "file.embedded"]


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    from app.ai_client import AIClient, get_ai_client
    from app.main import create_app as create_backend
    from ai_service.api.app import create_app as create_ai
    from ai_service.api.deps import get_embedding_service
    from ai_service.backend_client import BackendClient
    from ai_service.llm.fakes import FakeEmbeddingFunction
    from ai_service.vectorstore.client import connect
    from ai_service.vectorstore.service import EmbeddingService

    backend_app, ai_app = create_backend(), create_ai()
    backend, ai = TestClient(backend_app), TestClient(ai_app)

    # A TestClient has the same .request(method, url, **kw) as requests, so backend -> AI and
    # AI -> backend both go through the in-process apps instead of the network.
    svc = EmbeddingService(connect(tmp_path / "chroma"), FakeEmbeddingFunction(),
                           BackendClient("http://backend", http=backend))
    ai_app.dependency_overrides[get_embedding_service] = lambda: svc
    backend_app.dependency_overrides[get_ai_client] = lambda: AIClient("http://ai", http=ai)
    res = backend.post("/api/users", json={"user_id": "alice", "display_name": "Alice", "role": "editor"},
                       headers={"X-User-Id": "admin"})
    assert res.status_code in (200, 201), res.text
    return backend, ai


def event_lines(caplog):
    return [f"{r.levelname:<5} | {r.name:<17} | {r.getMessage()}" for r in caplog.records if "event=" in r.getMessage()]


def test_uc1_upload_approve_then_uc2_replace_approve(services, caplog):
    backend, ai = services
    caplog.set_level("INFO")
    alice = {"X-User-Id": "alice"}

    doc_id = backend.post("/api/files", files={"file": ("greenhouse-policy.md", (ASSETS / "alice/greenhouse-policy-v1.md").read_bytes())},
                          headers=alice).json()["doc_id"]
    assert backend.post(f"/api/files/{doc_id}/approve-embedding", headers=alice).json()["version"] == 1
    v1 = ai.get("/ai/collections/user_alice/items", params={"doc_id": doc_id}).json()

    backend.put(f"/api/files/{doc_id}", files={"file": ("greenhouse-policy.md", (ASSETS / "alice/greenhouse-policy-v2.md").read_bytes())},
                headers=alice)
    r2 = backend.post(f"/api/files/{doc_id}/approve-embedding", headers=alice).json()
    v2 = ai.get("/ai/collections/user_alice/items", params={"doc_id": doc_id}).json()

    lines = event_lines(caplog)
    print("\n".join(lines))
    assert {m["version"] for m in v1["metadatas"]} == {1} and any("06:30" in d for d in v1["documents"])
    assert r2["status"] == "embedded" and {m["version"] for m in v2["metadatas"]} == {2}
    assert not any("06:30" in d for d in v2["documents"]) and any("05:15" in d for d in v2["documents"])
    assert backend.get(f"/api/files/{doc_id}", headers=alice).json()["status"] == "embedded"

    seen = [re.search(r"event=(\S+)", l).group(1) for l in lines]
    flow = [e for e in seen if e in FLOW or e == "file.replaced"]
    assert flow == FLOW + ["file.replaced"] + FLOW[1:]          # UC-1 then UC-2, in order
    verified = [l for l in lines if "event=embedding.verified" in l]
    assert "versions=[1]" in verified[0] and "versions=[2]" in verified[1]
