"""Wire format of the API (TASK-303): what the UI (TASK-403/404) codes against."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Mode = Literal["general", "traceability", "consistency", "verifiability"]


class QueryRequest(BaseModel):
    workspace_id: str
    question: str = Field(min_length=1)
    process_id: str | None = None
    doc_id: str | None = None
    session_id: str | None = None
    mode: Mode = "general"
    k: int | None = Field(default=None, ge=1, le=20)  # None: server default (DEFAULT_K, 5)


class ChatSessionCreateRequest(BaseModel):
    workspace_id: str = Field(min_length=1)


class ChatSessionResponse(BaseModel):
    workspace_id: str
    session_id: str
    created_at: str
    message_count: int = 0


class FeedbackMemoryRequest(BaseModel):
    workspace_id: str = Field(min_length=1)
    session_id: str | None = None
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    feedback: str = "helpful"
    comment: str = ""
    source_labels: list[int] = Field(default_factory=list)


class FeedbackMemoryEntry(BaseModel):
    workspace_id: str
    session_id: str
    question: str
    answer: str
    feedback: str
    comment: str = ""
    source_labels: list[int] = Field(default_factory=list)
    created_at: str


class Source(BaseModel):
    label: int
    doc_id: str
    source_filename: str
    heading_path: str
    chunk_type: str
    score: float
    text: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[Source]
    grounded: bool = False
    evidence_count: int = 0
    citation_valid: bool = True
    citation_issues: list[str] = []


class FileInfo(BaseModel):
    file_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    workspace_id: str
    process_id: str = ""
    uploaded_at: str
    # Records written before the review gate existed have no "status" key;
    # they were already indexed under the old synchronous upload, so they
    # default to "approved" rather than reappearing as pending.
    status: str = "approved"


class UploadResponse(FileInfo):
    document_id: str
    format: str
    chunk_count: int
    counts_by_type: dict[str, int]
    warnings: list[str] = []
    review_id: str = ""  # POST /api/document-reviews/{review_id}/approve to index these chunks


class WorkspaceCreateRequest(BaseModel):
    workspace_id: str = Field(min_length=1)


class WorkspaceInfo(BaseModel):
    workspace_id: str
    file_count: int
    process_ids: list[str]
    chunk_count: int | None = None  # None when the vector store stat is unavailable
    created_at: str | None = None  # earliest upload time, None for an empty workspace
    updated_at: str | None = None  # latest upload time, None for an empty workspace


class HealthResponse(BaseModel):
    status: str
    llm_configured: bool
    provider: str = "offline"
    fallback_provider: str | None = None
    embedding_provider: str = "fake"
    vector_store_ok: bool = False


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class CloseSessionSource(BaseModel):
    source_filename: str = ""
    heading_path: str = ""
    url: str = ""


class CloseSessionTurn(BaseModel):
    question: str = ""
    answer: str = ""
    sources: list[CloseSessionSource] = Field(default_factory=list)


class CloseSessionRequest(BaseModel):
    workspace_id: str = Field(min_length=1)
    session_id: str = ""
    consent: bool = False  # nothing is written unless the user explicitly said yes
    turns: list[CloseSessionTurn] = Field(default_factory=list)


class CloseSessionResponse(BaseModel):
    saved: bool
    session_id: str = ""
    expires_at: str = ""
