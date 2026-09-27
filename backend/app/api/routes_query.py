"""POST /api/query: retrieve, render the prompt, call the LLM, attach sources.

A plain `def` endpoint: the retriever (embeds the question, touches the store)
and the LLM client (HTTP) are blocking, so FastAPI runs the whole handler in
its threadpool.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from . import storage
from .errors import ApiError
from .ports import ContextItem, RetrievedChunk
from .routes_files import check_ids
from .schemas import QueryRequest, QueryResponse, Source

log = logging.getLogger(__name__)
router = APIRouter()

NO_EVIDENCE_ANSWER = "The workspace has no relevant information for this question."

# Ánh xạ các mode từ frontend sang đúng tên prompt template trong registry
MODE_PROMPT_MAP = {
    "general": "general_qa",
    "general_qa": "general_qa",
    "consistency": "consistency",
    "traceability": "traceability",
    "verifiability": "verifiability",
}


def _heading(item: RetrievedChunk) -> str:
    return " > ".join(item.chunk.heading_path)


def build_contexts(retrieved: list[RetrievedChunk]) -> list[ContextItem]:
    """Numbered 1..n in rank order: the [n] markers the model must cite."""
    return [
        ContextItem(
            label=i,
            source=r.chunk.source_filename or r.chunk.document_title,
            location=_heading(r),
            chunk_type=r.chunk.chunk_type,
            text=r.chunk.text,
        )
        for i, r in enumerate(retrieved, start=1)
    ]


def build_sources(retrieved: list[RetrievedChunk]) -> list[Source]:
    """From the retrieved chunks themselves, never from the model's text."""
    return [
        Source(
            label=i,
            doc_id=r.chunk.doc_id,
            source_filename=r.chunk.source_filename or r.chunk.document_title,
            heading_path=_heading(r),
            chunk_type=r.chunk.chunk_type,
            score=r.score,
            text=r.chunk.text,
        )
        for i, r in enumerate(retrieved, start=1)
    ]


@router.post("/api/query", response_model=QueryResponse)
def query(request: Request, body: QueryRequest) -> QueryResponse:
    deps = request.app.state.deps
    process_id = check_ids(body.workspace_id, body.process_id)
    if deps.llm is None:
        raise ApiError(500, "llm_not_configured", "No LLM is configured; set a valid OPENAI_API_KEY in backend/.env.")
    if deps.retriever is None or deps.renderer is None:
        raise ApiError(503, "rag_not_configured", "The retrieval backend is not wired yet.")
    if not storage.list_files(deps.settings, body.workspace_id):
        raise ApiError(404, "workspace_not_found", f"Workspace {body.workspace_id!r} has no indexed documents.")

    k = body.k or deps.settings.default_k
    
    # Nếu không tìm thấy theo filter, cho phép fallback tìm trên toàn bộ workspace
    filters = {"process_id": process_id} if process_id else None

    retrieved = deps.retriever.retrieve(body.workspace_id, body.question, k, filters)
    
    # NẾU KHÔNG CÓ CHUNKS TRONG NHÓM NÀY, TỰ ĐỘNG TÌM TRÊN TOÀN WORKSPACE
    if not retrieved and process_id:
        print(f"Không thấy trong nhóm {process_id}, đang tìm trên toàn bộ workspace...")
        retrieved = deps.retriever.retrieve(body.workspace_id, body.question, k, None)

    print(f"\n======== SỐ CHUNKS TÌM ĐƯỢC: {len(retrieved)} ========")
    for idx, r in enumerate(retrieved):
        print(f"--- Chunk {idx+1}: text = {r.chunk.text[:150]!r} | file = {r.chunk.source_filename!r}")
    print("===================================================\n")

    if not retrieved:
        return QueryResponse(answer=NO_EVIDENCE_ANSWER, sources=[], grounded=False, evidence_count=0)

    # Chuyển đổi mode (ví dụ 'general' -> 'general_qa') để tránh lỗi PromptNotFound
    prompt_template_name = MODE_PROMPT_MAP.get(body.mode, body.mode or "general_qa")

    messages = deps.renderer.render(
        prompt_template_name,
        question=body.question,
        contexts=build_contexts(retrieved),
        process_id=process_id or None,
    )
    answer = deps.llm.complete(messages, timeout=deps.settings.llm_timeout_s)
    normalized = answer.strip().lower()
    grounded = (
        len(retrieved) > 0
        and "not found in the provided documents" not in normalized
        and "not found" not in normalized
        and "insufficient" not in normalized
    )
    log.info("query workspace=%s mode=%s (template=%s) k=%d sources=%d grounded=%s", 
             body.workspace_id, body.mode, prompt_template_name, k, len(retrieved), grounded)
    return QueryResponse(
        answer=answer,
        sources=build_sources(retrieved),
        grounded=grounded,
        evidence_count=len(retrieved),
    )