import pytest

from app.ai_client import AIServiceError, get_ai_client
from tests.helpers import hdr

V1 = b"# Policy\n\n## Watering\n\nWater at 06:30.\n"
V2 = b"# Policy\n\n## Watering\n\nWater at 05:15.\n"
EXPECTED = ["file.uploaded", "file.embedding_approved", "file.embedded",
            "file.replaced", "file.embedding_approved", "file.embedded"]


class FakeAIClient:
    def __init__(self):
        self.calls, self.fail = [], False

    def embed_document(self, owner_id, doc_id, version, filename):
        self.calls.append((owner_id, doc_id, version, filename))
        if self.fail:
            raise AIServiceError(503, "AI service unreachable")
        return {"collection": f"user_{owner_id}", "doc_id": doc_id, "version": version, "chunk_count": 2}


@pytest.fixture
def setup(app, client, add_user):
    fake = FakeAIClient()
    app.dependency_overrides[get_ai_client] = lambda: fake
    add_user("alice")
    add_user("bob")
    return client, fake


def test_uc1_and_uc2(setup, caplog):
    c, fake = setup
    caplog.set_level("INFO")
    doc = c.post("/api/files", files={"file": ("greenhouse-policy.md", V1)}, headers=hdr("alice")).json()
    r1 = c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=hdr("alice"))
    print("UC-1:", r1.json())
    assert r1.json() == {"doc_id": doc["doc_id"], "version": 1, "status": "embedded", "chunk_count": 2}
    assert c.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).json()["status"] == "embedded"

    replaced = c.put(f"/api/files/{doc['doc_id']}", files={"file": ("greenhouse-policy.md", V2)},
                     headers=hdr("alice")).json()
    assert (replaced["version"], replaced["status"]) == (2, "uploaded")
    r2 = c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=hdr("alice"))
    print("UC-2:", r2.json(), "| AI calls:", fake.calls)
    assert r2.json()["version"] == 2
    assert [call[2] for call in fake.calls] == [1, 2]
    events = [line.split("event=")[1].split()[0] for line in caplog.text.splitlines()
              if "backend.files" in line and "event=" in line]
    events = [e for e in events if e in set(EXPECTED)]
    print("backend events:", events)
    assert events == EXPECTED


def test_other_user_gets_404_and_ai_not_called(setup):
    c, fake = setup
    doc = c.post("/api/files", files={"file": ("a.md", V1)}, headers=hdr("alice")).json()
    assert c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=hdr("bob")).status_code == 404
    assert fake.calls == []


def test_ai_failure_sets_failed(setup):
    c, fake = setup
    fake.fail = True
    doc = c.post("/api/files", files={"file": ("a.md", V1)}, headers=hdr("alice")).json()
    assert c.post(f"/api/files/{doc['doc_id']}/approve-embedding", headers=hdr("alice")).status_code == 502
    assert c.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).json()["status"] == "failed"
