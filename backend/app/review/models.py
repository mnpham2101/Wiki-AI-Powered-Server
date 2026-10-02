"""Types for the document review gate.

A `DocumentReview` is what one upload produced - the parsed, chunked, but
NOT YET EMBEDDED content - plus the human decision on it. It mirrors
`app.agents.models.AgentRun`'s status/reviewer/decision_note/decided_at
shape deliberately, so the two review workflows (agent-run verdicts,
document ingestion) stay consistent for anyone reading both.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.chunking import Chunk

ReviewStatus = Literal["pending_review", "approved", "rejected"]


@dataclass
class DocumentReview:
    """One uploaded document awaiting (or past) human sign-off before its
    chunks are embedded. `chunks` are editable while `status` is
    `pending_review`; `file_id` links back to the `app.api.storage` file
    registry entry created at upload time."""
    review_id: str
    file_id: str
    workspace_id: str
    process_id: str
    original_filename: str
    format: str
    document_id: str
    chunks: list[Chunk]
    counts_by_type: dict[str, int]
    warnings: list[str]
    created_at: str
    status: ReviewStatus = "pending_review"
    reviewer: str = ""
    decision_note: str = ""
    decided_at: str = ""
