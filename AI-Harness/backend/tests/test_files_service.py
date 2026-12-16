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
    assert "version=2 archived=Knowledge/User-Workspace/alice/archive/v1/travel-policy.md" in caplog.text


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
