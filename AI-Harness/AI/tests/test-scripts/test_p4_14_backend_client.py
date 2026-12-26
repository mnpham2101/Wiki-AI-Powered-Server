import pytest
import requests
from ai_service.backend_client import BackendClient, BackendError


class FakeResponse:
    def __init__(self, status_code, content=b""):
        self.status_code, self.content = status_code, content


class FakeHttp:
    """Replaces the requests module: records calls, returns one response or raises `error`."""

    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if self.error is not None:
            raise self.error
        return self.response


def test_fetch_sends_owner_header(caplog):
    caplog.set_level("INFO")
    http = FakeHttp(FakeResponse(200, b"# Lumen Greenhouse"))
    data = BackendClient("http://be:8001/", http=http).get_file_content("abc123", "alice")
    print("request:", http.calls[0], "| bytes:", len(data))
    assert http.calls == [{"method": "GET", "url": "http://be:8001/api/files/abc123/content",
                           "headers": {"X-User-Id": "alice"}, "timeout": 30}]
    assert "event=backend.file_fetched doc_id=abc123 user=alice bytes=18" in caplog.text


def test_non_200_raises():
    with pytest.raises(BackendError):
        BackendClient("http://be:8001", http=FakeHttp(FakeResponse(404))).get_file_content("nope", "alice")


def test_unreachable_backend_raises():
    with pytest.raises(BackendError):
        BackendClient("http://be:8001", http=FakeHttp(error=requests.ConnectionError())).get_file_content("x", "alice")
