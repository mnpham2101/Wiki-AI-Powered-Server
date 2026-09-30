"""Wire format of the document review API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ChunkOut(BaseModel):
    index: int  # position in `DocumentReview.chunks`; what `ChunkEdit.index` targets
    chunk_type: str
    heading_path: list[str]
    text: str
    caption: str = ""


class DocumentReviewOut(BaseModel):
    review_id: str
    file_id: str
    workspace_id: str
    process_id: str
    original_filename: str
    format: str
    document_id: str
    chunks: list[ChunkOut]
    counts_by_type: dict[str, int]
    warnings: list[str]
    created_at: str
    status: str
    reviewer: str = ""
    decision_note: str = ""
    decided_at: str = ""


class ChunkEdit(BaseModel):
    index: int = Field(ge=0)
    text: str = Field(min_length=1)


class ReviewEditRequest(BaseModel):
    workspace_id: str
    edits: list[ChunkEdit] = Field(min_length=1)


class ReviewDecisionRequest(BaseModel):
    workspace_id: str
    reviewer: str = Field(min_length=1)
    note: str = ""
