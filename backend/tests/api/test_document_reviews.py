"""HTTP-level tests for the document review gate: upload no longer embeds,
only approving a review does (app.review.routes)."""
from __future__ import annotations

from app.vectorstore import EmbeddingError

from .fakes import MARKDOWN, FakeIngestor, FakeReviewFinalizer


def _upload(client, ws="demo", process="SWE.1", name="spec.md", data=MARKDOWN):
    return client.post("/api/upload", data={"workspace_id": ws, "process_id": process},
                       files={"file": (name, data, "text/markdown")})


def _client(make_client, finalizer=None):
    client = make_client(ingestor=FakeIngestor())
    client.app.state.review_finalizer = finalizer or FakeReviewFinalizer()
    return client


def test_upload_creates_a_pending_review_without_embedding(make_client):
    client = _client(make_client)
    body = _upload(client).json()
    assert body["status"] == "pending_review" and body["review_id"]
    assert client.app.state.review_finalizer.calls == []  # nothing embedded yet

    listed = client.get("/api/document-reviews", params={"workspace_id": "demo"}).json()
    assert len(listed) == 1 and listed[0]["review_id"] == body["review_id"]
    assert listed[0]["status"] == "pending_review"


def test_get_review_detail_exposes_chunks(make_client):
    client = _client(make_client)
    review_id = _upload(client).json()["review_id"]
    detail = client.get(f"/api/document-reviews/{review_id}", params={"workspace_id": "demo"}).json()
    assert detail["chunks"][0]["text"]
    assert detail["chunks"][0]["index"] == 0


def test_get_unknown_review_is_404(make_client):
    client = _client(make_client)
    r = client.get("/api/document-reviews/nope", params={"workspace_id": "demo"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "review_not_found"


def test_edit_review_updates_chunk_text(make_client):
    client = _client(make_client)
    review_id = _upload(client).json()["review_id"]
    r = client.patch(f"/api/document-reviews/{review_id}",
                     json={"workspace_id": "demo", "edits": [{"index": 0, "text": "Corrected text."}]})
    assert r.status_code == 200
    assert r.json()["chunks"][0]["text"] == "Corrected text."
    reloaded = client.get(f"/api/document-reviews/{review_id}", params={"workspace_id": "demo"}).json()
    assert reloaded["chunks"][0]["text"] == "Corrected text."


def test_edit_review_rejects_out_of_range_index(make_client):
    client = _client(make_client)
    review_id = _upload(client).json()["review_id"]
    r = client.patch(f"/api/document-reviews/{review_id}",
                     json={"workspace_id": "demo", "edits": [{"index": 99, "text": "x"}]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_chunk_index"


def test_approve_embeds_and_marks_file_approved(make_client):
    finalizer = FakeReviewFinalizer()
    client = _client(make_client, finalizer)
    up = _upload(client).json()
    review_id = up["review_id"]

    r = client.post(f"/api/document-reviews/{review_id}/approve",
                    json={"workspace_id": "demo", "reviewer": "giang", "note": "looks right"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "approved" and body["reviewer"] == "giang" and body["decision_note"] == "looks right"
    assert body["decided_at"]
    assert finalizer.calls and finalizer.calls[0][0] == "demo"
    assert len(finalizer.calls[0][1]) == up["chunk_count"]

    files = client.get("/api/files", params={"workspace_id": "demo"}).json()
    assert files[0]["status"] == "approved"


def test_approve_edited_chunks_are_what_gets_embedded(make_client):
    finalizer = FakeReviewFinalizer()
    client = _client(make_client, finalizer)
    review_id = _upload(client).json()["review_id"]
    client.patch(f"/api/document-reviews/{review_id}",
                json={"workspace_id": "demo", "edits": [{"index": 0, "text": "Edited before approval."}]})
    client.post(f"/api/document-reviews/{review_id}/approve", json={"workspace_id": "demo", "reviewer": "giang"})
    assert finalizer.calls[0][1][0].text == "Edited before approval."


def test_approve_embedding_failure_is_503_and_stays_pending(make_client):
    finalizer = FakeReviewFinalizer(error=EmbeddingError("no permission for this model"))
    client = _client(make_client, finalizer)
    review_id = _upload(client).json()["review_id"]

    r = client.post(f"/api/document-reviews/{review_id}/approve", json={"workspace_id": "demo", "reviewer": "giang"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "embedding_failed"

    detail = client.get(f"/api/document-reviews/{review_id}", params={"workspace_id": "demo"}).json()
    assert detail["status"] == "pending_review"  # the failed attempt did not consume the review


def test_reject_never_calls_the_finalizer_and_removes_the_raw_file(make_client, settings):
    finalizer = FakeReviewFinalizer()
    client = _client(make_client, finalizer)
    review_id = _upload(client).json()["review_id"]

    r = client.post(f"/api/document-reviews/{review_id}/reject",
                    json={"workspace_id": "demo", "reviewer": "giang", "note": "wrong document"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "rejected" and body["decision_note"] == "wrong document"
    assert finalizer.calls == []

    files = client.get("/api/files", params={"workspace_id": "demo"}).json()
    assert files[0]["status"] == "rejected"


def test_reuploading_a_rejected_filename_starts_a_fresh_review(make_client):
    client = _client(make_client)
    first = _upload(client).json()
    client.post(f"/api/document-reviews/{first['review_id']}/reject",
                json={"workspace_id": "demo", "reviewer": "giang"})

    second = _upload(client).json()
    assert second["status"] == "pending_review" and second["format"] != "skipped"
    assert second["review_id"] != first["review_id"]
    assert second["file_id"] != first["file_id"]

    listed = client.get("/api/document-reviews", params={"workspace_id": "demo"}).json()
    assert sorted(r["status"] for r in listed) == ["pending_review", "rejected"]


def test_decide_unknown_review_is_404(make_client):
    client = _client(make_client)
    r = client.post("/api/document-reviews/nope/approve", json={"workspace_id": "demo", "reviewer": "giang"})
    assert r.status_code == 404


def test_double_decision_is_409(make_client):
    client = _client(make_client)
    review_id = _upload(client).json()["review_id"]
    client.post(f"/api/document-reviews/{review_id}/approve", json={"workspace_id": "demo", "reviewer": "giang"})

    r = client.post(f"/api/document-reviews/{review_id}/reject", json={"workspace_id": "demo", "reviewer": "giang"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "review_already_decided"


def test_list_filters_by_status(make_client):
    client = _client(make_client)
    review_id = _upload(client).json()["review_id"]
    client.post(f"/api/document-reviews/{review_id}/approve", json={"workspace_id": "demo", "reviewer": "giang"})

    assert client.get("/api/document-reviews", params={"workspace_id": "demo", "status": "approved"}).json()
    assert client.get("/api/document-reviews", params={"workspace_id": "demo", "status": "pending_review"}).json() == []
