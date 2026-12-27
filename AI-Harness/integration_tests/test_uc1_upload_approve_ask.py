import logging
import pytest
from harness import QUESTIONS, UPLOAD_NAME, V1_PATH, assert_in_order, events, step

@pytest.mark.parametrize("strategy", ["dense", "sparse"])
def test_uc1_answer_contains_v1_facts(harness, caplog, strategy):
    caplog.set_level(logging.INFO)

    doc = harness.upload("alice", V1_PATH)
    assert doc["version"] == 1 and doc["status"] == "uploaded"
    saved = harness.knowledge_root / "User-Workspace/alice/uploads" / UPLOAD_NAME
    assert saved.read_bytes() == V1_PATH.read_bytes()

    emb = harness.approve("alice", doc["doc_id"])
    assert emb["doc_id"] == doc["doc_id"] and emb["version"] == 1 and emb["status"] == "embedded"
    assert emb["chunk_count"] >= 1

    for q in QUESTIONS:
        res = harness.ask("alice", q["question"], strategy=strategy)
        step("answer", id=q["id"], preview=res["answer"][:80].replace("\n", " "))
        for fact in q["v1_expected"]:
            assert fact in res["answer"], (q["id"], fact)
        for fact in q["v2_expected"]:
            assert fact not in res["answer"], (q["id"], fact)
        assert any(s["doc_id"] == doc["doc_id"] and s["version"] == 1 and s["label"].startswith("D") for s in res["sources"])

    assert_in_order(events(caplog), [
        "event=file.uploaded", "event=embedding.added",
        "event=ask.received", "event=rag.query", "event=rag.context", "event=rag.answer", "event=ask.answered",
    ])
