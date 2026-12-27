import logging
import pytest
from harness import QUESTIONS, UPLOAD_NAME, V1_PATH, V2_PATH, assert_in_order, events, step

@pytest.mark.parametrize("strategy", ["dense", "sparse"])
def test_uc2_answer_switches_to_v2(harness, caplog, strategy):
    caplog.set_level(logging.INFO)
    doc_id = harness.upload("alice", V1_PATH)["doc_id"]
    harness.approve("alice", doc_id)
    before = {q["id"]: harness.ask("alice", q["question"], strategy)["answer"] for q in QUESTIONS}

    rep = harness.replace("alice", doc_id, V2_PATH)
    assert rep["doc_id"] == doc_id and rep["version"] == 2 and rep["status"] == "uploaded"
    ws = harness.knowledge_root / "User-Workspace/alice"
    assert (ws / "archive/v1" / UPLOAD_NAME).read_bytes() == V1_PATH.read_bytes()
    assert (ws / "uploads" / UPLOAD_NAME).read_bytes() == V2_PATH.read_bytes()

    # Approval gate: the index still holds v1 until the user approves v2 (D8).
    assert "every 30 days" in harness.ask("alice", QUESTIONS[0]["question"], strategy)["answer"]

    emb = harness.approve("alice", doc_id)
    assert emb["version"] == 2 and emb["status"] == "embedded"

    items = harness.items("user_alice", doc_id)
    assert len(items["ids"]) == emb["chunk_count"]
    assert all(i.startswith(f"{doc_id}:v2:") for i in items["ids"])
    assert {m["version"] for m in items["metadatas"]} == {2}
    assert not any(f in d for d in items["documents"] for q in QUESTIONS for f in q["v1_expected"])

    for q in QUESTIONS:
        after = harness.ask("alice", q["question"], strategy)
        step("compare", id=q["id"], before=before[q["id"]][:50].replace("\n", " "), after=after["answer"][:50].replace("\n", " "))
        for fact in q["v2_expected"]:
            assert fact in after["answer"], (q["id"], fact)
        for fact in q["v1_expected"]:
            assert fact not in after["answer"], (q["id"], fact)
        assert after["answer"] != before[q["id"]]
        assert all(s["version"] == 2 for s in after["sources"] if s["doc_id"] == doc_id)

    meta = harness.backend.get(f"/api/files/{doc_id}", headers={"X-User-Id": "alice"}).json()
    assert meta["version"] == 2 and meta["status"] == "embedded"

    log = events(caplog)
    assert_in_order(log, ["event=file.uploaded", "event=embedding.added", "event=rag.answer",
                          "event=embedding.added", "event=rag.answer", "event=ask.answered"])
    assert any(m.startswith("event=embedding.added") and "version=2" in m for m in log)
    assert any(m.startswith("event=rag.context") and f"{doc_id}:v2:" in m for m in log)
    assert not any(m.startswith("event=rag.context") and f"{doc_id}:v1:" in m for m in log[-3 * len(QUESTIONS):])
