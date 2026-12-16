import json
import re
import sqlite3

from tests.helpers import doc_bytes, hdr


def _file(name, payload):
    return {"file": (name, doc_bytes(payload), "text/markdown")}


def test_phase_1a_flow(client, env, caplog):
    caplog.set_level("INFO")
    K = env.knowledge
    for uid, role in [("alice", "editor"), ("carol", "knowledge_curator")]:
        assert client.post("/api/users", headers=hdr("admin"),
                           json={"user_id": uid, "display_name": uid.title(), "role": role}).status_code == 201
        assert (K / "User-Workspace" / uid / "profile.json").exists()

    doc = client.post("/api/files", headers=hdr("alice"), files=_file("travel-policy.md", "travel-policy-v1.md")).json()
    assert b"42 EUR" in client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice")).content
    v2 = client.put(f"/api/files/{doc['doc_id']}", headers=hdr("alice"), files=_file("travel-policy-v2.md", "travel-policy-v2.md")).json()
    assert v2["version"] == 2
    assert b"57 EUR" in client.get(f"/api/files/{doc['doc_id']}/content", headers=hdr("alice")).content
    assert b"42 EUR" in (K / "User-Workspace/alice/archive/v1/travel-policy.md").read_bytes()

    hb = client.post("/api/files", headers=hdr("alice"), files=_file("lab-safety-handbook.md", "lab-safety-handbook.md")).json()
    r = client.post(f"/api/files/{hb['doc_id']}/curation", headers=hdr("alice"), json={"core_version": "7"})
    assert r.status_code == 201
    r = client.get(f"/api/curation/{hb['doc_id']}/content", headers=hdr("carol"))
    assert r.status_code == 200 and b"SAF-R7-0912" in r.content
    r = client.post(f"/api/curation/{hb['doc_id']}/accept", headers=hdr("carol"), json={"reason": "R7 is current"})
    assert r.status_code == 200
    folder = K / "User-Workspace" / "alice" / "curation" / hb["doc_id"]
    assert sorted(p.name for p in folder.iterdir()) == ["lab-safety-handbook.md", "review.json"]
    entry = json.loads((K / "Core-KB" / "registry.json").read_text(encoding="utf-8"))["documents"][0]
    assert entry["accepted_by"] == "carol"
    assert entry["core_version"] == "7"
    assert entry["current"] is True
    assert (K / "Core-KB" / "lab-safety-handbook_v7.md").exists()

    assert client.delete("/api/users/alice", headers=hdr("admin")).status_code == 204
    with sqlite3.connect(env.db_path) as fresh:
        assert fresh.execute("SELECT COUNT(*) FROM documents WHERE owner_id='alice'").fetchone() == (0,)
    assert not (K / "User-Workspace" / "alice").exists()
    assert (K / "Core-KB" / "lab-safety-handbook_v7.md").exists()

    events = re.findall(r"event=([a-z_.]+)", caplog.text)
    expected = ["user.created", "user.created", "file.uploaded", "file.content_read", "file.replaced",
                "file.content_read", "file.uploaded", "curation.requested", "curation.content_read",
                "curation.accepted", "user.deleted"]
    assert [e for e in events if e in set(expected)] == expected
