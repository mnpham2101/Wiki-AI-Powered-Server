"""POST /api/upload and GET /api/files.

Plain `def` endpoints: FastAPI runs them in its threadpool, so file writes,
parsing and embedding never block the event loop.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse

from app.ingestion import IngestionError
from app.review.models import DocumentReview
from app.review.storage import save_review as save_document_review

from . import storage
from .deps import ALLOWED_EXTENSIONS
from .errors import ApiError
from .ids import validate_process_id, validate_workspace_id
from .schemas import FileInfo, UploadResponse

log = logging.getLogger(__name__)
router = APIRouter()


def check_ids(workspace_id: str, process_id: str | None = None) -> str:
    """Reject bad ids (400) before anything touches the file system or store."""
    try:
        validate_workspace_id(workspace_id)
        return validate_process_id(process_id)
    except ValueError as exc:
        raise ApiError(400, "invalid_id", str(exc)) from exc


@router.post("/api/upload", response_model=UploadResponse)
def upload(
    request: Request,
    workspace_id: str = Form(...),
    process_id: str = Form(""),
    file: UploadFile = File(...),
) -> UploadResponse:
    deps = request.app.state.deps
    settings = deps.settings
    process_id = check_ids(workspace_id, process_id)
    client_name = file.filename or ""
    if not client_name:
        raise ApiError(400, "missing_filename", "The uploaded file has no name.")
    
    clean_filename = Path(client_name.replace("\\", "/")).name
    ext = Path(client_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ApiError(415, "unsupported_type", f"Unsupported file type {ext or '(none)'!r}; allowed: "
                       + ", ".join(sorted(ALLOWED_EXTENSIONS)) + ".")

    # === [KIỂM TRA TRÙNG LẶP] ===
    # A rejected file never got embedded, so re-uploading the same filename
    # (e.g. a corrected version) must start a fresh review, not be silently
    # skipped as if it were already indexed.
    existing_files = storage.list_files(settings, workspace_id)
    for existing in existing_files:
        if existing.get("original_filename") == clean_filename and existing.get("status", "approved") != "rejected":
            log.info("File '%s' already exists in workspace '%s'. Skipping ingestion.", clean_filename, workspace_id)
            return UploadResponse(
                file_id=existing.get("file_id", "existing"),
                original_filename=clean_filename,
                content_type=file.content_type or "application/octet-stream",
                size_bytes=existing.get("size_bytes", 0),
                workspace_id=workspace_id,
                process_id=existing.get("process_id", process_id),
                uploaded_at=existing.get("uploaded_at", datetime.now(timezone.utc).isoformat()),
                document_id=existing.get("file_id", "existing"),
                format="skipped",
                chunk_count=0,
                counts_by_type={},
                warnings=[f"Tài liệu '{clean_filename}' đã tồn tại trong workspace này. Đã bỏ qua bước embedding để chống trùng lặp!"],
                status=existing.get("status", "approved"),
                review_id="",  # no new review is created for a skipped duplicate
            )
    # ==============================

    if deps.ingestor is None:
        raise ApiError(503, "ingestor_not_configured", "No ingestion backend is wired.")

    file_id, path, size = storage.save_upload(file.file, settings, workspace_id, client_name)
    try:
        # Parse + chunk only (deps.ingestor is a DocumentIngestor): embedding
        # happens later, in app.review.routes, once a human approves this
        # document's review - see ReviewFinalizer in app.api.defaults.
        result = deps.ingestor.ingest(path, workspace_id, process_id)
    except IngestionError as exc:
        path.unlink(missing_ok=True)
        raise ApiError(422, "ingestion_failed", str(exc)) from exc

    info = FileInfo(
        file_id=file_id,
        original_filename=clean_filename,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=size,
        workspace_id=workspace_id,
        process_id=process_id,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
        status="pending_review",
    )
    storage.add_file(settings, info.model_dump())
    review = DocumentReview(
        review_id=uuid.uuid4().hex,
        file_id=file_id,
        workspace_id=workspace_id,
        process_id=process_id,
        original_filename=clean_filename,
        format=result.format.value,
        document_id=result.document_id,
        chunks=result.chunks,
        counts_by_type=result.counts_by_type,
        warnings=result.warnings,
        created_at=info.uploaded_at,
    )
    save_document_review(settings.data_dir, review)
    log.info("upload workspace=%s file=%s chunks=%d review=%s", workspace_id, info.original_filename,
              len(result.chunks), review.review_id)
    return UploadResponse(
        **info.model_dump(),
        document_id=result.document_id,
        format=result.format.value,
        chunk_count=len(result.chunks),
        counts_by_type=result.counts_by_type,
        warnings=result.warnings,
        review_id=review.review_id,
    )

@router.get("/api/files", response_model=list[FileInfo])
def list_files(request: Request, workspace_id: str) -> list[FileInfo]:
    check_ids(workspace_id)
    return [FileInfo(**r) for r in storage.list_files(request.app.state.deps.settings, workspace_id)]


@router.get("/api/files/{file_id}/download")
def download(request: Request, file_id: str, workspace_id: str) -> FileResponse:
    check_ids(workspace_id)
    found = storage.find_file(request.app.state.deps.settings, workspace_id, file_id)
    if found is None:
        raise ApiError(404, "file_not_found", f"No file {file_id!r} in workspace {workspace_id!r}.")
    record, path = found
    return FileResponse(path, filename=record["original_filename"])
