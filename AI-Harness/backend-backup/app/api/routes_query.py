"""POST /api/query: retrieve, render the prompt, call the LLM, attach sources.

A plain `def` endpoint: the retriever (embeds the question, touches the store)
and the LLM client (HTTP) are blocking, so FastAPI runs the whole handler in
its threadpool.
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Request

from . import storage
from .errors import ApiError
from .ports import ContextItem, RetrievedChunk
from .routes_chat_memory import save_feedback_memory_record
from .routes_files import check_ids
from .schemas import QueryRequest, QueryResponse, Source

log = logging.getLogger(__name__)
router = APIRouter()

NO_EVIDENCE_ANSWER = "The workspace has no relevant information for this question."

# Ánh xạ các mode từ frontend sang đúng tên prompt template trong registry
MODE_PROMPT_MAP = {
    "general": "general",
    "general_qa": "general",
    "consistency": "consistency",
    "traceability": "traceability",
    "verifiability": "verifiability",
}


def _extract_citation_labels(answer: str) -> list[int]:
    return [int(match) for match in re.findall(r"\[(\d+)\]", answer)]


def _validate_citations(answer: str, sources: list[Source]) -> tuple[bool, list[str]]:
    issues: list[str] = []
    labels = _extract_citation_labels(answer)
    available = {source.label for source in sources}

    if sources and not labels:
        issues.append("Answer is missing inline citations for the retrieved evidence.")

    for label in labels:
        if label not in available:
            issues.append(f"Answer cites source [{label}] which is not in the available evidence set {sorted(available)}.")

    return not issues, issues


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
        issue_text = "No evidence was retrieved for this query."
        try:
            save_feedback_memory_record(
                deps.settings,
                body.workspace_id,
                body.session_id,
                body.question,
                NO_EVIDENCE_ANSWER,
                "not_helpful",
                issue_text,
                [],
            )
        except Exception as exc:  # pragma: no cover - defensive, should not break the response
            log.warning("failed to auto-save feedback for missing evidence: %s", exc)
        return QueryResponse(
            answer=NO_EVIDENCE_ANSWER,
            sources=[],
            grounded=False,
            evidence_count=0,
            citation_valid=False,
            citation_issues=[issue_text],
        )

    prompt_template_name = MODE_PROMPT_MAP.get(body.mode, body.mode or "general")

    messages = deps.renderer.render(
        prompt_template_name,
        question=body.question,
        contexts=build_contexts(retrieved),
        process_id=process_id or None,
    )
    answer = deps.llm.complete(messages, timeout=deps.settings.llm_timeout_s)
    sources = build_sources(retrieved)
    citation_valid, citation_issues = _validate_citations(answer, sources)
    normalized = answer.strip().lower()
    grounded = (
        len(retrieved) > 0
        and citation_valid
        and "not found in the provided documents" not in normalized
        and "not found" not in normalized
        and "insufficient" not in normalized
    )
    log.info("query workspace=%s mode=%s (template=%s) k=%d sources=%d grounded=%s citation_valid=%s issues=%s",
             body.workspace_id, body.mode, prompt_template_name, k, len(retrieved), grounded, citation_valid, citation_issues)
    if not grounded or citation_issues:
        issue_text = "; ".join(citation_issues) if citation_issues else "The answer failed grounding validation."
        try:
            save_feedback_memory_record(
                deps.settings,
                body.workspace_id,
                body.session_id,
                body.question,
                answer,
                "not_helpful",
                issue_text,
                [source.label for source in sources],
            )
        except Exception as exc:  # pragma: no cover - defensive, should not break the response
            log.warning("failed to auto-save feedback for grounded answer: %s", exc)
    return QueryResponse(
        answer=answer,
        sources=sources,
        grounded=grounded,
        evidence_count=len(retrieved),
        citation_valid=citation_valid,
        citation_issues=citation_issues,
    )