import json

import pytest

from tests.helpers import doc_bytes, hdr

CV = {"core_version": "7"}


@pytest.fixture
def doc(client, add_user):
    add_user("alice", "editor"); add_user("carol", "knowledge_curator"); add_user("bob", "editor")
    r = client.post("/api/files", headers=hdr("alice"),
                    files={"file": ("lab-safety-handbook.md", doc_bytes("lab-safety-handbook.md"), "text/markdown")})
    return r.json()


def test_curation_accept_over_http_leaves_two_files(client, env, doc, caplog):
    caplog.set_level("INFO")
    r = client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"), json=CV)
    assert r.status_code == 201 and r.json()["status"] == "pending"

    pending = client.get("/api/curation", headers=hdr("carol")).json()
    assert [(p["doc_id"], p["filename"], p["owner_id"]) for p in pending] == [(doc["doc_id"], "lab-safety-handbook.md", "alice")]
    assert (pending[0]["core_version"], pending[0]["core_filename"]) == ("7", "lab-safety-handbook_v7.md")

    r = client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("carol"), json={"reason": "Matches lab standard R7"})
    assert r.status_code == 200
    assert r.json()["core_path"] == "Knowledge/Core-KB/lab-safety-handbook_v7.md"

    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    files_in_folder = sorted(p.name for p in folder.iterdir())
    print("curation folder:", folder, files_in_folder)
    assert files_in_folder == ["lab-safety-handbook.md", "review.json"]
    assert json.loads((folder / "review.json").read_text(encoding="utf-8"))["decision"] == "accepted"
    assert b"SAF-R7-0912" in (env.knowledge / "Core-KB" / "lab-safety-handbook_v7.md").read_bytes()
    assert client.get("/api/curation", headers=hdr("carol")).json() == []
    for event in ("curation.requested", "curation.listed", "curation.accepted"):
        assert f"event={event}" in caplog.text


def test_reject_over_http(client, env, doc):
    client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"), json=CV)
    r = client.post(f"/api/curation/{doc['doc_id']}/reject", headers=hdr("carol"), json={"reason": "Duplicate of R6"})
    assert r.json()["status"] == "rejected"
    assert not (env.knowledge / "Core-KB").exists()


def test_curation_permissions(client, doc):
    url = f"/api/files/{doc['doc_id']}/curation"
    assert client.post(url, headers=hdr("bob"), json=CV).status_code == 404     # not owner
    client.post(url, headers=hdr("alice"), json=CV)
    assert client.post(url, headers=hdr("alice"), json=CV).status_code == 409   # pending
    assert client.get("/api/curation", headers=hdr("alice")).status_code == 403
    assert client.get("/api/curation", headers=hdr("admin")).status_code == 403
    assert client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("bob"), json={}).status_code == 403
    assert client.post("/api/curation/nope/accept", headers=hdr("carol"), json={}).status_code == 404
    client.post(f"/api/curation/{doc['doc_id']}/accept", headers=hdr("carol"), json={})
    assert client.post(f"/api/curation/{doc['doc_id']}/reject", headers=hdr("carol"), json={}).status_code == 409


def test_request_review_requires_valid_core_version(client, doc):
    url = f"/api/files/{doc['doc_id']}/curation"
    assert client.post(url, headers=hdr("alice")).status_code == 400
    assert client.post(url, headers=hdr("alice"), json={}).status_code == 400
    assert client.post(url, headers=hdr("alice"), json={"core_version": "v1"}).status_code == 422
    assert client.post(url, headers=hdr("alice"), json={"core_version": "1.2.3"}).status_code == 201


def test_request_review_defaults_to_filename_version(client, add_user):
    add_user("alice", "editor")
    for n, kw in enumerate([{}, {"json": {}}]):
        d = client.post("/api/files", headers=hdr("alice"),
                        files={"file": (f"spec{n}_v12.34.55.pdf", b"%PDF-1.4 x", "application/pdf")}).json()["doc_id"]
        r = client.post(f"/api/files/{d}/curation", headers=hdr("alice"), **kw)
        assert r.status_code == 201
        assert (r.json()["core_version"], r.json()["core_filename"]) == ("12.34.55", f"spec{n}_v12.34.55.pdf")


def test_curator_views_full_document(client, doc, caplog):
    caplog.set_level("INFO")
    client.post(f"/api/files/{doc['doc_id']}/curation", headers=hdr("alice"), json=CV)
    url = f"/api/curation/{doc['doc_id']}/content"
    r = client.get(url, headers=hdr("carol"))
    assert r.status_code == 200
    assert r.content == doc_bytes("lab-safety-handbook.md")
    assert r.headers["X-Core-Version"] == "7"
    assert r.headers["X-Doc-Version"] == "1"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get(url, headers=hdr("alice")).status_code == 403
    assert client.get(url, headers=hdr("admin")).status_code == 403
    assert client.get("/api/curation/nope/content", headers=hdr("carol")).status_code == 404
    assert "event=curation.content_read reviewer=carol" in caplog.text


def test_core_kb_version_update_over_http(client, env, add_user):
    add_user("alice", "editor"); add_user("carol", "knowledge_curator")
    v11, v12 = b"%PDF-1.4 mac v11.11", b"%PDF-1.4 mac v11.12"
    d = client.post("/api/files", headers=hdr("alice"),
                    files={"file": ("3gpp_mac_layer_v11.11.pdf", v11, "application/pdf")}).json()["doc_id"]
    assert client.post(f"/api/files/{d}/curation", headers=hdr("alice"), json={"core_version": "11.11"}).status_code == 201
    assert client.post(f"/api/curation/{d}/accept", headers=hdr("carol"), json={}).status_code == 200

    r = client.put(f"/api/files/{d}", headers=hdr("alice"),
                   files={"file": ("3gpp_mac_layer_v11.12.pdf", v12, "application/pdf")})
    assert r.status_code == 200
    assert client.post(f"/api/files/{d}/curation", headers=hdr("alice"), json={"core_version": "11.12"}).status_code == 201

    pending = client.get("/api/curation", headers=hdr("carol")).json()
    assert (pending[0]["core_version"], pending[0]["core_filename"]) == ("11.12", "3gpp_mac_layer_v11.12.pdf")
    r = client.post(f"/api/curation/{d}/accept", headers=hdr("carol"), json={})
    assert r.json()["core_path"] == "Knowledge/Core-KB/3gpp_mac_layer_v11.12.pdf"

    core = env.knowledge / "Core-KB"
    assert (core / "3gpp_mac_layer_v11.11.pdf").read_bytes() == v11
    assert (core / "3gpp_mac_layer_v11.12.pdf").read_bytes() == v12
    docs = json.loads((core / "registry.json").read_text(encoding="utf-8"))["documents"]
    assert len(docs) == 2
    assert {e["core_version"]: e["current"] for e in docs} == {"11.11": False, "11.12": True}
