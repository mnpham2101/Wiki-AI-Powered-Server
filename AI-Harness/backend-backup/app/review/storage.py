"""JSON persistence for document reviews: one file per workspace, atomic
write, in-process lock - the same convention as `app.api.storage` and
`app.agents.storage`.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from pathlib import Path

from app.chunking import Chunk

from .models import DocumentReview

_lock = threading.Lock()


def _reviews_path(data_dir: Path, workspace_id: str) -> Path:
    return Path(data_dir) / "document_reviews" / f"{workspace_id}.json"


def _from_dict(data: dict) -> DocumentReview:
    data = dict(data)
    data["chunks"] = [Chunk(**c) for c in data["chunks"]]
    return DocumentReview(**data)


def _atomic_write(path: Path, reviews: list[DocumentReview]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(r) for r in reviews], ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def list_reviews(data_dir: Path, workspace_id: str) -> list[DocumentReview]:
    path = _reviews_path(data_dir, workspace_id)
    if not path.exists():
        return []
    return [_from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def get_review(data_dir: Path, workspace_id: str, review_id: str) -> DocumentReview | None:
    return next((r for r in list_reviews(data_dir, workspace_id) if r.review_id == review_id), None)


def save_review(data_dir: Path, review: DocumentReview) -> None:
    path = _reviews_path(data_dir, review.workspace_id)
    with _lock:
        reviews = list_reviews(data_dir, review.workspace_id)
        reviews.append(review)
        _atomic_write(path, reviews)


def delete_reviews(data_dir: Path, workspace_id: str) -> None:
    """Remove the workspace's review history (called on workspace delete,
    mirroring `app.agents.storage.delete_runs`)."""
    with _lock:
        _reviews_path(data_dir, workspace_id).unlink(missing_ok=True)


def update_review(data_dir: Path, workspace_id: str, review_id: str, **changes: object) -> DocumentReview | None:
    """Apply `changes` (e.g. `status=`, `chunks=`, `reviewer=`) to the stored
    review and re-persist it; returns the updated review, or None if
    `review_id` is unknown."""
    path = _reviews_path(data_dir, workspace_id)
    with _lock:
        reviews = list_reviews(data_dir, workspace_id)
        updated: DocumentReview | None = None
        for review in reviews:
            if review.review_id == review_id:
                for key, value in changes.items():
                    setattr(review, key, value)
                updated = review
                break
        if updated is not None:
            _atomic_write(path, reviews)
        return updated
