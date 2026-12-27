import pytest
import requests
from app.ai_client import AIClient, AIServiceError
from tests.fake_ai_http import FakeHttp, FakeResponse

ANSWER = {"answer": "a", "sources": []}

def test_posts_contract_payload_as_caller():
    http = FakeHttp([FakeResponse(200, ANSWER)])
    out = AIClient("http://ai.test", http=http).rag_query("alice", "Q?", "sparse", 3)
    call = http.calls[0]
    assert out == ANSWER
    assert call["method"] == "POST" and call["url"] == "http://ai.test/ai/rag/query"
    assert call["json"] == {"user_id": "alice", "question": "Q?", "strategy": "sparse", "k": 3}
    assert call["headers"] == {"X-User-Id": "alice"}

def test_non_200_keeps_status():
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=FakeHttp([FakeResponse(502, {"detail": "LLM call failed"})])).rag_query("alice", "Q?")
    assert e.value.status_code == 502 and e.value.detail == "LLM call failed"

def test_network_error_is_503():
    class Down:
        def request(self, *a, **kw):
            raise requests.ConnectionError()
    with pytest.raises(AIServiceError) as e:
        AIClient("http://ai.test", http=Down()).rag_query("alice", "Q?")
    assert e.value.status_code == 503
