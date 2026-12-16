import pytest

from app.errors import BadRequest, Conflict, Forbidden, NotFound, TooLarge
from app.files import service
from tests.helpers import doc_bytes


@pytest.fixture
def alice(add_user):
    return add_user("alice", "editor")


def test_upload_saves_bytes_in_user_uploads_folder(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    saved = env.knowledge / "User-Workspace" / "alice" / "uploads" / "travel-policy.md"
    assert saved.read_bytes() == doc_bytes("travel-policy-v1.md")
    assert doc["path"] == "Knowledge/User-Workspace/alice/uploads/travel-policy.md"
    assert (doc["version"], doc["status"], len(doc["doc_id"])) == (1, "uploaded", 12)
    assert f"event=file.uploaded user=alice doc_id={doc['doc_id']} filename=travel-policy.md version=1" in caplog.text


def test_replace_archives_previous_version(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "travel-policy-v2.md", doc_bytes("travel-policy-v2.md"))
    ws = env.knowledge / "User-Workspace" / "alice"
    assert out["version"] == 2 and out["filename"] == "travel-policy.md"
    assert b"57 EUR" in (ws / "uploads" / "travel-policy.md").read_bytes()
    assert b"42 EUR" in (ws / "archive" / "v1" / "travel-policy.md").read_bytes()
    _, data = service.read_content(db, env.knowledge, alice, doc["doc_id"])
    assert b"Version 2.0" in data and b"Finance Partner" in data
    assert "version=2 doc_version=None archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md" in caplog.text


def test_second_replace_creates_v2_archive(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v2.md"))
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v1.md"))
    assert out["version"] == 3
    assert b"57 EUR" in (env.knowledge / "User-Workspace/alice/archive/v2/travel-policy.md").read_bytes()


def test_other_users_documents_are_not_found(db, env, alice, add_user):
    bob = add_user("bob", "editor")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    with pytest.raises(NotFound):
        service.get_file(db, bob, doc["doc_id"])
    with pytest.raises(NotFound):
        service.read_content(db, env.knowledge, bob, doc["doc_id"])
    assert service.list_files(db, bob) == []


def test_upload_rules(db, env, alice, add_user):
    service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    with pytest.raises(Conflict):
        service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v2.md"))
    with pytest.raises(Forbidden):
        service.upload(db, env.knowledge, add_user("vic", "viewer"), "a.md", b"x")
    with pytest.raises(BadRequest):
        service.upload(db, env.knowledge, alice, "tool.exe", b"x")
    with pytest.raises(TooLarge):
        service.upload(db, env.knowledge, alice, "big.txt", b"x" * 11, max_bytes=10)


def test_replace_must_keep_extension(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "meeting-notes.txt", doc_bytes("meeting-notes.txt"))
    with pytest.raises(BadRequest):
        service.replace(db, env.knowledge, alice, doc["doc_id"], "travel-policy-v2.md", doc_bytes("travel-policy-v2.md"))


def test_delete_removes_current_and_archived_files(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "travel-policy.md", doc_bytes("travel-policy-v1.md"))
    service.replace(db, env.knowledge, alice, doc["doc_id"], "p.md", doc_bytes("travel-policy-v2.md"))
    service.delete(db, env.knowledge, alice, doc["doc_id"])
    ws = env.knowledge / "User-Workspace" / "alice"
    assert not (ws / "uploads" / "travel-policy.md").exists()
    assert not (ws / "archive" / "v1" / "travel-policy.md").exists()
    assert service.list_files(db, alice) == []
    assert f"event=file.deleted user=alice doc_id={doc['doc_id']}" in caplog.text


def _ws(env):
    return env.knowledge / "User-Workspace" / "alice"


def test_versioned_replace_renames_and_archives(db, env, alice, caplog):
    caplog.set_level("INFO")
    doc = service.upload(db, env.knowledge, alice, "X_v12.34.55.pdf", b"%PDF-1.4 v12.34.55")
    assert doc["doc_version"] == "12.34.55"
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "X_v12.34.56.pdf", b"%PDF-1.4 v12.34.56")
    ws = _ws(env)
    assert (ws / "uploads" / "X_v12.34.56.pdf").read_bytes() == b"%PDF-1.4 v12.34.56"
    assert not (ws / "uploads" / "X_v12.34.55.pdf").exists()
    assert (ws / "archive" / "v12.34.55" / "X_v12.34.55.pdf").read_bytes() == b"%PDF-1.4 v12.34.55"
    assert out["doc_id"] == doc["doc_id"] and out["filename"] == "X_v12.34.56.pdf"
    assert out["doc_version"] == "12.34.56" and out["version"] == 2
    assert out["path"].endswith("uploads/X_v12.34.56.pdf")
    _, data = service.read_content(db, env.knowledge, alice, doc["doc_id"])
    assert data == b"%PDF-1.4 v12.34.56"
    assert ("doc_version=12.34.56 archived=Knowledge/User-Workspace/alice/archive/v12.34.55/"
            "X_v12.34.55.pdf") in caplog.text


def test_versioned_replace_must_be_newer(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "X_v12.34.55.pdf", b"a")
    for name in ("X_v12.34.55.pdf", "X_v12.34.54.pdf"):
        with pytest.raises(Conflict):
            service.replace(db, env.knowledge, alice, doc["doc_id"], name, b"b")
    assert (_ws(env) / "uploads" / "X_v12.34.55.pdf").read_bytes() == b"a"


def test_version_compare_is_numeric(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "X_v1.9.pdf", b"a")
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "X_v1.10.pdf", b"b")
    assert out["doc_version"] == "1.10"


def test_versioned_replace_rejects_wrong_base_or_unversioned(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "X_v12.pdf", b"a")
    for name in ("Y_v13.pdf", "X.pdf"):
        with pytest.raises(BadRequest):
            service.replace(db, env.knowledge, alice, doc["doc_id"], name, b"b")


def test_unversioned_doc_becomes_versioned(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "notes.md", b"old")
    out = service.replace(db, env.knowledge, alice, doc["doc_id"], "notes_v2.md", b"new")
    assert (out["filename"], out["doc_version"], out["version"]) == ("notes_v2.md", "2", 2)
    assert (_ws(env) / "archive" / "v1" / "notes.md").read_bytes() == b"old"
    assert (_ws(env) / "uploads" / "notes_v2.md").read_bytes() == b"new"
    assert not (_ws(env) / "uploads" / "notes.md").exists()


def test_upload_rejects_same_base_name(db, env, alice):
    service.upload(db, env.knowledge, alice, "X_v1.pdf", b"a")
    with pytest.raises(Conflict):
        service.upload(db, env.knowledge, alice, "X_v2.pdf", b"b")
    service.upload(db, env.knowledge, alice, "notes.md", b"a")
    with pytest.raises(Conflict):
        service.upload(db, env.knowledge, alice, "notes_v2.md", b"b")


def test_delete_after_versioned_replaces_removes_all_archives(db, env, alice):
    doc = service.upload(db, env.knowledge, alice, "X_v1.pdf", b"1")
    service.replace(db, env.knowledge, alice, doc["doc_id"], "X_v2.pdf", b"2")
    service.replace(db, env.knowledge, alice, doc["doc_id"], "X_v3.pdf", b"3")
    ws = _ws(env)
    assert (ws / "archive" / "v1" / "X_v1.pdf").exists() and (ws / "archive" / "v2" / "X_v2.pdf").exists()
    service.delete(db, env.knowledge, alice, doc["doc_id"])
    assert list((ws / "uploads").iterdir()) == []
    assert [p for p in (ws / "archive").rglob("*") if p.is_file()] == []
