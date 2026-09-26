"""Types of the agent evaluation layer (TASK-405/503).

An AgentRun is one test question run through the RAG pipeline (Test Agent)
and judged by an LLM reviewer (Reviewer Agent); a human then approves or
rejects the verdict. `AgentRun` is mutable (unlike the frozen value types
below) because approve/reject updates it in place before it is re-persisted.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Verdict = Literal["pass", "fail", "uncertain"]
RunStatus = Literal["pending_review", "approved", "rejected"]


class AgentError(RuntimeError):
    """A test or review agent could not produce a usable result."""


@dataclass(frozen=True)
class SourceRef:
    """One cited source, as shown to the reviewer and returned to the API
    (a trimmed copy of `app.api.ports.RetrievedChunk`, independent of it so
    this package has no import-time dependency on a live retrieval result)."""
    label: int
    source_filename: str
    heading_path: str
    chunk_type: str
    text: str


@dataclass(frozen=True)
class ReviewResult:
    """The Reviewer Agent's judgement of one answer. `uncertain` is a valid,
    intentional outcome: the agent is told to prefer it over guessing."""
    faithfulness: Verdict
    relevance: Verdict
    confidence: float  # 0.0-1.0
    reasoning: str


@dataclass
class AgentRun:
    """One test question, its RAG answer, and its review - end to end."""
    run_id: str
    workspace_id: str
    process_id: str
    question: str
    expected_answer: str
    answer: str
    sources: list[SourceRef]
    review: ReviewResult
    created_at: str
    status: RunStatus = "pending_review"
    reviewer: str = ""
    decision_note: str = ""
    decided_at: str = ""
