import logging
import socket
from datetime import datetime

import pytest
import requests

from ai_service.parsers import FetchError, ParseError, web_parser
from p2_helpers import ASSETS, FakeResponse, show


URL = "https://www.lumen-tides.example/schedule?night=1"


@pytest.fixture(autouse=True)
def mock_dns(monkeypatch):
    def addresses(host, port, **kwargs):
        ip = "127.0.0.1" if host == "localhost" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, port))]

    monkeypatch.setattr(web_parser.socket, "getaddrinfo", addresses)


def test_parse_website_offline(monkeypatch, caplog):
    page = (ASSETS / "website-lumen-tides.html").read_text(encoding="utf-8")
    calls = []

    def fetch(method, url, **options):
        calls.append((method, url, options))
        return FakeResponse(page)

    monkeypatch.setattr(web_parser.requests, "request", fetch)
    caplog.set_level(logging.INFO, logger="ai.parsers")
    doc, = web_parser.parse_website(URL)
    show([doc])
    assert "Telescope LT-6 opens its dome at 21:05" in doc.page_content
    assert "aurora index is 7.3" in doc.page_content
    assert "LT6-2290" in doc.page_content
    assert doc.metadata["source"] == doc.metadata["url"] == URL
    assert doc.metadata["domain"] == "www.lumen-tides.example"
    assert doc.metadata["title"] == "Lumen Tides Observatory - Night Schedule"
    assert doc.metadata["file_type"] == "web" and doc.metadata["page"] == 0
    assert datetime.fromisoformat(doc.metadata["fetch_date"]).utcoffset().total_seconds() == 0
    assert len(calls) == 1
    method, url, options = calls[0]
    assert (method, url, options["timeout"]) == ("GET", URL, web_parser.TIMEOUT_S)
    assert options["allow_redirects"] is False
    assert [record.message.split()[0] for record in caplog.records if record.name == "ai.parsers"] == [
        "event=web.fetched", "event=parse.done",
    ]
    assert "?night=1" not in caplog.text


def test_http_failure_reports_status(monkeypatch):
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **kw: FakeResponse("gone", 404))
    with pytest.raises(FetchError, match="404"):
        web_parser.parse_website(URL)


def test_timeout_is_fetch_error(monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(web_parser.requests, "request", timeout)
    with pytest.raises(FetchError, match="timed out"):
        web_parser.parse_website(URL)


def test_rejects_non_http_url():
    with pytest.raises(ParseError, match="HTTP"):
        web_parser.parse_website("ftp://files.example/document.html")


def test_public_relative_redirect(monkeypatch):
    redirect = FakeResponse("", 302)
    redirect.headers["Location"] = "/next"
    seen = []

    def fetch(method, url, **options):
        seen.append(url)
        return redirect if len(seen) == 1 else FakeResponse("<p>Next document</p>")

    monkeypatch.setattr(web_parser.requests, "request", fetch)
    doc, = web_parser.parse_website(URL)
    assert seen == [URL, "https://www.lumen-tides.example/next"]
    assert doc.page_content == "Next document" and doc.metadata["url"] == URL


def test_private_redirect_is_blocked_before_following(monkeypatch):
    redirect = FakeResponse("", 302)
    redirect.headers["Location"] = "http://localhost/"
    seen = []

    def fetch(method, url, **options):
        seen.append(url)
        return redirect

    monkeypatch.setattr(web_parser.requests, "request", fetch)
    with pytest.raises(FetchError, match="public address"):
        web_parser.parse_website(URL)
    assert seen == [URL]


@pytest.mark.parametrize(("media_type", "body", "error"), [
    ("application/pdf", "<p>x</p>", "not HTML"),
    ("text/html", "<p>larger than limit</p>", "size limit"),
])
def test_fetch_rejects_unsupported_or_oversized_response(monkeypatch, media_type, body, error):
    response = FakeResponse(body)
    response.headers["Content-Type"] = media_type
    monkeypatch.setattr(web_parser, "MAX_HTML_BYTES", 12)
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **kw: response)
    with pytest.raises(FetchError, match=error):
        web_parser.parse_website(URL)
