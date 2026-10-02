"""Document review API: list/edit pending reviews, approve (-> embed and
index) or reject them (-> discard, no embedding call is ever made).

Mirrors `app.agents.routes`'s shape (a cached per-app resolver, the same
approve/reject decision pattern) so the two review workflows stay consistent.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request

from app.api import storage as file_storage
from app.api.errors import ApiError
from app.api.routes_files import check_ids

from . import storage as review_storage
from .models import DocumentReview
from .schemas import ChunkOut, DocumentReviewOut, ReviewDecisionRequest, ReviewEditRequest

router = APIRouter()


def _finalizer(request: Request):
    cached = getattr(request.app.state, "review_finalizer", None)
    if cached is not None:
        return cached
    from app.api.defaults import ReviewFinalizer

    finalizer = ReviewFinalizer()
    request.app.state.review_finalizer = finalizer
    return finalizer


def _to_response(review: DocumentReview) -> DocumentReviewOut:
    chunks = [
        ChunkOut(index=i, chunk_type=c.chunk_type, heading_path=c.heading_path, text=c.text, caption=c.caption)
        for i, c in enumerate(review.chunks)
    ]
    return DocumentReviewOut(
        review_id=review.review_id, file_id=review.file_id, workspace_id=review.workspace_id,
        process_id=review.process_id, original_filename=review.original_filename, format=review.format,
        document_id=review.document_id, chunks=chunks, counts_by_type=review.counts_by_type,
        warnings=review.warnings, created_at=review.created_at, status=review.status,
        reviewer=review.reviewer, decision_note=review.decision_note, decided_at=review.decided_at,
    )


def _get_or_404(request: Request, workspace_id: str, review_id: str) -> DocumentReview:
    deps = request.app.state.deps
    review = review_storage.get_review(deps.settings.data_dir, workspace_id, review_id)
    if review is None:
        raise ApiError(404, "review_not_found", f"No document review {review_id!r} in workspace {workspace_id!r}.")
    return review


def _require_pending(review: DocumentReview) -> None:
    if review.status != "pending_review":
        raise ApiError(409, "review_already_decided",
                        f"Review {review.review_id!r} was already {review.status}; it cannot be changed again.")


@router.get("/api/document-reviews", response_model=list[DocumentReviewOut])
def list_document_reviews(request: Request, workspace_id: str, status: str | None = None) -> list[DocumentReviewOut]:
    check_ids(workspace_id)
    deps = request.app.state.deps
    reviews = review_storage.list_reviews(deps.settings.data_dir, workspace_id)
    if status:
        reviews = [r for r in reviews if r.status == status]
    return [_to_response(r) for r in reviews]


@router.get("/api/document-reviews/{review_id}", response_model=DocumentReviewOut)
def get_document_review(request: Request, review_id: str, workspace_id: str) -> DocumentReviewOut:
    check_ids(workspace_id)
    return _to_response(_get_or_404(request, workspace_id, review_id))


@router.patch("/api/document-reviews/{review_id}", response_model=DocumentReviewOut)
def edit_document_review(request: Request, review_id: str, body: ReviewEditRequest) -> DocumentReviewOut:
    """Edit chunk text before approving - e.g. fixing an OCR/parse glitch the
    reviewer spotted. Only allowed while the review is still pending."""
    check_ids(body.workspace_id)
    deps = request.app.state.deps
    review = _get_or_404(request, body.workspace_id, review_id)
    _require_pending(review)
    for edit in body.edits:
        if not 0 <= edit.index < len(review.chunks):
            raise ApiError(400, "invalid_chunk_index",
                            f"chunk index {edit.index} is out of range (0..{len(review.chunks) - 1}).")
    chunks = list(review.chunks)
    for edit in body.edits:
        chunks[edit.index].text = edit.text
    updated = review_storage.update_review(deps.settings.data_dir, body.workspace_id, review_id, chunks=chunks)
    return _to_response(updated)


@router.post("/api/document-reviews/{review_id}/approve", response_model=DocumentReviewOut)
def approve_document_review(request: Request, review_id: str, body: ReviewDecisionRequest) -> DocumentReviewOut:
    check_ids(body.workspace_id)
    deps = request.app.state.deps
    review = _get_or_404(request, body.workspace_id, review_id)
    _require_pending(review)

    _finalizer(request).finalize(body.workspace_id, review.chunks)  # raises EmbeddingError -> 503 on failure

    now = datetime.now(timezone.utc).isoformat()
    updated = review_storage.update_review(
        deps.settings.data_dir, body.workspace_id, review_id,
        status="approved", reviewer=body.reviewer, decision_note=body.note, decided_at=now,
    )
    file_storage.update_file(deps.settings, body.workspace_id, review.file_id, status="approved")
    return _to_response(updated)


@router.post("/api/document-reviews/{review_id}/reject", response_model=DocumentReviewOut)
def reject_document_review(request: Request, review_id: str, body: ReviewDecisionRequest) -> DocumentReviewOut:
    check_ids(body.workspace_id)
    deps = request.app.state.deps
    review = _get_or_404(request, body.workspace_id, review_id)
    _require_pending(review)

    now = datetime.now(timezone.utc).isoformat()
    updated = review_storage.update_review(
        deps.settings.data_dir, body.workspace_id, review_id,
        status="rejected", reviewer=body.reviewer, decision_note=body.note, decided_at=now,
    )
    file_storage.update_file(deps.settings, body.workspace_id, review.file_id, status="rejected")
    found = file_storage.find_file(deps.settings, body.workspace_id, review.file_id)
    if found is not None:
        found[1].unlink(missing_ok=True)  # the raw upload was never embedded; nothing else to clean up
    return _to_response(updated)
