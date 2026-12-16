import pytest

from tests.helpers import doc_bytes, hdr


@pytest.fixture
def alice(add_user):
    return add_user("alice", "editor")


def _upload(client, user, name, payload_name, mime="text/markdown"):
    return client.post("/api/files", headers=hdr(user), files={"file": (name, doc_bytes(payload_name), mime)})


def test_upload_view_replace_flow_saves_in_user_folder(client, env, alice, caplog):
    caplog.set_level("INFO")
    r = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md")
    assert r.status_code == 201
    doc = r.json()
    uploads = env.knowledge / "User-Workspace" / "alice" / "uploads"
    assert (uploads / "travel-policy.md").read_bytes() == doc_bytes("travel-policy-v1.md")

    assert [d["doc_id"] for d in client.get("/api/files", headers=hdr("alice")).json()] == [doc["doc_id"]]
    assert client.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).json()["version"] == 1
    c = client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice"))
    assert b"42 EUR" in c.content and c.headers["X-Doc-Version"] == "1"
    assert c.headers["X-Content-Type-Options"] == "nosniff"

    r = client.put(f"/api/files/{doc['doc_id']}", headers=hdr("alice"),
                   files={"file": ("travel-policy-v2.md", doc_bytes("travel-policy-v2.md"), "text/markdown")})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["status"] == "uploaded"
    assert b"57 EUR" in (uploads / "travel-policy.md").read_bytes()
    assert b"42 EUR" in (env.knowledge / "User-Workspace/alice/archive/v1/travel-policy.md").read_bytes()
    c = client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice"))
    assert b"TRV-2026-B" in c.content and c.headers["X-Doc-Version"] == "2"

    for event in ("file.uploaded", "file.listed", "file.viewed", "file.content_read", "file.replaced"):
        assert f"event={event} user=alice" in caplog.text


def test_svg_and_txt_uploads_keep_bytes(client, env, alice):
    assert _upload(client, "alice", "upload-replace-flow.svg", "upload-replace-flow.svg", "image/svg+xml").status_code == 201
    assert _upload(client, "alice", "meeting-notes.txt", "meeting-notes.txt", "text/plain").status_code == 201
    uploads = env.knowledge / "User-Workspace" / "alice" / "uploads"
    assert b"DGM-P1A-0042" in (uploads / "upload-replace-flow.svg").read_bytes()
    assert b"D-118" in (uploads / "meeting-notes.txt").read_bytes()
    assert len(client.get("/api/files", headers=hdr("alice")).json()) == 2


def test_isolation_and_errors(client, alice, add_user):
    add_user("bob", "editor"); add_user("vic", "viewer")
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    for method, path in [("get", f"/api/files/{doc['doc_id']}"), ("get", f"/api/files/{doc['doc_id']}/content"),
                         ("delete", f"/api/files/{doc['doc_id']}")]:
        assert getattr(client, method)(path, headers=hdr("bob")).status_code == 404
    assert _upload(client, "vic", "a.md", "travel-policy-v1.md").status_code == 403
    assert _upload(client, "alice", "travel-policy.md", "travel-policy-v2.md").status_code == 409
    assert client.post("/api/files", headers=hdr("alice"),
                       files={"file": ("big.txt", b"x" * (1024 * 1024 + 1), "text/plain")}).status_code == 413
    assert client.get("/api/files").status_code == 401


def test_ai_service_reads_content_acting_for_owner(client, alice):
    """E13: AI service sends X-User-Id of the owner it received in /ai/documents/embed."""
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    r = client.get(f"/api/files/{doc['doc_id']}/content", headers={"X-User-Id": doc["owner_id"]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")


def test_delete_returns_204(client, env, alice):
    doc = _upload(client, "alice", "travel-policy.md", "travel-policy-v1.md").json()
    assert client.delete(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).status_code == 204
    assert client.get(f"/api/files/{doc['doc_id']}", headers=hdr("alice")).status_code == 404


def test_versioned_replace_over_http(client, alice):
    doc = client.post("/api/files", headers=hdr("alice"),
                      files={"file": ("X_v12.34.55.pdf", b"%PDF-1.4 a", "application/pdf")}).json()
    put = lambda name: client.put(f"/api/files/{doc['doc_id']}", headers=hdr("alice"),
                                  files={"file": (name, b"%PDF-1.4 b", "application/pdf")})
    r = put("X_v12.34.56.pdf")
    assert r.status_code == 200
    assert (r.json()["filename"], r.json()["doc_version"]) == ("X_v12.34.56.pdf", "12.34.56")
    assert put("X_v12.34.55.pdf").status_code == 409
    listed = client.get("/api/files", headers=hdr("alice")).json()
    assert listed[0]["doc_version"] == "12.34.56"
