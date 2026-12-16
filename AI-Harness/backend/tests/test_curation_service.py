import json

import pytest

from app.curation import service
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.files import service as files
from tests.helpers import doc_bytes


@pytest.fixture
def setup(db, env, add_user):
    alice = add_user("alice", "editor")
    carol = add_user("carol", "knowledge_curator")
    doc = files.upload(db, env.knowledge, alice, "lab-safety-handbook.md", doc_bytes("lab-safety-handbook.md"))
    return alice, carol, doc


def test_request_creates_snapshot_and_pending_review(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, _, doc = setup
    rec = service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    assert rec["status"] == "pending"
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]
    review = json.loads((folder / "review.json").read_text(encoding="utf-8"))
    assert review["decision"] == "pending"
    assert (review["core_version"], review["core_filename"]) == ("7", "lab-safety-handbook_v7.md")
    assert f"event=curation.requested user=alice doc_id={doc['doc_id']}" in caplog.text


def test_accept_leaves_exactly_two_files_and_copies_to_core_kb(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    out = service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True, reason="Matches lab standard R7")

    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / doc["doc_id"]
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]
    review = json.loads((folder / "review.json").read_text(encoding="utf-8"))
    assert (review["decision"], review["reviewer_id"], review["reason"]) == ("accepted", "carol", "Matches lab standard R7")
    assert review["requested_at"] and review["reviewed_at"]

    core_file = env.knowledge / "Core-KB" / "lab-safety-handbook_v7.md"
    assert core_file.read_bytes() == doc_bytes("lab-safety-handbook.md")
    assert b"4417" in core_file.read_bytes()
    registry = json.loads((env.knowledge / "Core-KB" / "registry.json").read_text(encoding="utf-8"))
    assert registry["documents"][0]["source_doc_id"] == doc["doc_id"]
    assert out["core_path"] == "Knowledge/Core-KB/lab-safety-handbook_v7.md"
    assert f"event=curation.accepted reviewer=carol doc_id={doc['doc_id']} owner=alice" in caplog.text


def test_snapshot_is_frozen_when_owner_replaces_during_review(db, env, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    files.replace(db, env.knowledge, alice, doc["doc_id"], "x.md", b"# Revision R8 draft\n")
    service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True)
    assert b"Revision R7" in (env.knowledge / "Core-KB" / "lab-safety-handbook_v7.md").read_bytes()


def test_reject_keeps_core_kb_empty(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    out = service.decide(db, env.knowledge, carol, doc["doc_id"], accept=False, reason="Duplicate of R6")
    assert out["status"] == "rejected" and out["core_path"] is None
    assert not (env.knowledge / "Core-KB" / "lab-safety-handbook_v7.md").exists()
    assert "reason='Duplicate of R6'" in caplog.text


def test_separation_of_duties_and_role_checks(db, env, add_user, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    with pytest.raises(Forbidden):
        service.decide(db, env.knowledge, alice, doc["doc_id"], accept=True)
    with pytest.raises(Forbidden):
        service.list_pending(db, add_user("root", "system_admin"))
    own = files.upload(db, env.knowledge, carol, "own.md", b"# curator doc\n")
    service.request_review(db, env.knowledge, carol, own["doc_id"], "1")
    with pytest.raises(Forbidden):
        service.decide(db, env.knowledge, carol, own["doc_id"], accept=True)
    with pytest.raises(Conflict):
        service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")


def test_pending_list_is_metadata_only(db, env, setup):
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    [item] = service.list_pending(db, carol)
    assert set(item) == {"doc_id", "owner_id", "filename", "version", "core_version", "core_filename",
                         "status", "reviewer_id", "reason", "core_path", "created_at", "reviewed_at"}


def test_core_filename_naming(db, env, setup):
    assert service.core_filename("3gpp_mac_layer.pdf", "11.12") == "3gpp_mac_layer_v11.12.pdf"
    assert service.core_filename("3gpp_mac_layer_v11.11.pdf", "11.12") == "3gpp_mac_layer_v11.12.pdf"
    assert service.core_filename("lab-safety-handbook.md", "7") == "lab-safety-handbook_v7.md"
    for bad in ("v11", "11.", "", "1.2a", "1" * 21):
        with pytest.raises(BadRequest):
            service.validate_core_version(bad)
    alice, _, doc = setup
    with pytest.raises(BadRequest):
        service.request_review(db, env.knowledge, alice, doc["doc_id"], "abc")


def test_new_core_version_keeps_old_file_and_marks_current(db, env, add_user):
    alice = add_user("alice", "editor")
    carol = add_user("carol", "knowledge_curator")
    v1, v2 = b"%PDF-1.4 mac v11.11", b"%PDF-1.4 mac v11.12"
    doc = files.upload(db, env.knowledge, alice, "3gpp_mac_layer_v11.11.pdf", v1)
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "11.11")
    service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True)
    files.replace(db, env.knowledge, alice, doc["doc_id"], "3gpp_mac_layer_v11.12.pdf", v2)
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "11.12")
    [item] = service.list_pending(db, carol)
    assert item["core_version"] == "11.12" and item["core_filename"] == "3gpp_mac_layer_v11.12.pdf"
    service.decide(db, env.knowledge, carol, doc["doc_id"], accept=True)

    core = env.knowledge / "Core-KB"
    assert (core / "3gpp_mac_layer_v11.11.pdf").read_bytes() == v1
    assert (core / "3gpp_mac_layer_v11.12.pdf").read_bytes() == v2
    docs = json.loads((core / "registry.json").read_text(encoding="utf-8"))["documents"]
    assert len(docs) == 2
    assert {d["core_version"]: d["current"] for d in docs} == {"11.11": False, "11.12": True}
    assert {d["base_name"] for d in docs} == {"3gpp_mac_layer"}


def test_curator_reads_frozen_snapshot(db, env, setup, caplog):
    caplog.set_level("INFO")
    alice, carol, doc = setup
    service.request_review(db, env.knowledge, alice, doc["doc_id"], "7")
    files.replace(db, env.knowledge, alice, doc["doc_id"], "x.md", b"# Revision R8 draft\n")
    rec, data = service.read_snapshot(db, env.knowledge, carol, doc["doc_id"])
    assert data == doc_bytes("lab-safety-handbook.md")
    assert rec["core_version"] == "7"
    with pytest.raises(Forbidden):
        service.read_snapshot(db, env.knowledge, alice, doc["doc_id"])
    with pytest.raises(NotFound):
        service.read_snapshot(db, env.knowledge, carol, "nope")
    assert "event=curation.content_read reviewer=carol" in caplog.text


def _versioned(db, env, alice, data=b"%PDF-1.4 v55"):
    return files.upload(db, env.knowledge, alice, "X_v12.34.55.pdf", data)


def test_request_defaults_core_version_from_filename(db, env, setup):
    alice, _, _ = setup
    doc = _versioned(db, env, alice)
    rec = service.request_review(db, env.knowledge, alice, doc["doc_id"])
    assert (rec["core_version"], rec["core_filename"]) == ("12.34.55", "X_v12.34.55.pdf")


def test_request_rejects_mismatch_and_missing_version(db, env, setup):
    alice, _, plain = setup
    doc = _versioned(db, env, alice)
    with pytest.raises(BadRequest, match="does not match"):
        service.request_review(db, env.knowledge, alice, doc["doc_id"], "12.34.56")
    with pytest.raises(BadRequest, match="core_version is required"):
        service.request_review(db, env.knowledge, alice, plain["doc_id"])


def test_replace_during_pending_review_keeps_frozen_name(db, env, setup):
    alice, carol, _ = setup
    doc = _versioned(db, env, alice, b"%PDF-1.4 old")
    d = doc["doc_id"]
    service.request_review(db, env.knowledge, alice, d)
    files.replace(db, env.knowledge, alice, d, "X_v12.34.56.pdf", b"%PDF-1.4 new")
    rec, data = service.read_snapshot(db, env.knowledge, carol, d)
    assert data == b"%PDF-1.4 old" and rec["filename"] == "X_v12.34.55.pdf"
    assert [r["filename"] for r in service.list_pending(db, carol)] == ["X_v12.34.55.pdf"]
    service.decide(db, env.knowledge, carol, d, accept=True)
    assert (env.knowledge / "Core-KB" / "X_v12.34.55.pdf").read_bytes() == b"%PDF-1.4 old"
    folder = env.knowledge / "User-Workspace" / "alice" / "curation" / d
    assert sorted(p.name for p in folder.iterdir()) == ["X_v12.34.55.pdf", "review.json"]

    rec = service.request_review(db, env.knowledge, alice, d)
    assert rec["core_version"] == "12.34.56"
    service.decide(db, env.knowledge, carol, d, accept=True)
    assert (env.knowledge / "Core-KB" / "X_v12.34.56.pdf").read_bytes() == b"%PDF-1.4 new"
    registry = json.loads((env.knowledge / "Core-KB" / "registry.json").read_text(encoding="utf-8"))
    assert {e["core_version"]: e["current"] for e in registry["documents"]} == {"12.34.55": False, "12.34.56": True}
