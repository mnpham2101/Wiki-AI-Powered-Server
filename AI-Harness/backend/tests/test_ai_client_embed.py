import pytest

from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse

OK = {"collection": "user_alice", "doc_id": "D1", "version": 2, "chunk_count": 4}


def test_embed_posts_contract_payload(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, OK)])
    out = AIClient("http://ai:8002", http=http).embed_document("alice", "D1", 2, "greenhouse-policy.md")
    call = http.calls[0]
    print("sent:", call, "| got:", out)
    assert call["method"] == "POST" and call["url"] == "http://ai:8002/ai/documents/embed"
    assert call["json"] == {"owner_type": "user", "owner_id": "alice", "doc_id": "D1", "version": 2,
                            "filename": "greenhouse-policy.md"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert out == OK
    assert "event=embedding.requested user=alice doc_id=D1 version=2" in caplog.text


def test_embed_error_keeps_status(caplog):
    http = FakeHttp([FakeResponse(502, {"detail": "GET /api/files/D1/content -> 404"})])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai:8002", http=http).embed_document("alice", "D1", 1, "a.md")
    assert e.value.status_code == 502
    assert "event=embedding.failed user=alice doc_id=D1 status=502" in caplog.text
