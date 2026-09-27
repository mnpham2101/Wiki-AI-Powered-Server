"""Test Agent (TASK-405/503): runs one question through the same
retrieve -> render -> complete path `POST /api/query` uses, so a test run
always reflects what a real user would see - never a separate, drifting
code path.

It makes no LLM call of its own; the pipeline's own LLM call produces the
answer, so `personas/test_agent.md` is not loaded here - it documents this
agent's "run faithfully, don't answer yourself" contract for humans, and
becomes a real system prompt once this class needs one (e.g. generating
question variants). Kept as its own class rather than inlined into
`AgentManager` for that same reason: a later version can grow one without
touching the manager or the reviewer.
"""
from __future__ import annotations

from app.api.ports import ContextItem, LLMClient, LLMError, PromptRenderer, Retriever, RetrievedChunk

from .models import AgentError, SourceRef

NO_EVIDENCE_ANSWER = "The workspace has no relevant information for this question."


def _heading(item: RetrievedChunk) -> str:
    return " > ".join(item.chunk.heading_path)


def _to_context_items(retrieved: list[RetrievedChunk]) -> list[ContextItem]:
    return [
        ContextItem(
            label=i, source=r.chunk.source_filename or r.chunk.document_title,
            location=_heading(r), chunk_type=r.chunk.chunk_type, text=r.chunk.text,
        )
        for i, r in enumerate(retrieved, start=1)
    ]


def _to_source_refs(retrieved: list[RetrievedChunk]) -> list[SourceRef]:
    return [
        SourceRef(
            label=i, source_filename=r.chunk.source_filename or r.chunk.document_title,
            heading_path=_heading(r), chunk_type=r.chunk.chunk_type, text=r.chunk.text,
        )
        for i, r in enumerate(retrieved, start=1)
    ]


class TestAgent:
    __test__ = False  # not a pytest test case, despite the name

    def __init__(
        self, retriever: Retriever, renderer: PromptRenderer, llm: LLMClient,
        *, default_k: int = 5, timeout: float = 60.0,
    ) -> None:
        self._retriever, self._renderer, self._llm = retriever, renderer, llm
        self._default_k, self._timeout = default_k, timeout

    def run(
        self, workspace_id: str, question: str, *,
        process_id: str = "", mode: str = "general", k: int | None = None,
    ) -> tuple[str, list[SourceRef]]:
        """The pipeline's answer and its sources for `question`, unedited."""
        filters = {"process_id": process_id} if process_id else None
        try:
            retrieved = self._retriever.retrieve(workspace_id, question, k or self._default_k, filters)
        except Exception as exc:  # noqa: BLE001 - Retriever declares no error type; any failure here
            # (a down embedder, a down vector store) must surface as a clean
            # AgentError, not crash the route as an unhandled 500.
            raise AgentError(f"test agent could not retrieve context: {exc}") from exc
        if not retrieved:
            return NO_EVIDENCE_ANSWER, []

        contexts = _to_context_items(retrieved)
        messages = self._renderer.render(mode, question=question, contexts=contexts, process_id=process_id or None)
        try:
            answer = self._llm.complete(messages, timeout=self._timeout)
        except LLMError as exc:
            raise AgentError(f"test agent could not get an answer: {exc}") from exc
        return answer, _to_source_refs(retrieved)
