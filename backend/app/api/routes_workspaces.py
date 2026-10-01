"""GET/POST /api/workspaces, GET/DELETE /api/workspaces/{workspace_id} (TASK-402).

A workspace is its metadata index plus its raw files (`app.api.storage`) and,
once a document has been indexed, a vector store collection (TASK-301). This
layer only lists, creates and deletes those containers; it never retrieves or
answers a question (`POST /api/query`, TASK-303).

The vector-store stat (`chunk_count`) and cleanup on delete go through the
optional `WorkspaceStore` port (`deps.store`): a workspace is still fully
usable from this API when it is not wired, just without that one stat.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Request, status

from app.agents import storage as agent_storage
from app.review import storage as review_storage

from . import storage
from .errors import ApiError
from .routes_files import check_ids
from .schemas import WorkspaceCreateRequest, WorkspaceInfo

log = logging.getLogger(__name__)
router = APIRouter()


def _chunk_count(deps, workspace_id: str) -> int | None:
    """Best-effort vector count; None when no store is wired or it fails."""
    if deps.store is None:
        return None
    try:
        return deps.store.count(workspace_id)
    except Exception as exc:  # noqa: BLE001 - a secondary stat, never fails the request
        log.warning("chunk count unavailable for workspace=%s: %s", workspace_id, exc)
        return None


def _workspace_info(deps, workspace_id: str) -> WorkspaceInfo:
    files = storage.list_files(deps.settings, workspace_id)
    process_ids = sorted({f["process_id"] for f in files if f.get("process_id")})
    uploaded_ats = sorted(f["uploaded_at"] for f in files if f.get("uploaded_at"))
    return WorkspaceInfo(
        workspace_id=workspace_id,
        file_count=len(files),
        process_ids=process_ids,
        chunk_count=_chunk_count(deps, workspace_id),
        created_at=uploaded_ats[0] if uploaded_ats else None,
        updated_at=uploaded_ats[-1] if uploaded_ats else None,
    )


@router.get("/api/workspaces", response_model=list[WorkspaceInfo])
def list_workspaces(request: Request) -> list[WorkspaceInfo]:
    deps = request.app.state.deps
    return [_workspace_info(deps, ws) for ws in storage.list_workspaces(deps.settings)]


@router.post("/api/workspaces", response_model=WorkspaceInfo, status_code=status.HTTP_201_CREATED)
def create_workspace(request: Request, body: WorkspaceCreateRequest) -> WorkspaceInfo:
    deps = request.app.state.deps
    check_ids(body.workspace_id)
    if storage.workspace_exists(deps.settings, body.workspace_id):
        raise ApiError(409, "workspace_exists", f"Workspace {body.workspace_id!r} already exists.")
    storage.create_workspace(deps.settings, body.workspace_id)
    log.info("workspace created id=%s", body.workspace_id)
    return _workspace_info(deps, body.workspace_id)


@router.get("/api/workspaces/{workspace_id}", response_model=WorkspaceInfo)
def get_workspace(request: Request, workspace_id: str) -> WorkspaceInfo:
    deps = request.app.state.deps
    check_ids(workspace_id)
    if not storage.workspace_exists(deps.settings, workspace_id):
        raise ApiError(404, "workspace_not_found", f"Workspace {workspace_id!r} does not exist.")
    return _workspace_info(deps, workspace_id)


def _cleanup_workspace(deps, workspace_id: str) -> None:
    """Best-effort cleanup for metadata, raw files, agent history and vector store."""
    steps = [
        ("metadata_and_files", lambda: storage.delete_workspace(deps.settings, workspace_id)),
        ("agent_runs", lambda: agent_storage.delete_runs(deps.settings.data_dir, workspace_id)),
        ("document_reviews", lambda: review_storage.delete_reviews(deps.settings.data_dir, workspace_id)),
    ]
    if deps.store is not None:
        steps.append(("vector_store", lambda: deps.store.delete_workspace(workspace_id)))

    for name, step in steps:
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - best effort, request should still succeed
            log.warning("workspace cleanup step failed: name=%s workspace=%s error=%s", name, workspace_id, exc)


@router.delete("/api/workspaces/{workspace_id}", response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(request: Request, workspace_id: str) -> None:
    deps = request.app.state.deps
    check_ids(workspace_id)
    if not storage.workspace_exists(deps.settings, workspace_id):
        raise ApiError(404, "workspace_not_found", f"Workspace {workspace_id!r} does not exist.")
    _cleanup_workspace(deps, workspace_id)
    log.info("workspace deleted id=%s", workspace_id)
