from app.ai_client import AIClient
from tests.fake_ai_http import FakeHttp, FakeResponse


def test_core_embed_payload_and_acting_user(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, {"collection": "core_kb", "doc_id": "G1", "version": 1, "chunk_count": 3})])
    out = AIClient("http://ai.test", http=http).embed_document(
        "", "G1", 1, "brightwater-core-glossary.md", owner_type="core", source_user_id="alice")
    call = http.calls[0]
    assert call["json"] == {"owner_type": "core", "owner_id": "", "doc_id": "G1", "version": 1,
                            "filename": "brightwater-core-glossary.md", "source_user_id": "alice"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert out["collection"] == "core_kb"
    assert "event=embedding.requested user=alice doc_id=G1 version=1 owner_type=core" in caplog.text


def test_user_embed_payload_unchanged():
    http = FakeHttp([FakeResponse(200, {"collection": "user_alice", "doc_id": "D1", "version": 2, "chunk_count": 4})])
    AIClient("http://ai.test", http=http).embed_document("alice", "D1", 2, "p.md")
    assert http.calls[0]["json"] == {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 2, "filename": "p.md"}
