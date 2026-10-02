from __future__ import annotations

from app.chunking import Chunk
from app.review.models import DocumentReview
from app.review.storage import get_review, list_reviews, save_review, update_review


def _review(review_id="r1", workspace_id="ws"):
    return DocumentReview(
        review_id=review_id, file_id="f1", workspace_id=workspace_id, process_id="SWE.1",
        original_filename="spec.md", format="markdown", document_id="doc1",
        chunks=[Chunk(chunk_type="text", text="The unit shall log.", heading_path=["Spec", "1 Intro"],
                      doc_id="doc1", source_filename="spec.md")],
        counts_by_type={"text": 1}, warnings=[], created_at="2026-01-01T00:00:00+00:00",
    )


def test_save_and_list_round_trips_nested_chunks(tmp_path):
    save_review(tmp_path, _review())
    [review] = list_reviews(tmp_path, "ws")
    assert review.review_id == "r1" and review.status == "pending_review"
    assert review.chunks[0].text == "The unit shall log."
    assert review.chunks[0].heading_path == ["Spec", "1 Intro"]


def test_list_reviews_is_empty_for_an_unknown_workspace(tmp_path):
    assert list_reviews(tmp_path, "nope") == []


def test_get_review_finds_by_id(tmp_path):
    save_review(tmp_path, _review("r1"))
    save_review(tmp_path, _review("r2"))
    assert get_review(tmp_path, "ws", "r2").review_id == "r2"
    assert get_review(tmp_path, "ws", "missing") is None


def test_update_review_persists_the_decision(tmp_path):
    save_review(tmp_path, _review())
    updated = update_review(tmp_path, "ws", "r1", status="approved", reviewer="giang", decision_note="ok")
    assert updated.status == "approved" and updated.reviewer == "giang"

    reloaded = get_review(tmp_path, "ws", "r1")
    assert reloaded.status == "approved" and reloaded.decision_note == "ok"


def test_update_review_can_replace_chunks(tmp_path):
    save_review(tmp_path, _review())
    edited = [Chunk(chunk_type="text", text="Edited text.", heading_path=["Spec"], doc_id="doc1")]
    updated = update_review(tmp_path, "ws", "r1", chunks=edited)
    assert updated.chunks[0].text == "Edited text."
    assert get_review(tmp_path, "ws", "r1").chunks[0].text == "Edited text."


def test_update_review_returns_none_for_unknown_id(tmp_path):
    save_review(tmp_path, _review())
    assert update_review(tmp_path, "ws", "missing", status="approved") is None


def test_workspaces_do_not_share_reviews(tmp_path):
    save_review(tmp_path, _review("r1", workspace_id="ws1"))
    save_review(tmp_path, _review("r1", workspace_id="ws2"))
    assert len(list_reviews(tmp_path, "ws1")) == 1
    assert len(list_reviews(tmp_path, "ws2")) == 1
