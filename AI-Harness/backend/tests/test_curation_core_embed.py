import pytest
from fastapi.testclient import TestClient
from app.ai_client import AIServiceError, get_ai_client

GLOSSARY = b"# Brightwater Core Glossary\n\n## Quiet Hold\n\nA Quiet Hold is the 11-minute cool-down after landing.\n"

class FakeAI:
    def __init__(self, fail=False): self.fail, self.calls = fail, []
    def embed_document(self, owner_id, doc_id, version, filename, *, owner_type="user", source_user_id=None):
        self.calls.append({"owner_id": owner_id, "doc_id": doc_id, "version": version, "filename": filename,
                           "owner_type": owner_type, "source_user_id": source_user_id})
        if self.fail: raise AIServiceError(503, "AI service unreachable")
        return {"collection": "core_kb", "doc_id": doc_id, "version": version, "chunk_count": 1}

@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "Knowledge"))
    def _make(fake):
        from app.main import create_app
        app = create_app()
        app.dependency_overrides[get_ai_client] = lambda: fake
        c = TestClient(app)
        c.post("/api/users", json={"user_id": "alice", "display_name": "Alice", "role": "editor"}, headers={"X-User-Id": "admin"})
        c.post("/api/users", json={"user_id": "carol", "display_name": "Carol", "role": "knowledge_curator"}, headers={"X-User-Id": "admin"})
        doc = c.post("/api/files", files={"file": ("brightwater-core-glossary.md", GLOSSARY, "text/markdown")},
                     headers={"X-User-Id": "alice"}).json()
        assert c.post(f"/api/files/{doc['doc_id']}/curation", json={"core_version": "1.0"}, headers={"X-User-Id": "alice"}).status_code == 201
        return c, doc["doc_id"]
    return _make

def _accept(c, doc_id):
    return c.post(f"/api/curation/{doc_id}/accept", json={"reason": "glossary"}, headers={"X-User-Id": "carol"})

def test_accept_embeds_into_core_as_uploader(setup, caplog):
    caplog.set_level("INFO")
    fake = FakeAI(); c, doc_id = setup(fake)
    r = _accept(c, doc_id)
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert fake.calls == [{"owner_id": "", "doc_id": doc_id, "version": 1, "filename": "brightwater-core-glossary.md",
                           "owner_type": "core", "source_user_id": "alice"}]
    assert f"event=curation.core_embedded doc_id={doc_id} version=1 collection=core_kb chunks=1" in caplog.text

def test_reject_does_not_embed(setup):
    fake = FakeAI(); c, doc_id = setup(fake)
    c.post(f"/api/curation/{doc_id}/reject", json={"reason": "no"}, headers={"X-User-Id": "carol"})
    assert fake.calls == []

def test_ai_down_keeps_accept(setup, caplog):
    caplog.set_level("INFO")
    c, doc_id = setup(FakeAI(fail=True))
    r = _accept(c, doc_id)
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert f"event=curation.core_embed_failed doc_id={doc_id} status=503" in caplog.text

def test_replaced_after_review_request_is_not_embedded(setup, caplog):
    caplog.set_level("INFO")
    fake = FakeAI(); c, doc_id = setup(fake)
    c.put(f"/api/files/{doc_id}", files={"file": ("brightwater-core-glossary.md", GLOSSARY + b"\nunreviewed edit\n", "text/markdown")},
          headers={"X-User-Id": "alice"})
    assert _accept(c, doc_id).status_code == 200
    assert fake.calls == []
    assert f"event=curation.core_embed_skipped doc_id={doc_id} reviewed_version=1 current_version=2" in caplog.text
