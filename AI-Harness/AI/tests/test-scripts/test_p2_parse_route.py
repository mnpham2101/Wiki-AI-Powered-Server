import pytest
from fastapi.testclient import TestClient

from ai_service.api import routes_parse
from ai_service.api.app import create_app
from ai_service.parsers import web_parser
from p2_helpers import ASSETS, FakeResponse


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def test_parse_pdf_by_absolute_path(client):
    response = client.post("/ai/parse", json={"path": str(ASSETS / "quarterly-safety-report.pdf")})
    assert response.status_code == 200
    docs = response.json()["documents"]
    assert [doc["metadata"]["page"] for doc in docs] == [0, 1, 2]
    assert "B-5519" in docs[1]["page_content"]


def test_parse_new_file_by_repo_relative_path(client, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", tmp_path)
    (tmp_path / "new.md").write_text("# New document\n\nThis document was just created.", encoding="utf-8")
    response = client.post("/ai/parse", json={"path": "new.md"})
    assert response.status_code == 200
    assert response.json()["documents"][0]["metadata"]["title"] == "New document"


def test_parse_url_with_mocked_fetch(client, monkeypatch):
    page = (ASSETS / "website-lumen-tides.html").read_text(encoding="utf-8")
    monkeypatch.setattr(web_parser, "_check_public_host", lambda *args: None)
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **kw: FakeResponse(page))
    response = client.post("/ai/parse", json={"url": "https://lumen-tides.example/"})
    assert response.status_code == 200
    assert response.json()["documents"][0]["metadata"]["domain"] == "lumen-tides.example"


@pytest.mark.parametrize(("body", "status"), [
    ({}, 400),
    ({"path": "a.md", "url": "https://example.org/"}, 400),
    ({"path": ""}, 400),
    ({"url": "ftp://example.org/a"}, 400),
    ({"url": "https://"}, 400),
    ({"path": "../secret.md"}, 403),
    ({"path": "report.docx"}, 415),
    ({"path": "missing.md"}, 422),
])
def test_parse_route_error_status(client, tmp_path, monkeypatch, body, status):
    root = tmp_path / "inside"
    root.mkdir()
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", root)
    assert client.post("/ai/parse", json=body).status_code == status


def test_invalid_utf8_markdown_is_unreadable(client, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_parse, "ALLOWED_ROOT", tmp_path)
    (tmp_path / "broken.md").write_bytes(b"\xff")
    assert client.post("/ai/parse", json={"path": "broken.md"}).status_code == 422


def test_fetch_failure_is_502(client, monkeypatch):
    monkeypatch.setattr(web_parser, "_check_public_host", lambda *args: None)
    monkeypatch.setattr(web_parser.requests, "request", lambda *a, **kw: FakeResponse("down", 503))
    response = client.post("/ai/parse", json={"url": "https://down.example/"})
    assert response.status_code == 502
    assert "503" in response.json()["detail"]
