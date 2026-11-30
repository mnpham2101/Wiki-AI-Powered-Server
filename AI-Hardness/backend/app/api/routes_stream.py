"""Streaming query endpoint built on top of the existing retrieval + prompt flow."""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from . import storage
from .errors import ApiError
from .routes_files import check_ids
from .routes_query import MODE_PROMPT_MAP, build_contexts, build_sources, _validate_citations
from .schemas import QueryRequest

router = APIRouter()


@router.post("/api/query/stream")
def query_stream(request: Request, body: QueryRequest) -> StreamingResponse:
    """Stream the LLM answer in SSE chunks while preserving the grounded validation flow."""
    deps = request.app.state.deps
    process_id = check_ids(body.workspace_id, body.process_id)
    if deps.llm is None:
        raise ApiError(500, "llm_not_configured", "No LLM is configured; set a valid OPENAI_API_KEY in backend/.env.")
    if deps.retriever is None or deps.renderer is None:
        raise ApiError(503, "rag_not_configured", "The retrieval backend is not wired yet.")
    if not storage.list_files(deps.settings, body.workspace_id):
        raise ApiError(404, "workspace_not_found", f"Workspace {body.workspace_id!r} has no indexed documents.")

    k = body.k or deps.settings.default_k
    filters = {"process_id": process_id} if process_id else None

    def _event(data: dict, event_name: str = "message") -> str:
        return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"

    def _stream() -> str:
        try:
            retrieved = deps.retriever.retrieve(body.workspace_id, body.question, k, filters)
            if not retrieved and process_id:
                retrieved = deps.retriever.retrieve(body.workspace_id, body.question, k, None)
        except Exception as exc:
            yield _event({"type": "error", "message": f"Retrieval failed: {exc}"}, "error")
            return

        if not retrieved:
            payload = {"answer": "The workspace has no relevant information for this question.", "sources": [], "grounded": False, "evidence_count": 0, "citation_valid": False, "citation_issues": ["No evidence was retrieved for this query."]}
            yield _event(payload, "final")
            return

        prompt_template_name = MODE_PROMPT_MAP.get(body.mode, body.mode or "general")
        messages = deps.renderer.render(
            prompt_template_name,
            question=body.question,
            contexts=build_contexts(retrieved),
            process_id=process_id or None,
        )
        stream_fn = getattr(deps.llm, "stream", None)
        buffer: list[str] = []
        yielded_text = False
        try:
            if callable(stream_fn):
                yield _event({"type": "start", "workspace_id": body.workspace_id, "process_id": process_id}, "start")
                for piece in stream_fn(messages, timeout=deps.settings.llm_timeout_s):
                    if not piece:
                        continue
                    buffer.append(piece)
                    yielded_text = True
                    yield _event({"type": "delta", "text": piece}, "delta")
            else:
                answer = deps.llm.complete(messages, timeout=deps.settings.llm_timeout_s)
                buffer.append(answer)
                yielded_text = True
                yield _event({"type": "delta", "text": answer}, "delta")
        except Exception as exc:
            yield _event({"type": "error", "message": f"LLM error: {exc}"}, "error")
            return

        answer = "".join(buffer).strip()
        if not yielded_text:
            answer = ""
        sources = build_sources(retrieved)
        citation_valid, citation_issues = _validate_citations(answer, sources)
        grounded = (
            len(retrieved) > 0
            and citation_valid
            and "not found in the provided documents" not in answer.lower()
            and "not found" not in answer.lower()
            and "insufficient" not in answer.lower()
        )
        yield _event({
            "type": "final",
            "answer": answer,
            "sources": [s.model_dump() for s in sources],
            "grounded": grounded,
            "evidence_count": len(retrieved),
            "citation_valid": citation_valid,
            "citation_issues": citation_issues,
        }, "final")

    return StreamingResponse(_stream(), media_type="text/event-stream")
