"""Open bug: deleting a file leaves its chunks in Chroma, so /api/ask still answers from it."""

import pytest

from harness import QUESTIONS, V1_PATH, Harness


# strict: the day the bug is fixed this test XPASSes and fails the run, so the marker gets removed.
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="delete does not remove the document's vectors")
def test_deleted_document_is_no_longer_answered(harness: Harness):
    question = QUESTIONS[0]["question"]
    doc_id = harness.upload("bob", V1_PATH)["doc_id"]
    harness.approve("bob", doc_id)
    assert doc_id in {s["doc_id"] for s in harness.ask("bob", question)["sources"]}

    assert harness.backend.delete(f"/api/files/{doc_id}", headers={"X-User-Id": "bob"}).status_code == 204

    assert doc_id not in {s["doc_id"] for s in harness.ask("bob", question)["sources"]}
    assert harness.items("user_bob", doc_id)["ids"] == []
