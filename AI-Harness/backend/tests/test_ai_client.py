import pytest
import requests

from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse

OK = {"session_id": "3f9a1c2b7d0e", "reply": "Noted.", "turns": 1}


def test_chat_posts_contract_body_and_user_header(caplog):
    caplog.set_level("INFO")
    http = FakeHttp([FakeResponse(200, OK)])
    assert AIClient("http://ai.test/", http=http).chat("alice", "hello") == OK
    call = http.calls[0]
    assert call["method"] == "POST" and call["url"] == "http://ai.test/ai/chat"
    assert call["json"] == {"session_id": None, "message": "hello"}
    assert call["headers"] == {"X-User-Id": "alice"}
    assert "event=ai.chat.proxied user=alice session=3f9a1c2b7d0e turns=1" in caplog.text


def test_ai_error_status_and_detail_are_kept():
    http = FakeHttp([FakeResponse(404, {"detail": "session not found"})])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi", session_id="nope")
    assert (e.value.status_code, e.value.detail) == (404, "session not found")


def test_non_json_error_body():
    http = FakeHttp([FakeResponse(500, "Internal Server Error")])
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi")
    assert e.value.status_code == 500 and "Internal" in e.value.detail


def test_unreachable_ai_service_is_503(caplog):
    http = FakeHttp(error=requests.ConnectionError("refused"))
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=http).chat("alice", "hi")
    assert e.value.status_code == 503
    assert "event=ai.unreachable path=/ai/chat error=ConnectionError" in caplog.text
